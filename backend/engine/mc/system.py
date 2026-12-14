"""Компиляция модели в систему переходов (структуру Крипке)."""
from ..errors import ModelError, ModelRuntimeError
from ..lang import ast as A
from ..lang.parser import parse
from ..lang.checker import check

ASSIGN, SKIP, AWAIT, BRANCH = 0, 1, 2, 3


class _Ref:
    """Отложенная ссылка на счётчик команд (для замыкания циклов)."""
    __slots__ = ("target",)

    def __init__(self):
        self.target = None


# Система переходов модели: состояние — кортеж из счётчиков команд процессов
# и значений общих переменных; переход — одно атомарное действие одного процесса.
class System:
    def __init__(self, model, info):
        self.model = model
        self.info = info
        self.proc_names = [p.name for p in model.processes]
        self.nproc = len(self.proc_names)
        self.var_names = list(info.var_order)
        # Индексы переменных в кортеже состояния идут после счётчиков команд процессов.
        self.var_index = {n: self.nproc + i for i, n in enumerate(self.var_names)}
        self.var_decl = [info.vars[n] for n in self.var_names]
        self.code = []
        self.entry = []
        self.labels = []   # на процесс: метка -> pc
        self.pc_names = []  # на процесс: pc -> метка
        for p in model.processes:
            self._compile_process(p)
        init = list(self.entry) + [d.init for d in self.var_decl]
        self.initial_state = tuple(init)
        self.cache_successors = False   # кэш нужен только при многократных обходах
        self._succ_cache = {}

    # ---- выражения -----------------------------------------------------
    # Выражение компилируется в замыкание над кортежем состояния,
    # поэтому при обходе дерево повторно не разбирается.
    def compile_expr(self, e):
        if isinstance(e, A.Num):
            v = e.value
            return lambda s: v
        if isinstance(e, A.BoolLit):
            v = 1 if e.value else 0
            return lambda s: v
        if isinstance(e, A.Var):
            i = self.var_index[e.name]
            return lambda s: s[i]
        # P@метка истинно, когда счётчик команд процесса равен номеру инструкции метки.
        if isinstance(e, A.LabelAt):
            p = self.proc_names.index(e.proc)
            pc = self.labels[p][e.label]
            return lambda s: s[p] == pc
        if isinstance(e, A.Unary):
            f = self.compile_expr(e.operand)
            if e.op == "!":
                return lambda s: not f(s)
            return lambda s: -f(s)
        if isinstance(e, A.Binary):
            l, r, op = self.compile_expr(e.left), self.compile_expr(e.right), e.op
            if op == "&&":
                return lambda s: bool(l(s)) and bool(r(s))
            if op == "||":
                return lambda s: bool(l(s)) or bool(r(s))
            if op == "->":
                return lambda s: (not l(s)) or bool(r(s))
            if op == "==":
                return lambda s: l(s) == r(s)
            if op == "!=":
                return lambda s: l(s) != r(s)
            if op == "<":
                return lambda s: l(s) < r(s)
            if op == "<=":
                return lambda s: l(s) <= r(s)
            if op == ">":
                return lambda s: l(s) > r(s)
            if op == ">=":
                return lambda s: l(s) >= r(s)
            if op == "+":
                return lambda s: l(s) + r(s)
            if op == "-":
                return lambda s: l(s) - r(s)
            if op == "*":
                return lambda s: l(s) * r(s)
            if op == "%":
                def mod(s):
                    d = r(s)
                    if d == 0:
                        raise ModelRuntimeError("деление на ноль")
                    return l(s) % d
                return mod
        raise TypeError(e)

    # ---- процессы --------------------------------------------------------
    # Процесс компилируется в список атомарных инструкций. Операторы обходятся с конца,
    # чтобы каждая инструкция знала номер следующей.
    def _compile_process(self, proc):
        pidx = len(self.code)
        code, labels = [], {}
        self.code.append(code)
        self.labels.append(labels)
        END = _Ref()

        # Добавление инструкции в код процесса; возвращает её номер.
        def emit(ins):
            code.append(ins)
            return len(code) - 1

        # Блок компилируется с конца: оператор получает номер следующей инструкции.
        def block(stmts, nxt):
            entry = nxt
            for st in reversed(stmts):
                entry = stmt(st, entry)
            return entry

        def assigns(lst):
            out = []
            for a in lst:
                out.append((self.var_index[a.target], self.compile_expr(a.expr)))
            return out

        def stmt(st, nxt):
            if isinstance(st, A.Skip):
                entry = emit([SKIP, None, None, nxt, "skip"])
            elif isinstance(st, A.Assign):
                entry = emit([ASSIGN, self.var_index[st.target], self.compile_expr(st.expr), nxt,
                              f"{st.target} = {A.expr_str(st.expr)}"])
            elif isinstance(st, A.Await):
                g = self.compile_expr(st.guard)
                text = f"await ({A.expr_str(st.guard)})"
                if st.body:
                    text += " { " + " ".join(f"{a.target} = {A.expr_str(a.expr)};" for a in st.body) + " }"
                entry = emit([AWAIT, g, assigns(st.body), nxt, text])
            # Ветвление выполняется одним атомарным действием (проверка условия), далее — одна из веток.
            elif isinstance(st, A.If):
                te = block(st.then, nxt)
                ee = block(st.orelse, nxt)
                entry = emit([BRANCH, self.compile_expr(st.cond), te, ee, f"if ({A.expr_str(st.cond)})"])
            # Цикл замыкается отложенной ссылкой: после тела управление возвращается
            # на его начало, а ссылка разрешается после компиляции тела.
            elif isinstance(st, A.Loop):
                head = _Ref()
                body_entry = block(st.body, head)
                head.target = body_entry
                entry = body_entry
            else:
                raise TypeError(st)
            if getattr(st, "label", None):
                labels[st.label] = entry
            return entry

        entry = block(proc.body, END)

        # Разрешение цепочки отложенных ссылок в конкретный номер инструкции.
        def res(x):
            while isinstance(x, _Ref):
                x = x.target
            return x

        # Номер, равный длине кода, означает завершение процесса.
        END.target = len(code)
        entry = res(entry)
        for ins in code:
            if ins[0] == BRANCH:
                ins[2], ins[3] = res(ins[2]), res(ins[3])
            else:
                ins[3] = res(ins[3])
        for k in list(labels):
            labels[k] = res(labels[k])
        self.entry.append(entry)
        names = {}
        for k, v in labels.items():
            names.setdefault(v, k)
        self.pc_names.append(names)

    # ---- семантика переходов -----------------------------------------
    # Запись значения в переменную с проверкой диапазона её типа.
    def _store(self, s, vi, val):
        d = self.var_decl[vi - self.nproc]
        val = int(val)
        if not d.lo <= val <= d.hi:
            raise ModelRuntimeError(
                f"переменная {d.name}: значение {val} вне диапазона {d.lo}..{d.hi}")
        return val

    # Все переходы из состояния: каждый процесс выполняет не более одного
    # атомарного действия (семантика чередования).
    def successors(self, s):
        """Список пар (номер процесса, следующее состояние)."""
        if self.cache_successors:
            c = self._succ_cache.get(s)
            if c is not None:
                return c
        res = []
        for p in range(self.nproc):
            code = self.code[p]
            pc = s[p]
            if pc >= len(code):
                continue
            ins = code[pc]
            k = ins[0]
            if k == ASSIGN:
                t = list(s)
                t[ins[1]] = self._store(s, ins[1], ins[2](s))
                t[p] = ins[3]
                res.append((p, tuple(t)))
            elif k == SKIP:
                t = list(s)
                t[p] = ins[3]
                res.append((p, tuple(t)))
            # await доступен только при истинном охранном условии; присваивания тела
            # выполняются последовательно и неделимо.
            elif k == AWAIT:
                if ins[1](s):
                    t = list(s)
                    for vi, fn in ins[2]:
                        t[vi] = self._store(s, vi, fn(tuple(t)))
                    t[p] = ins[3]
                    res.append((p, tuple(t)))
            # Ветвление всегда доступно: выбирается ветка по значению условия.
            else:  # BRANCH
                t = list(s)
                t[p] = ins[2] if ins[1](s) else ins[3]
                res.append((p, tuple(t)))
        if self.cache_successors:
            self._succ_cache[s] = res
        return res

    # Множество процессов, которые могут выполнить действие в состоянии.
    def enabled(self, s):
        return {p for p, _ in self.successors(s)}

    # Все ли процессы дошли до конца своего кода.
    def terminated(self, s):
        return all(s[p] >= len(self.code[p]) for p in range(self.nproc))

    # Тупик: переходов нет, но завершились не все процессы.
    def is_deadlock(self, s):
        return not self.successors(s) and not self.terminated(s)

    # ---- представление ------------------------------------------------
    # Имя положения процесса: метка, номер инструкции или end.
    def pc_name(self, p, pc):
        if pc >= len(self.code[p]):
            return "end"
        return self.pc_names[p].get(pc, f"#{pc}")

    # Читаемое представление состояния для контрпримеров и интерфейса.
    def describe(self, s):
        return {
            "vars": {n: (bool(s[self.var_index[n]]) if self.var_decl[i].kind == "bool" else s[self.var_index[n]])
                     for i, n in enumerate(self.var_names)},
            "pc": {self.proc_names[p]: self.pc_name(p, s[p]) for p in range(self.nproc)},
        }

    # Текст инструкции, которая будет выполнена процессом p в состоянии s.
    def action_text(self, s, p):
        if p is None:
            return "(повтор состояния)"
        return self.code[p][s[p]][4]


# Разбор, контроль и компиляция модели за один вызов.
def build_system(source):
    model = parse(source)
    info = check(model)
    return System(model, info)
