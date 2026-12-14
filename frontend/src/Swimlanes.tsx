import { useEffect, useRef } from "react";
import type { KeyboardEvent } from "react";
import type { Counterexample, Step } from "./types";

interface Props {
  ce: Counterexample;
  active: number;
  onActive: (i: number) => void;
}

export function allSteps(ce: Counterexample): Step[] {
  return [...ce.prefix, ...ce.loop];
}

/** Диаграмма чередования: по одной «дорожке» на процесс, строка — один шаг. */
export default function Swimlanes({ ce, active, onActive }: Props) {
  const steps = allSteps(ce);
  const procs = Object.keys(ce.prefix[0]?.pc ?? {});
  const loopStart = ce.prefix.length;
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    rootRef.current?.querySelector(".row.active")?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const onKey = (e: KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowRight") {
      e.preventDefault();
      onActive(Math.min(steps.length - 1, active + 1));
    } else if (e.key === "ArrowUp" || e.key === "ArrowLeft") {
      e.preventDefault();
      onActive(Math.max(0, active - 1));
    }
  };

  return (
    <div className="lanes" ref={rootRef} tabIndex={0} onKeyDown={onKey} role="listbox" aria-label="Шаги контрпримера">
      <div className="lane-head" style={{ gridTemplateColumns: `3rem repeat(${procs.length}, 1fr)` }}>
        <span />
        {procs.map((p) => (
          <strong key={p}>{p}</strong>
        ))}
      </div>
      {steps.map((s, i) => {
        const inLoop = ce.loop.length > 0 && i >= loopStart;
        const last = i === steps.length - 1;
        const violation = ce.kind === "trace" && last;
        return (
          <div key={i}>
            {inLoop && i === loopStart && <div className="loop-mark">цикл: дальше шаги повторяются бесконечно</div>}
            <div
              className={`row${i === active ? " active" : ""}${inLoop ? " inloop" : ""}${violation ? " violation" : ""}`}
              style={{ gridTemplateColumns: `3rem repeat(${procs.length}, 1fr)` }}
              role="option"
              aria-selected={i === active}
              onClick={() => onActive(i)}
            >
              <span className="idx">{s.step}</span>
              {procs.map((p) => (
                <span key={p} className={s.proc === p ? "cell acts" : "cell idle"}>
                  {s.proc === p ? <code>{s.action}</code> : <em>{s.pc[p]}</em>}
                </span>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
