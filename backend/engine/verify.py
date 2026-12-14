"""Верификация модели: инварианты, тупики, формулы LTL."""
import time

from .errors import LimitExceeded, ModelError, ModelRuntimeError
from .limits import Limits
from .ltl.buchi import build_buchi
from .ltl.formula import AtomTable, eval_state, holds_on_lasso, is_state_formula, nnf
from .mc.explorer import Explorer
from .mc.liveness import fair_scc_search, nested_dfs
from .mc.product import Product
from .mc.system import build_system


# Контрпример: префикс от начального состояния и, для свойств живости, цикл.
class Trace:
    """Контрпример: prefix — [(процесс, состояние)] от начального состояния;
    loop — шаги цикла (пусто для свойств безопасности)."""

    def __init__(self, prefix, loop=None):
        self.prefix = prefix
        self.loop = loop or []

    # Расписание контрпримера: последовательности процессов префикса и цикла (для воспроизведения).
    def schedule(self):
        return [p for p, _ in self.prefix[1:]], [p for p, _ in self.loop]


class SpecResult:
    def __init__(self, spec, kind, verdict, trace=None, reason=None, product_states=None):
        self.spec = spec
        self.kind = kind
        self.verdict = verdict       # holds | violated | unknown
        self.trace = trace
        self.reason = reason
        self.product_states = product_states


# Преобразование контрпримера в JSON: для каждого шага — процесс, действие и состояние.
def render_trace(system, trace):
    """Контрпример -> JSON-совместимый словарь."""
    def render(steps, prev, start):
        out = []
        for k, (p, s) in enumerate(steps):
            d = system.describe(s)
            d["step"] = start + k
            d["proc"] = None if p is None else system.proc_names[p]
            d["action"] = None if prev is None else system.action_text(prev, p)
            out.append(d)
            prev = s
        return out

    pre = render(trace.prefix, None, 0)
    # действие шага определяется предыдущим состоянием
    for k in range(1, len(trace.prefix)):
        pre[k]["action"] = system.action_text(trace.prefix[k - 1][1], trace.prefix[k][0])
    loop = []
    if trace.loop:
        prev = trace.prefix[-1][1]
        base = len(trace.prefix)
        for k, (p, s) in enumerate(trace.loop):
            d = system.describe(s)
            d["step"] = base + k
            d["proc"] = None if p is None else system.proc_names[p]
            d["action"] = system.action_text(prev, p)
            loop.append(d)
            prev = s
    return {
        "kind": "lasso" if trace.loop else "trace",
        "prefix": pre,
        "loop": loop,
    }


def _strip_nodes(path):
    return [(p, n[0]) for p, n in path]


