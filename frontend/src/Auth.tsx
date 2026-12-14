import { FormEvent, useState } from "react";
import { api, ApiError, setToken } from "./api";

export default function Auth({ onDone }: { onDone: () => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      if (mode === "register") await api("POST", "/api/auth/register", { email, password });
      const t = await api<{ access_token: string }>("POST", "/api/auth/login", { email, password });
      setToken(t.access_token);
      onDone();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Сервер недоступен");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="auth">
      <div className="auth-card">
        <h1>SynVer</h1>
        <p className="lead">Проверка параллельных программ и синтез протоколов синхронизации в браузере.</p>
        <form onSubmit={submit}>
          <label>
            Электронная почта
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
          </label>
          <label>
            Пароль (не менее 8 символов)
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8}
                   autoComplete={mode === "login" ? "current-password" : "new-password"} />
          </label>
          {error && <p className="error" role="alert">{error}</p>}
          <button className="primary" disabled={busy}>{mode === "login" ? "Войти" : "Создать учётную запись"}</button>
        </form>
        <button className="link" onClick={() => setMode(mode === "login" ? "register" : "login")}>
          {mode === "login" ? "Нет учётной записи? Зарегистрироваться" : "Уже есть учётная запись? Войти"}
        </button>
      </div>
    </main>
  );
}
