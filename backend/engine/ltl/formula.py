"""Формулы LTL: нормальная форма отрицаний и вычисление на лассо."""
from ..lang import ast as A


# Таблица атомов: одинаковые выражения получают один номер,
# чтобы автомат работал с короткими целочисленными метками.
class AtomTable:
    """Таблица атомарных высказываний (одинаковые выражения разделяют номер)."""

    def __init__(self):
        self.exprs = []
        self._ids = {}

    def intern(self, expr):
        key = A.expr_str(expr)
        if key not in self._ids:
            self._ids[key] = len(self.exprs)
            self.exprs.append(expr)
        return self._ids[key]

    def compile(self, system):
        return [system.compile_expr(e) for e in self.exprs]


# Нормальная форма отрицаний: отрицания остаются только у атомов;
# F и G выражаются через U и R, импликация — через дизъюнкцию.
def nnf(f, atoms, neg=False):
    """Формула -> нормальная форма отрицаний с литералами ap/nap."""
    op = f[0]
    if op == "ap":
        i = atoms.intern(f[1])
        return ("nap", i) if neg else ("ap", i)
    if op == "true":
        return ("false",) if neg else ("true",)
    if op == "false":
        return ("true",) if neg else ("false",)
    if op == "not":
        return nnf(f[1], atoms, not neg)
    if op in ("and", "or"):
        a, b = nnf(f[1], atoms, neg), nnf(f[2], atoms, neg)
        dual = {"and": "or", "or": "and"}
        return ((dual[op] if neg else op), a, b)
    if op == "imp":
        return nnf(("or", ("not", f[1]), f[2]), atoms, neg)
    if op == "iff":
        return nnf(("and", ("imp", f[1], f[2]), ("imp", f[2], f[1])), atoms, neg)
    if op == "X":
        return ("X", nnf(f[1], atoms, neg))
    if op == "F":
        return nnf(("U", ("true",), f[1]), atoms, neg)
    if op == "G":
        return nnf(("R", ("false",), f[1]), atoms, neg)
    if op == "U":
        a, b = nnf(f[1], atoms, neg), nnf(f[2], atoms, neg)
        return ("R" if neg else "U", a, b)
    if op == "R":
        a, b = nnf(f[1], atoms, neg), nnf(f[2], atoms, neg)
        return ("U" if neg else "R", a, b)
    raise ValueError(f"неизвестная операция {op}")


# Формула без временных операторов вычисляется в одном состоянии.
def is_state_formula(f):
    op = f[0]
    if op in ("ap", "true", "false"):
        return True
    if op == "not":
        return is_state_formula(f[1])
    if op in ("and", "or", "imp", "iff"):
        return is_state_formula(f[1]) and is_state_formula(f[2])
    return False


def eval_state(f, atom_fn):
    """Вычисление пропозициональной формулы; atom_fn(expr) -> bool."""
    op = f[0]
    if op == "ap":
        return bool(atom_fn(f[1]))
    if op == "true":
        return True
    if op == "false":
        return False
    if op == "not":
        return not eval_state(f[1], atom_fn)
    if op == "and":
        return eval_state(f[1], atom_fn) and eval_state(f[2], atom_fn)
    if op == "or":
        return eval_state(f[1], atom_fn) or eval_state(f[2], atom_fn)
    if op == "imp":
        return (not eval_state(f[1], atom_fn)) or eval_state(f[2], atom_fn)
    if op == "iff":
        return eval_state(f[1], atom_fn) == eval_state(f[2], atom_fn)
    raise ValueError(op)


# Вычисление на ультрапериодическом слове: для U берётся наименьшая,
# для R — наибольшая неподвижная точка уравнения по позициям слова.
def holds_on_lasso(g, labels, loop_start):
    """Выполняется ли формула g (в НФО) на слове labels[0..n-1], где после
    последнего положения происходит возврат к положению loop_start.
    labels[i] — кортеж истинностных значений атомов."""
    n = len(labels)
    nxt = [i + 1 if i + 1 < n else loop_start for i in range(n)]
    memo = {}

    def val(f):
        if f in memo:
            return memo[f]
        op = f[0]
        if op == "true":
            r = [True] * n
        elif op == "false":
            r = [False] * n
        elif op == "ap":
            r = [bool(labels[i][f[1]]) for i in range(n)]
        elif op == "nap":
            r = [not labels[i][f[1]] for i in range(n)]
        elif op == "and":
            a, b = val(f[1]), val(f[2])
            r = [a[i] and b[i] for i in range(n)]
        elif op == "or":
            a, b = val(f[1]), val(f[2])
            r = [a[i] or b[i] for i in range(n)]
        elif op == "X":
            a = val(f[1])
            r = [a[nxt[i]] for i in range(n)]
        elif op == "U":
            a, b = val(f[1]), val(f[2])
            r = [False] * n
            changed = True
            while changed:
                changed = False
                for i in range(n):
                    v = b[i] or (a[i] and r[nxt[i]])
                    if v and not r[i]:
                        r[i] = True
                        changed = True
        elif op == "R":
            a, b = val(f[1]), val(f[2])
            r = [True] * n
            changed = True
            while changed:
                changed = False
                for i in range(n):
                    v = b[i] and (a[i] or r[nxt[i]])
                    if not v and r[i]:
                        r[i] = False
                        changed = True
        else:
            raise ValueError(op)
        memo[f] = r
        return r

    return val(g)[0]
