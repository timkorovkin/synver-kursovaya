import { useEffect, useState } from "react";
import StateGraph from "./StateGraph";
import Swimlanes, { allSteps } from "./Swimlanes";
import type { Counterexample as CE } from "./types";

export default function CounterexampleView({ ce, title }: { ce: CE; title: string }) {
  const [active, setActive] = useState(0);
  const [view, setView] = useState<"lanes" | "graph">("lanes");
  const steps = allSteps(ce);

  useEffect(() => setActive(0), [ce]);
  const s = steps[active];

  return (
    <section className="ce">
      <header className="ce-head">
        <h3>{title}</h3>
        <div className="seg" role="tablist">
          <button className={view === "lanes" ? "on" : ""} onClick={() => setView("lanes")}>Диаграмма</button>
          <button className={view === "graph" ? "on" : ""} onClick={() => setView("graph")}>Граф состояний</button>
        </div>
        <div className="player">
          <button onClick={() => setActive(0)} disabled={active === 0} title="К началу">⏮</button>
          <button onClick={() => setActive(Math.max(0, active - 1))} disabled={active === 0} title="Назад">◀</button>
          <span>
            шаг {active + 1} из {steps.length}
          </span>
          <button onClick={() => setActive(Math.min(steps.length - 1, active + 1))} disabled={active === steps.length - 1} title="Вперёд">▶</button>
          {ce.loop.length > 0 && (
            <button onClick={() => setActive(ce.prefix.length)} title="К началу цикла">к циклу</button>
          )}
        </div>
      </header>
      <div className="ce-body">
        <div className="ce-main">
          {view === "lanes" ? <Swimlanes ce={ce} active={active} onActive={setActive} /> : <StateGraph ce={ce} active={active} />}
        </div>
        {s && (
          <aside className="ce-state">
            <h4>Состояние после шага {s.step}</h4>
            <table>
              <tbody>
                {Object.entries(s.vars).map(([k, v]) => (
                  <tr key={k}>
                    <th>{k}</th>
                    <td>{String(v)}</td>
                  </tr>
                ))}
                {Object.entries(s.pc).map(([k, v]) => (
                  <tr key={k} className="pc">
                    <th>{k}</th>
                    <td>@{v}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </aside>
        )}
      </div>
    </section>
  );
}