# Верификатор разбирает модель один раз и проверяет спецификации по очереди;
# обход состояний выполняется лениво и разделяется между инвариантами и тупиками.
class Verifier:
    def __init__(self, source, max_states=1_000_000, timeout_s=60.0, fairness="weak"):
        self.system = build_system(source)
        self.limits = Limits(max_states, timeout_s)
        self.fairness = fairness
        self._explorer = None
        self.product_stats = {}

    # ---- вспомогательное --------------------------------------------
    def explorer(self):
        if self._explorer is None:
            self._explorer = Explorer(self.system, self.limits).run()
        return self._explorer

    # Имена спецификаций модели в порядке объявления.
    def spec_names(self):
        return [s.name for s in self.system.model.specs]

    # ---- проверка одной спецификации ----------------------------------
    # Выбор алгоритма по виду спецификации: тупики, инварианты G ψ, общий случай LTL.
    # Превышение лимитов даёт вердикт unknown, а не ошибку.
    def check_spec(self, spec):
        try:
            if spec.kind == "deadlock":
                return self._check_deadlock(spec)
            f = spec.formula
            if f[0] == "G" and is_state_formula(f[1]):
                return self._check_invariant(spec, f[1])
            return self._check_ltl(spec)
        except LimitExceeded as e:
            return SpecResult(spec.name, spec.kind, "unknown", reason=e.reason)
        except ModelRuntimeError as e:
            return SpecResult(spec.name, spec.kind, "unknown", reason=f"ошибка выполнения: {e}")

    def _check_deadlock(self, spec):
        ex = self.explorer()
        if ex.first_deadlock is not None:
            return SpecResult(spec.name, "deadlock", "violated", Trace(ex.path_to(ex.first_deadlock)))
        if ex.truncated:
            return SpecResult(spec.name, "deadlock", "unknown", reason=ex.truncated)
        return SpecResult(spec.name, "deadlock", "holds")

    # Инвариант G ψ проверяется обходом состояний без построения автомата.
    def _check_invariant(self, spec, psi):
        ex = self.explorer()
        sy = self.system
        fns = {}

        def atom(expr):
            key = id(expr)
            if key not in fns:
                fns[key] = sy.compile_expr(expr)
            return fns[key]

        # атомы вычисляются относительно текущего состояния
        cur = [None]

        def pred(s):
            cur[0] = s
            return eval_state(psi, lambda e: atom(e)(cur[0]))

        bad = ex.find_violation(pred)
        if bad is not None:
            return SpecResult(spec.name, "invariant", "violated", Trace(ex.path_to(bad)))
        if ex.truncated:
            return SpecResult(spec.name, "invariant", "unknown", reason=ex.truncated)
        return SpecResult(spec.name, "invariant", "holds")

    # Отрицание формулы -> автомат Бюхи -> произведение с системой -> поиск принимающего цикла;
    # при слабой справедливости используется поиск компонент сильной связности.
    def _check_ltl(self, spec):
        atoms = AtomTable()
        neg = nnf(spec.formula, atoms, neg=True)
        buchi = build_buchi(neg)
        fns = atoms.compile(self.system)
        prod = Product(self.system, buchi, fns)
        if self.fairness == "weak":
            prefix, loop, n = fair_scc_search(prod, self.limits, fair=True)
        else:
            prefix, loop, n = nested_dfs(prod, self.limits)
        self.product_stats[spec.name] = n
        if prefix is None:
            return SpecResult(spec.name, "ltl", "holds", product_states=n)
        trace = Trace(_strip_nodes(prefix), _strip_nodes(loop))
        return SpecResult(spec.name, "ltl", "violated", trace, product_states=n)

    # Проверка всех (или выбранных) спецификаций; при stop_on_violation останавливаемся на первом нарушении.
    def run(self, only=None, stop_on_violation=False):
        results = []
        for spec in self.system.model.specs:
            if only is not None and spec.name not in only:
                continue
            r = self.check_spec(spec)
            results.append(r)
            if stop_on_violation and r.verdict == "violated":
                break
        return results


# Независимая проверка: формула должна быть ложной на найденном лассо.
def check_lasso_counterexample(system, spec, trace):
    """Независимая проверка контрпримера: ¬φ выполняется на лассо."""
    atoms = AtomTable()
    g = nnf(spec.formula, atoms, neg=False)
    fns = atoms.compile(system)
    states = [s for _, s in trace.prefix] + [s for _, s in trace.loop]
    loop_start = len(trace.prefix) - 1
    # последнее состояние цикла совпадает с началом цикла: дубликат убираем
    if trace.loop and trace.loop[-1][1] == trace.prefix[-1][1]:
        states = states[:-1]
    labels = [tuple(bool(f(s)) for f in fns) for s in states]
    return not holds_on_lasso(g, labels, loop_start)


# Полная проверка модели; результат пригоден для сериализации в JSON.
def verify_source(source, params=None):
    """Полная проверка; возвращает словарь, пригодный для JSON."""
    params = params or {}
    t0 = time.monotonic()
    try:
        v = Verifier(source, int(params.get("max_states", 1_000_000)),
                     float(params.get("timeout_s", 60)), params.get("fairness", "weak"))
    except ModelError as e:
        return {"status": "error", "errors": [e.to_dict()]}
    results = v.run()
    ex = v.explorer() if any(r.kind != "ltl" for r in results) else v._explorer
    out = []
    for r in results:
        item = {"spec": r.spec, "kind": r.kind, "verdict": r.verdict}
        spec = next(s for s in v.system.model.specs if s.name == r.spec)
        item["formula"] = "deadlock_free" if spec.kind == "deadlock" else spec.text
        if r.trace is not None:
            item["counterexample"] = render_trace(v.system, r.trace)
        if r.reason:
            item["reason"] = r.reason
        if r.product_states is not None:
            item["product_states"] = r.product_states
        out.append(item)
    stats = {"time_ms": int((time.monotonic() - t0) * 1000)}
    if ex is not None:
        stats["states"] = len(ex.parent)
        stats["transitions"] = ex.transitions
        if ex.truncated:
            stats["truncated"] = ex.truncated
    return {"status": "done", "stats": stats, "results": out,
            "info": {"processes": v.system.proc_names, "variables": v.system.var_names}}
