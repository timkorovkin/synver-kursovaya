"""Воспроизведение контрпримера на другом кандидате (дешёвое отбрасывание)."""
from ..ltl.formula import AtomTable, eval_state, holds_on_lasso, nnf


def _step(system, s, p):
    for q, t in system.successors(s):
        if q == p:
            return t
    return None


# Проигрывание расписания: на каждом шаге указанный процесс должен быть разрешён.
def _run(system, s, schedule):
    states = []
    for p in schedule:
        if p is None:
            if system.successors(s):
                return None
            states.append(s)
            continue
        t = _step(system, s, p)
        if t is None:
            return None
        states.append(t)
        s = t
    return states


# Кандидат опровергается, если сохранённое расписание воспроизводится на нём
# и нарушает ту же спецификацию; полная проверка при этом не нужна.
def refutes(system, spec, kind, schedule_prefix, schedule_loop, fairness="weak"):
    """True, если расписание воспроизводится на кандидате и нарушает спецификацию."""
    s0 = system.initial_state
    pre = _run(system, s0, schedule_prefix)
    if pre is None:
        return False
    last = pre[-1] if pre else s0
    if kind == "deadlock":
        return system.is_deadlock(last)
    if kind == "invariant":
        psi = spec.formula[1]
        return not eval_state(psi, lambda e: system.compile_expr(e)(last))
    # Свойство живости: расписание цикла должно вернуть систему в то же состояние.
    # ltl: лассо
    if not schedule_loop:
        return False
    loop = _run(system, last, schedule_loop)
    if loop is None or loop[-1] != last:
        return False
    states = [s0] + pre + loop[:-1]
    loop_start = len(pre)
    if fairness == "weak":
        cycle_states = [last] + loop[:-1]
        used = {p for p in schedule_loop if p is not None}
        for p in range(system.nproc):
            if p in used:
                continue
            if all(p in system.enabled(x) for x in cycle_states):
                return False
    atoms = AtomTable()
    g = nnf(spec.formula, atoms, neg=False)
    fns = atoms.compile(system)
    labels = [tuple(bool(f(x)) for f in fns) for x in states]
    return not holds_on_lasso(g, labels, loop_start)
