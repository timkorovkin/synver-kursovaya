"""Общие функции генераторов кода."""
from ..lang import ast as A


# Выражение модели -> выражение целевого языка; для Python переменные берутся из словаря S.
def expr_to(e, lang):
    """Выражение SynVer-PL -> выражение целевого языка (python | go | promela)."""
    def go(x):
        if isinstance(x, A.Num):
            return str(x.value)
        if isinstance(x, A.BoolLit):
            return {"python": "True" if x.value else "False"}.get(lang, "true" if x.value else "false")
        if isinstance(x, A.Var):
            return f'S["{x.name}"]' if lang == "python" else x.name
        if isinstance(x, A.LabelAt):
            if lang == "promela":
                return f"{x.proc}@{x.label}"
            raise ValueError("предикат P@метка не переводится в исполняемый код")
        if isinstance(x, A.Unary):
            if x.op == "!":
                return f"(not {go(x.operand)})" if lang == "python" else f"(!{go(x.operand)})"
            return f"(-{go(x.operand)})"
        if isinstance(x, A.Binary):
            l, r, op = go(x.left), go(x.right), x.op
            if op == "->":
                return f"(not {l} or {r})" if lang == "python" else f"(!{l} || {r})"
            if lang == "python":
                op = {"&&": "and", "||": "or"}.get(op, op)
            return f"({l} {op} {r})"
        raise TypeError(x)
    return go(e)


# Перевод LTL: F -> <>, G -> [], R -> V, остальные связки без изменений.
def ltl_to_promela(f):
    op = f[0]
    if op == "ap":
        return "(" + expr_to(f[1], "promela") + ")"
    if op == "true":
        return "true"
    if op == "false":
        return "false"
    if op == "not":
        return "!" + ltl_to_promela(f[1])
    if op == "and":
        return f"({ltl_to_promela(f[1])} && {ltl_to_promela(f[2])})"
    if op == "or":
        return f"({ltl_to_promela(f[1])} || {ltl_to_promela(f[2])})"
    if op == "imp":
        return f"({ltl_to_promela(f[1])} -> {ltl_to_promela(f[2])})"
    if op == "iff":
        return f"({ltl_to_promela(f[1])} <-> {ltl_to_promela(f[2])})"
    sym = {"X": "X", "F": "<>", "G": "[]"}
    if op in sym:
        return f"{sym[op]} {ltl_to_promela(f[1])}"
    if op == "U":
        return f"({ltl_to_promela(f[1])} U {ltl_to_promela(f[2])})"
    if op == "R":
        return f"({ltl_to_promela(f[1])} V {ltl_to_promela(f[2])})"
    raise ValueError(op)
