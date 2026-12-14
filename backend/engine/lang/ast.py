"""Абстрактное синтаксическое дерево языка SynVer-PL."""
from dataclasses import dataclass, field
from typing import Any, List, Optional


# ---- выражения -------------------------------------------------------------
@dataclass
class Num:
    value: int
    line: int = 0
    col: int = 0
    ty: str = "int"


@dataclass
class BoolLit:
    value: bool
    line: int = 0
    col: int = 0
    ty: str = "bool"


@dataclass
class Var:
    name: str
    line: int = 0
    col: int = 0
    ty: str = ""


@dataclass
class LabelAt:
    """Предикат положения P@label (только в спецификациях)."""
    proc: str
    label: str
    line: int = 0
    col: int = 0
    ty: str = "bool"


@dataclass
class Unary:
    op: str
    operand: Any
    line: int = 0
    col: int = 0
    ty: str = ""


@dataclass
class Binary:
    op: str
    left: Any
    right: Any
    line: int = 0
    col: int = 0
    ty: str = ""


# ---- операторы -------------------------------------------------------------
@dataclass
class Skip:
    label: Optional[str] = None
    line: int = 0


@dataclass
class Assign:
    target: str
    expr: Any
    label: Optional[str] = None
    line: int = 0


@dataclass
class Await:
    guard: Any
    body: List[Assign] = field(default_factory=list)
    label: Optional[str] = None
    line: int = 0


@dataclass
class If:
    cond: Any
    then: List[Any] = field(default_factory=list)
    orelse: List[Any] = field(default_factory=list)
    label: Optional[str] = None
    line: int = 0


@dataclass
class Loop:
    body: List[Any] = field(default_factory=list)
    label: Optional[str] = None
    line: int = 0


# ---- верхний уровень -------------------------------------------------------
@dataclass
class Decl:
    name: str
    kind: str          # "bool" | "int"
    lo: int
    hi: int
    init: int
    line: int = 0


@dataclass
class Process:
    name: str
    body: List[Any]
    line: int = 0


@dataclass
class Spec:
    name: str
    kind: str          # "deadlock" | "ltl"
    formula: Any       # кортежная формула LTL либо None
    text: str = ""
    line: int = 0


@dataclass
class Model:
    decls: List[Decl]
    processes: List[Process]
    specs: List[Spec]


def expr_str(e):
    """Печать выражения в исходной нотации SynVer-PL."""
    if isinstance(e, Num):
        return str(e.value)
    if isinstance(e, BoolLit):
        return "true" if e.value else "false"
    if isinstance(e, Var):
        return e.name
    if isinstance(e, LabelAt):
        return f"{e.proc}@{e.label}"
    if isinstance(e, Unary):
        return f"{e.op}{_wrap(e.operand)}"
    if isinstance(e, Binary):
        return f"{_wrap(e.left)} {e.op} {_wrap(e.right)}"
    raise TypeError(e)


def _wrap(e):
    s = expr_str(e)
    return f"({s})" if isinstance(e, Binary) else s
