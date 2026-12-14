"""Генерация модели на языке Promela (для проверки в SPIN)."""
from ..lang import ast as A
from ..lang.parser import parse
from ..lang.checker import check
from .common import expr_to, ltl_to_promela


# Каждый процесс — active proctype, бесконечный loop — do ... od;
# спецификации LTL переводятся в блоки ltl, тупики проверяет сам SPIN.
def generate(source):
    model = parse(source)
    check(model)
    out = []
    w = out.append
    w("/* Сгенерировано системой SynVer */")
    for d in model.decls:
        if d.kind == "bool":
            w(f"bool {d.name} = {'true' if d.init else 'false'};")
        else:
            ty = "byte" if d.lo >= 0 and d.hi <= 255 else "int"
            w(f"{ty} {d.name} = {d.init};")
    for p in model.processes:
        w("")
        w(f"active proctype {p.name}() {{")
        inner = _is_loop_only(p.body)
        if inner is not None:
            w("\tdo")
            w("\t:: " + _seq(inner, 2).lstrip())
            w("\tod")
        else:
            w(_seq(p.body, 1))
        w("}")
    w("")
    for s in model.specs:
        if s.kind == "deadlock":
            w(f"/* {s.name}: отсутствие тупиков проверяется SPIN как недопустимые конечные состояния */")
        else:
            w(f"ltl {s.name} {{ {ltl_to_promela(s.formula)} }}")
    return "\n".join(out) + "\n"


def _is_loop_only(body):
    """Если тело процесса — единственный loop, возвращает его тело."""
    if len(body) == 1 and isinstance(body[0], A.Loop):
        return body[0].body
    return None


def _seq(stmts, d):
    if not stmts:
        return "\t" * d + "skip"
    parts = [_stmt(st, d) for st in stmts]
    return ";\n".join(parts)


# await без тела — охранное выражение (блокирует до истинности), с телом — atomic.
def _stmt(st, d):
    ind = "\t" * d
    label = getattr(st, "label", None)
    pre = f"{label}: " if label else ""
    if isinstance(st, A.Skip):
        return f"{ind}{pre}skip"
    if isinstance(st, A.Assign):
        return f"{ind}{pre}{st.target} = {expr_to(st.expr, 'promela')}"
    if isinstance(st, A.Await):
        g = expr_to(st.guard, "promela")
        if not st.body:
            return f"{ind}{pre}({g})"
        body = "; ".join(f"{a.target} = {expr_to(a.expr, 'promela')}" for a in st.body)
        return f"{ind}{pre}atomic {{ ({g}) -> {body} }}"
    if isinstance(st, A.If):
        c = expr_to(st.cond, "promela")
        s = f"{ind}{pre}if\n{ind}:: ({c}) ->\n{_seq(st.then, d + 1)}\n"
        s += f"{ind}:: else ->\n{_seq(st.orelse, d + 1)}\n{ind}fi"
        return s
    if isinstance(st, A.Loop):
        return f"{ind}{pre}do\n{ind}:: {_seq(st.body, d + 1).lstrip()}\n{ind}od"
    raise TypeError(st)
