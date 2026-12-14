import Editor from "@monaco-editor/react";
import { useCallback, useEffect, useRef, useState } from "react";
import Admin from "./Admin";
import { api, ApiError, setToken } from "./api";
import CounterexampleView from "./Counterexample";
import { LANG_ID, registerLanguage } from "./language";
import type { Example, ModelVersion, Project, Run, SourceError, SpecResult, User } from "./types";

const VERDICT: Record<string, string> = { holds: "выполняется", violated: "нарушается", unknown: "не определено" };
const REASON: Record<string, string> = {
  states: "достигнут предел числа состояний",
  timeout: "истекло время проверки",
};
const FALLBACK_SOURCE = "shared bool b = false;\n\nprocess P {\n  loop {\n    a: b = true;\n    c: b = false;\n  }\n}\n\nspec s: G F b;\n";

export default function Workspace({ user, onLogout }: { user: User; onLogout: () => void }) {
  const [projects, setProjects] = useState<Project[]>([]);
  const [examples, setExamples] = useState<Example[]>([]);
  const [project, setProject] = useState<Project | null>(null);
  const [source, setSource] = useState(FALLBACK_SOURCE);
  const [isTemplate, setIsTemplate] = useState(false);
  const [modelId, setModelId] = useState<number | null>(null);
  const [savedSource, setSavedSource] = useState<string | null>(null);
  const [params, setParams] = useState({ max_states: 1000000, timeout_s: 60, fairness: "weak", find_all: true });
  const [run, setRun] = useState<Run | null>(null);
  const [history, setHistory] = useState<Run[]>([]);
  const [errors, setErrors] = useState<SourceError[]>([]);
  const [busy, setBusy] = useState("");
  const [message, setMessage] = useState("");
  const [tab, setTab] = useState<"results" | "synthesis" | "history">("results");
  const [activeSpec, setActiveSpec] = useState(0);
  const [newName, setNewName] = useState("");
  const [showAdmin, setShowAdmin] = useState(false);
  const [codeLang, setCodeLang] = useState("python");
  const [solIndex, setSolIndex] = useState(0);
  const [code, setCode] = useState("");

  const editorRef = useRef<any>(null);
  const monacoRef = useRef<any>(null);
  const timer = useRef<number | undefined>(undefined);

  // ---------- загрузка данных ----------
  const loadProjects = useCallback(async () => setProjects(await api<Project[]>("GET", "/api/projects")), []);
  useEffect(() => {
    loadProjects().catch(() => undefined);
    api<Example[]>("GET", "/api/examples").then(setExamples).catch(() => undefined);
    return () => window.clearTimeout(timer.current);
  }, [loadProjects]);

  // ---------- маркеры ошибок в редакторе ----------
  const showMarkers = useCallback((errs: SourceError[]) => {
    setErrors(errs);
    const monaco = monacoRef.current;
    const model = editorRef.current?.getModel();
    if (!monaco || !model) return;
    monaco.editor.setModelMarkers(model, "synver", errs.map((e) => ({
      startLineNumber: Math.max(1, e.line), startColumn: Math.max(1, e.col),
      endLineNumber: Math.max(1, e.line), endColumn: Math.max(2, e.col + 1),
      message: e.message, severity: monaco.MarkerSeverity.Error,
    })));
  }, []);

  // проверка синтаксиса с задержкой после набора
  useEffect(() => {
    const t = window.setTimeout(async () => {
      try {
        await api("POST", "/api/models/validate", { source_text: source, is_template: isTemplate });
        showMarkers([]);
      } catch (e) {
        if (e instanceof ApiError && e.status === 422) showMarkers(e.details);
      }
    }, 600);
    return () => window.clearTimeout(t);
  }, [source, isTemplate, showMarkers]);

  // ---------- проекты и примеры ----------
  async function openProject(p: Project) {
    setProject(p);
    setRun(null);
    setHistory([]);
    setCode("");
    const last = p.models[p.models.length - 1];
    if (last) {
      const m = await api<ModelVersion>("GET", `/api/models/${last.id}`);
      setSource(m.source_text);
      setIsTemplate(m.is_template);
      setModelId(m.id);
      setSavedSource(m.source_text);
      loadHistory(m.id);
    } else {
      setModelId(null);
      setSavedSource(null);
    }
  }

  async function createProject(name: string, text?: string, template?: boolean) {
    const p = await api<Project>("POST", "/api/projects", { name, description: "" });
    await loadProjects();
    setProject(p);
    setModelId(null);
    setSavedSource(null);
    setRun(null);
    setHistory([]);
    if (text !== undefined) setSource(text);
    if (template !== undefined) setIsTemplate(template);
    return p;
  }

  async function removeProject(p: Project) {
    if (!window.confirm(`Удалить проект «${p.name}» вместе с моделями и результатами?`)) return;
    await api("DELETE", `/api/projects/${p.id}`);
    if (project?.id === p.id) setProject(null);
    loadProjects();
  }

  // ---------- сохранение, запуск ----------
  async function save(): Promise<number | null> {
    let p = project;
    if (!p) p = await createProject("Новый проект");
    if (modelId !== null && savedSource === source) return modelId;
    try {
      const m = await api<ModelVersion>("POST", `/api/projects/${p.id}/models`, { source_text: source, is_template: isTemplate });
      setModelId(m.id);
      setSavedSource(source);
      showMarkers([]);
      loadProjects();
      return m.id;
    } catch (e) {
      if (e instanceof ApiError && e.status === 422) {
        showMarkers(e.details);
        setMessage("Исправьте ошибки в тексте модели");
      } else setMessage(e instanceof ApiError ? e.message : "Не удалось сохранить");
      return null;
    }
  }

  async function loadHistory(mid: number) {
    try {
      setHistory(await api<Run[]>("GET", `/api/runs?model_id=${mid}`));
    } catch { /* история необязательна */ }
  }

  function poll(id: number, delay = 500) {
    timer.current = window.setTimeout(async () => {
      try {
        const r = await api<Run>("GET", `/api/runs/${id}`);
        setRun(r);
        if (r.status === "queued" || r.status === "running") {
          setBusy(r.status === "queued" ? "Задача в очереди…" : "Выполняется…");
          poll(id, Math.min(delay * 1.5, 5000));
          return;
        }
        setBusy("");
        const firstBad = r.results.findIndex((x) => x.verdict === "violated");
        setActiveSpec(firstBad >= 0 ? firstBad : 0);
        setTab(r.kind === "synthesize" ? "synthesis" : "results");
        setSolIndex(0);
        setCode("");
        if (r.status === "failed") setMessage(r.error || "Задача завершилась с ошибкой");
        if (r.status === "cancelled") setMessage("Задача отменена");
        loadHistory(r.model_id);
      } catch (e) {
        setBusy("");
        setMessage(e instanceof ApiError ? e.message : "Потеряна связь с сервером");
      }
    }, delay);
  }

  async function start(kind: "verify" | "synthesize") {
    setMessage("");
    setCode("");
    setBusy("Сохранение…");
    const mid = await save();
    if (mid === null) { setBusy(""); return; }
    try {
      const r = await api<Run>("POST", "/api/runs", { model_id: mid, kind, params });
      setRun(r);
      setBusy("Задача в очереди…");
      poll(r.id);
    } catch (e) {
      setBusy("");
      setMessage(e instanceof ApiError ? e.message : "Не удалось запустить задачу");
    }
  }

  async function cancel() {
    if (run) await api("DELETE", `/api/runs/${run.id}`);
  }

  async function fetchCode() {
    if (!run) return;
    try {
      const r = await api<{ code: string }>("GET", `/api/runs/${run.id}/code?lang=${codeLang}&solution=${solIndex}`);
      setCode(r.code);
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Не удалось получить код");
    }
  }

  function download() {
    const ext: Record<string, string> = { python: "py", go: "go", promela: "pml" };
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([code], { type: "text/plain;charset=utf-8" }));
    a.download = `synver_model.${ext[codeLang]}`;
    a.click();
    URL.revokeObjectURL(a.href);
  }

  const selected: SpecResult | undefined = run?.results[activeSpec];
  const running = run !== null && (run.status === "queued" || run.status === "running");

  return (
    <div className="shell">
      <header className="topbar">
        <strong className="brand">SynVer</strong>
        <span className="crumb">{project ? project.name : "проект не выбран"}</span>
        <span className="spacer" />
        {user.role === "admin" && <button onClick={() => setShowAdmin(true)}>Пользователи</button>}
        <span className="who">{user.email}</span>
        <button onClick={() => { setToken(null); onLogout(); }}>Выйти</button>
      </header>

      <aside className="side">
        <h2>Проекты</h2>
        <form className="newproj" onSubmit={async (e) => { e.preventDefault(); if (newName.trim()) { await createProject(newName.trim(), FALLBACK_SOURCE, false); setNewName(""); } }}>
          <input placeholder="Название нового проекта" value={newName} onChange={(e) => setNewName(e.target.value)} />
          <button disabled={!newName.trim()}>Создать</button>
        </form>
        <ul className="list">
          {projects.length === 0 && <li className="empty">Проектов пока нет. Создайте свой или откройте пример ниже.</li>}
          {projects.map((p) => (
            <li key={p.id} className={project?.id === p.id ? "cur" : ""}>
              <button className="item" onClick={() => openProject(p)}>{p.name}</button>
              <button className="x" title="Удалить проект" aria-label={`Удалить проект ${p.name}`} onClick={() => removeProject(p)}>×</button>
            </li>
          ))}
        </ul>
        <h2>Примеры</h2>
        <ul className="list">
          {examples.map((ex) => (
            <li key={ex.id}>
              <button className="item" title={ex.description} onClick={() => createProject(ex.title, ex.source, ex.kind === "synthesize")}>
                {ex.title}
              </button>
            </li>
          ))}
        </ul>
      </aside>

      <main className="main">
        {showAdmin ? <Admin onClose={() => setShowAdmin(false)} /> : (
          <>
            <div className="toolbar">
              <button className="primary" disabled={!!busy || isTemplate} onClick={() => start("verify")}>Проверить</button>
              <button className="primary" disabled={!!busy || !isTemplate} onClick={() => start("synthesize")}>Найти протокол</button>
              {running && <button onClick={cancel}>Отменить</button>}
              <label className="chk"><input type="checkbox" checked={isTemplate} onChange={(e) => setIsTemplate(e.target.checked)} /> шаблон синтеза</label>
              <span className="spacer" />
              <label>Состояний не более
                <input type="number" min={1000} step={1000} value={params.max_states}
                       onChange={(e) => setParams({ ...params, max_states: Number(e.target.value) })} />
              </label>
              <label>Время, с
                <input type="number" min={1} max={600} value={params.timeout_s}
                       onChange={(e) => setParams({ ...params, timeout_s: Number(e.target.value) })} />
              </label>
              <label>Справедливость
                <select value={params.fairness} onChange={(e) => setParams({ ...params, fairness: e.target.value })}>
                  <option value="weak">слабая</option>
                  <option value="none">без учёта</option>
                </select>
              </label>
              {isTemplate && (
                <label className="chk"><input type="checkbox" checked={params.find_all}
                  onChange={(e) => setParams({ ...params, find_all: e.target.checked })} /> все решения</label>
              )}
            </div>

            <div className="editor">
              <Editor
                height="100%"
                language={LANG_ID}
                value={source}
                onChange={(v) => setSource(v ?? "")}
                beforeMount={registerLanguage}
                onMount={(ed, monaco) => { editorRef.current = ed; monacoRef.current = monaco; }}
                options={{ minimap: { enabled: false }, fontSize: 14, scrollBeyondLastLine: false, tabSize: 2, automaticLayout: true }}
              />
            </div>

            <div className="status" aria-live="polite">
              {busy && <span className="busy">{busy}</span>}
              {!busy && message && <span className="msg">{message}</span>}
              {errors.length > 0 && (
                <ul className="errs">
                  {errors.slice(0, 3).map((e, i) => (
                    <li key={i}>строка {e.line}, столбец {e.col}: {e.message}</li>
                  ))}
                </ul>
              )}
            </div>

            <nav className="tabs" role="tablist">
              <button className={tab === "results" ? "on" : ""} onClick={() => setTab("results")}>Результаты</button>
              <button className={tab === "synthesis" ? "on" : ""} onClick={() => setTab("synthesis")}>Синтез</button>
              <button className={tab === "history" ? "on" : ""} onClick={() => setTab("history")}>История запусков</button>
            </nav>

            <section className="panel">
              {tab === "results" && (run && run.kind === "verify" ? (
                <>
                  {run.status === "done" && (
                    <p className="stats">
                      Состояний: {run.stats.states}, переходов: {run.stats.transitions}, время: {run.stats.time_ms} мс
                    </p>
                  )}
                  <ul className="verdicts">
                    {run.results.map((r, i) => (
                      <li key={r.spec_name} className={`${r.verdict}${i === activeSpec ? " sel" : ""}`}>
                        <button onClick={() => setActiveSpec(i)}>
                          <b>{r.spec_name}</b>
                          <code>{r.formula}</code>
                          <span className="badge">{VERDICT[r.verdict]}</span>
                          {r.reason && <small>{REASON[r.reason] ?? r.reason}</small>}
                        </button>
                      </li>
                    ))}
                  </ul>
                  {selected?.counterexample && (
                    <CounterexampleView
                      ce={selected.counterexample}
                      title={`Контрпример для «${selected.spec_name}»` + (selected.counterexample.kind === "lasso" ? " (путь с циклом)" : "")}
                    />
                  )}
                  {selected && selected.verdict === "holds" && <p className="note">Спецификация выполняется на всех достижимых состояниях модели.</p>}
                </>
              ) : <p className="empty">Запустите проверку: результаты появятся здесь.</p>)}

              {tab === "synthesis" && (run && run.kind === "synthesize" && run.synthesis ? (
                <>
                  <p className="stats">
                    Исход: {{ found: "решения найдены", none: "в заданном пространстве решений нет", unknown: "часть кандидатов не удалось проверить", timeout: "истекло время" }[run.synthesis.outcome] ?? run.synthesis.outcome}.
                    Кандидатов: {run.synthesis.report.candidates_total}, проверено: {run.synthesis.report.checked},
                    отброшено воспроизведением контрпримеров: {run.synthesis.report.pruned_by_replay}, время: {run.synthesis.report.time_ms} мс.
                  </p>
                  <ul className="solutions">
                    {run.synthesis.solutions.map((s, i) => (
                      <li key={i} className={i === solIndex ? "sel" : ""}>
                        <button onClick={() => { setSolIndex(i); setCode(""); }}>
                          <b>Решение {i + 1}</b>
                          {Object.entries(s.holes).map(([k, v]) => (<code key={k}>{k}: {v}</code>))}
                        </button>
                      </li>
                    ))}
                  </ul>
                  {run.synthesis.solutions[solIndex] && (
                    <div className="codebar">
                      <button onClick={() => { setSource(run.synthesis!.solutions[solIndex].source); setIsTemplate(false); }}>Подставить в редактор</button>
                      <select value={codeLang} onChange={(e) => { setCodeLang(e.target.value); setCode(""); }}>
                        <option value="python">Python (threading)</option>
                        <option value="go">Go</option>
                        <option value="promela">Promela</option>
                      </select>
                      <button onClick={fetchCode}>Получить код</button>
                      {code && <button onClick={download}>Скачать</button>}
                    </div>
                  )}
                  {code && <pre className="code">{code}</pre>}
                </>
              ) : <p className="empty">Отметьте «шаблон синтеза», опишите дырки и нажмите «Найти протокол».</p>)}

              {tab === "history" && (history.length ? (
                <table className="hist">
                  <thead><tr><th>№</th><th>Вид</th><th>Статус</th><th>Начало</th></tr></thead>
                  <tbody>
                    {history.map((h) => (
                      <tr key={h.id}>
                        <td>{h.id}</td>
                        <td>{h.kind === "verify" ? "проверка" : "синтез"}</td>
                        <td>{h.status}</td>
                        <td>{new Date(h.started_at).toLocaleString("ru-RU")}</td>
                        <td><button onClick={async () => { setRun(await api<Run>("GET", `/api/runs/${h.id}`)); setTab(h.kind === "verify" ? "results" : "synthesis"); setActiveSpec(0); }}>Открыть</button></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              ) : <p className="empty">Для этой версии модели запусков ещё не было.</p>)}
            </section>
          </>
        )}
      </main>
    </div>
  );
}
