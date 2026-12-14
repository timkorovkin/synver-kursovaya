"""Синтез по схеме CEGIS: предложить кандидата – проверить – отбросить по контрпримеру."""
import time

from ..errors import ModelError
from ..limits import Limits
from ..mc.system import build_system
from ..verify import Verifier, render_trace
from .replay import refutes
from .template import Template


def synthesize(source, params=None):
    params = params or {}
    find_all = bool(params.get("find_all", False))
    fairness = params.get("fairness", "weak")
    max_states = int(params.get("max_states", 200_000))
    timeout_s = float(params.get("timeout_s", 60))
    max_solutions = int(params.get("max_solutions", 50))
    t0 = time.monotonic()
    deadline = t0 + timeout_s
    try:
        tpl = Template(source)
    except ModelError as e:
        return {"status": "error", "errors": [e.to_dict()]}

    # Накопленные контрпримеры: (спецификация, вид, расписание префикса, расписание цикла).
    refuters = []    # (имя спецификации, вид, расписание префикса, расписание цикла)
    solutions = []
    checked = pruned = invalid = unknown = 0
    status = "none"
    first_error = None
    # Основной цикл CEGIS: перебор кандидатов с отбрасыванием по контрпримерам.
    for cand in tpl.candidates():
        if time.monotonic() > deadline:
            status = "timeout"
            break
        text = tpl.instantiate(cand)
        try:
            system = build_system(text)
        except ModelError as e:
            invalid += 1
            first_error = first_error or e.to_dict()
            continue
        specs = {s.name: s for s in system.model.specs}
        killed = False
        for name, kind, pre, loop in refuters:
            spec = specs.get(name)
            if spec is not None and refutes(system, spec, kind, pre, loop, fairness):
                killed = True
                break
        if killed:
            pruned += 1
            continue
        checked += 1
        remaining = max(1.0, deadline - time.monotonic())
        v = Verifier(text, max_states, min(timeout_s, remaining), fairness)
        # Полная проверка кандидата; первое нарушение становится новым контрпримером.
        results = v.run(stop_on_violation=True)
        bad = next((r for r in results if r.verdict == "violated"), None)
        if bad is not None:
            pre, loop = bad.trace.schedule()
            refuters.append((bad.spec, bad.kind, pre, loop))
            continue
        if any(r.verdict == "unknown" for r in results):
            unknown += 1
            continue
        solutions.append({
            "holes": tpl.describe(cand),
            "score": tpl.score(cand),
            "source": text,
        })
        if not find_all or len(solutions) >= max_solutions:
            break
    # Решения ранжируются по простоте.
    solutions.sort(key=lambda s: s["score"])
    if solutions:
        status = "found"
    elif status != "timeout":
        status = "none" if unknown == 0 else "unknown"
    report = {
        "candidates_total": tpl.size(),
        "checked": checked,
        "pruned_by_replay": pruned,
        "invalid": invalid,
        "unknown": unknown,
        "counterexamples": len(refuters),
        "time_ms": int((time.monotonic() - t0) * 1000),
    }
    out = {"status": status, "solutions": solutions, "report": report}
    if first_error and not solutions and checked == 0:
        out["errors"] = [first_error]
    return out
