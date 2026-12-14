import { useEffect, useRef } from "react";
import cytoscape from "cytoscape";
import type { Counterexample } from "./types";
import { allSteps } from "./Swimlanes";

const keyOf = (s: { vars: any; pc: any }) => JSON.stringify([s.vars, s.pc]);

/** Граф состояний контрпримера; повторяющиеся состояния сливаются в одну вершину. */
export default function StateGraph({ ce, active }: { ce: Counterexample; active: number }) {
  const box = useRef<HTMLDivElement>(null);
  const cy = useRef<any>(null);
  const steps = allSteps(ce);

  useEffect(() => {
    if (!box.current) return;
    const ids = new Map<string, number>();
    const stepsOf = new Map<number, number[]>();
    const nodes: any[] = [];
    const edges: any[] = [];
    let prevId = -1;
    steps.forEach((s, i) => {
      const k = keyOf(s);
      if (!ids.has(k)) {
        ids.set(k, ids.size);
        stepsOf.set(ids.get(k)!, []);
      }
      const id = ids.get(k)!;
      stepsOf.get(id)!.push(s.step);
      if (prevId >= 0) edges.push({ data: { id: `e${i}`, source: `n${prevId}`, target: `n${id}`, label: s.proc ?? "" } });
      prevId = id;
    });
    stepsOf.forEach((list, id) => nodes.push({ data: { id: `n${id}`, label: list.join(", ") } }));
    cy.current?.destroy();
    cy.current = cytoscape({
      container: box.current,
      elements: [...nodes, ...edges],
      layout: { name: "breadthfirst", directed: true, spacingFactor: 1.15, padding: 12 } as any,
      style: [
        { selector: "node", style: { label: "data(label)", "font-size": 11, color: "#14212b", "text-valign": "center",
            "background-color": "#dce7e8", "border-width": 1, "border-color": "#0b6e75", width: 34, height: 34 } },
        { selector: "node.active", style: { "background-color": "#0b6e75", color: "#fff" } },
        { selector: "edge", style: { label: "data(label)", "font-size": 10, "curve-style": "bezier", width: 1.5,
            "line-color": "#8aa0a3", "target-arrow-color": "#8aa0a3", "target-arrow-shape": "triangle",
            "text-background-color": "#f2f4f3", "text-background-opacity": 1, "text-background-padding": 2 } },
      ],
    } as any);
    return () => cy.current?.destroy();
  }, [ce]);

  useEffect(() => {
    if (!cy.current) return;
    cy.current.nodes().removeClass("active");
    const s = steps[active];
    if (!s) return;
    cy.current.nodes().forEach((n: any) => {
      if (String(n.data("label")).split(", ").includes(String(s.step))) n.addClass("active");
    });
  }, [active, ce]);

  return <div className="graph" ref={box} aria-label="Граф состояний контрпримера" />;
}
