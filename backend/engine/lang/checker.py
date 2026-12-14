"""Семантический контроль модели: объявления, типы, диапазоны, метки."""
from ..errors import ModelError
from . import ast as A
from .lexer import KEYWORDS

# Имена X, F, G, U, R зарезервированы за временными операторами LTL.
RESERVED = {"X", "F", "G", "U", "R"} | KEYWORDS


class ModelInfo:
    def __init__(self):
        self.vars = {}      # имя -> Decl
        self.var_order = []
        self.labels = {}    # процесс -> {метка}
        self.procs = []


# Семантический контроль выполняется в три прохода: объявления переменных,
# процессы (имена, метки, типы операторов) и спецификации.
def check(model):
    info = ModelInfo()
    names = set()
    for d in model.decls:
        if d.name in RESERVED:
            raise ModelError(f"имя {d.name!r} зарезервировано", d.line, 1)
        if d.name in names:
            raise ModelError(f"повторное объявление {d.name!r}", d.line, 1)
        names.add(d.name)
        if not d.lo <= d.init <= d.hi:
            raise ModelError(f"начальное значение {d.init} вне диапазона {d.lo}..{d.hi}", d.line, 1)
        info.vars[d.name] = d
        info.var_order.append(d.name)
    for p in model.processes:
        if p.name in names:
            raise ModelError(f"имя процесса {p.name!r} уже используется", p.line, 1)
        names.add(p.name)
        info.procs.append(p.name)
        info.labels[p.name] = set()
    for p in model.processes:
        _check_block(p.body, info, p.name)
    spec_names = set()
    for s in model.specs:
        if s.name in spec_names:
            raise ModelError(f"повторная спецификация {s.name!r}", s.line, 1)
        spec_names.add(s.name)
        if s.formula is not None:
            _check_ltl(s.formula, info)
    return info


# Рекурсивный обход блока: регистрируем метки и проверяем типы операторов.
def _check_block(stmts, info, proc):
    if not stmts:
        return
    for st in stmts:
        label = getattr(st, "label", None)
        if label:
            if label in info.labels[proc]:
                raise ModelError(f"повторная метка {label!r} в процессе {proc}", st.line, 1)
            info.labels[proc].add(label)
        if isinstance(st, A.Assign):
            _check_assign(st, info)
        elif isinstance(st, A.Await):
            _expect(st.guard, "bool", info, "охранное условие await")
            for a in st.body:
                _check_assign(a, info)
        elif isinstance(st, A.If):
            _expect(st.cond, "bool", info, "условие if")
            _check_block(st.then, info, proc)
            _check_block(st.orelse, info, proc)
        elif isinstance(st, A.Loop):
            if not st.body:
                raise ModelError("пустое тело цикла loop", st.line, 1)
            _check_block(st.body, info, proc)


# Присваивание: переменная объявлена, тип выражения совпадает, константа в диапазоне.
def _check_assign(st, info):
    d = info.vars.get(st.target)
    if d is None:
        raise ModelError(f"переменная {st.target!r} не объявлена", st.line, 1)
    ty = _type(st.expr, info)
    if ty != d.kind:
        raise ModelError(f"присваивание {st.target}: ожидался тип {d.kind}, получен {ty}", st.line, 1)
    if isinstance(st.expr, A.Num) and not d.lo <= st.expr.value <= d.hi:
        raise ModelError(f"значение вне диапазона {d.lo}..{d.hi} для {st.target}", st.line, 1)


def _expect(e, ty, info, what):
    got = _type(e, info)
    if got != ty:
        raise ModelError(f"{what}: ожидался тип {ty}, получен {got}", e.line, e.col)


# Вывод типа выражения (bool или int) с проверкой допустимости операндов;
# тип записывается в узел дерева для последующей компиляции.
def _type(e, info):
    if isinstance(e, A.Num):
        return "int"
    if isinstance(e, A.BoolLit):
        return "bool"
    if isinstance(e, A.Var):
        d = info.vars.get(e.name)
        if d is None:
            raise ModelError(f"переменная {e.name!r} не объявлена", e.line, e.col)
        e.ty = d.kind
        return d.kind
    # Предикат P@метка допустим, только если процесс и метка существуют.
    if isinstance(e, A.LabelAt):
        if e.proc not in info.labels:
            raise ModelError(f"процесс {e.proc!r} не найден", e.line, e.col)
        if e.label not in info.labels[e.proc]:
            raise ModelError(f"метка {e.label!r} не найдена в процессе {e.proc}", e.line, e.col)
        return "bool"
    if isinstance(e, A.Unary):
        want = "bool" if e.op == "!" else "int"
        _expect(e.operand, want, info, f"операнд {e.op}")
        e.ty = want
        return want
    if isinstance(e, A.Binary):
        op = e.op
        if op in ("&&", "||", "->"):
            _expect(e.left, "bool", info, f"операнд {op}")
            _expect(e.right, "bool", info, f"операнд {op}")
            e.ty = "bool"
        elif op in ("==", "!="):
            lt, rt = _type(e.left, info), _type(e.right, info)
            if lt != rt:
                raise ModelError(f"сравнение {lt} с {rt}", e.line, e.col)
            e.ty = "bool"
        elif op in ("<", "<=", ">", ">="):
            _expect(e.left, "int", info, f"операнд {op}")
            _expect(e.right, "int", info, f"операнд {op}")
            e.ty = "bool"
        else:
            _expect(e.left, "int", info, f"операнд {op}")
            _expect(e.right, "int", info, f"операнд {op}")
            e.ty = "int"
        return e.ty
    raise TypeError(e)


# Атомарные высказывания формулы должны быть булевыми выражениями.
def _check_ltl(f, info):
    op = f[0]
    if op == "ap":
        _expect(f[1], "bool", info, "атомарное высказывание")
    elif op in ("true", "false"):
        return
    elif op in ("not", "X", "F", "G"):
        _check_ltl(f[1], info)
    else:
        _check_ltl(f[1], info)
        _check_ltl(f[2], info)
