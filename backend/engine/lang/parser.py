"""Синтаксический анализатор SynVer-PL (рекурсивный спуск).

Грамматика (сокращённо):
  program  := (decl | process | spec)*
  decl     := 'shared' ('bool' | 'int' '[' N '..' N ']') IDENT '=' expr ';'
  process  := 'process' IDENT ['[' N ']'] '{' stmt* '}'
  stmt     := [IDENT ':'] ( 'skip' ';' | IDENT '=' expr ';'
              | 'await' '(' expr ')' (';' | '{' assign* '}')
              | 'if' '(' expr ')' block ['else' (block | if)] | 'loop' block )
  spec     := 'spec' IDENT ':' ('deadlock_free' | ltl) ';'
Размноженные процессы 'process P[N]' подставляют $i (номер) и $j (следующий
по кругу) в идентификаторы и числа.
"""
from ..errors import ModelError
from . import ast as A
from .lexer import tokenize, Token

CMP_OPS = {"==", "!=", "<", "<=", ">", ">="}
ARITH_OPS = {"+", "-", "*", "%"}
LTL_UNARY = {"X", "F", "G"}


class Parser:
    def __init__(self, src):
        self.src = src
        self.toks = tokenize(src)
        self.pos = 0
        self.subst = None
        self.in_spec = False

    # ---- работа с потоком токенов -------------------------------------
    # Подстановка параметров размноженного процесса в идентификаторы и числа:
    # идентификатор flag$i в экземпляре P1 превращается в flag1, а $j в число.
    def _apply_subst(self, t):
        if not self.subst or "$" not in t.text:
            return t
        text = t.text
        for key, val in self.subst.items():
            text = text.replace("$" + key, val)
        if "$" in text:
            raise ModelError(f"неизвестный параметр в {t.text!r}", t.line, t.col)
        kind = "int" if text.isdigit() else t.kind
        return Token(kind, text, t.line, t.col)

    @property
    def tok(self):
        return self._apply_subst(self.toks[self.pos])

    def peek(self, k=1):
        idx = min(self.pos + k, len(self.toks) - 1)
        return self._apply_subst(self.toks[idx])

    def adv(self):
        t = self.tok
        if t.kind != "eof":
            self.pos += 1
        return t

    def err(self, msg, t=None):
        t = t or self.tok
        raise ModelError(msg, t.line, t.col)

    def is_sym(self, s):
        t = self.tok
        return t.kind == "sym" and t.text == s

    def is_kw(self, s):
        t = self.tok
        return t.kind == "kw" and t.text == s

    def expect_sym(self, s):
        if not self.is_sym(s):
            self.err(f"ожидалось {s!r}, найдено {self.tok.text or 'конец текста'!r}")
        return self.adv()

    def expect_kw(self, s):
        if not self.is_kw(s):
            self.err(f"ожидалось ключевое слово {s!r}")
        return self.adv()

    def expect_ident(self, what="имя"):
        t = self.tok
        if t.kind != "ident":
            self.err(f"ожидалось {what}")
        return self.adv()

    def expect_int(self):
        neg = False
        if self.is_sym("-"):
            self.adv()
            neg = True
        t = self.tok
        if t.kind != "int":
            self.err("ожидалось целое число")
        self.adv()
        return -int(t.text) if neg else int(t.text)

    # ---- верхний уровень ---------------------------------------------
    # Программа состоит из объявлений общих переменных, процессов и спецификаций
    # в произвольном порядке; хотя бы один процесс обязателен.
    def parse_program(self):
        decls, procs, specs = [], [], []
        while self.tok.kind != "eof":
            if self.is_kw("shared"):
                decls.append(self.parse_decl())
            elif self.is_kw("process"):
                procs.extend(self.parse_process())
            elif self.is_kw("spec"):
                specs.append(self.parse_spec())
            else:
                self.err("ожидалось shared, process или spec")
        if not procs:
            raise ModelError("в модели нет ни одного процесса", 1, 1)
        return A.Model(decls, procs, specs)

    # Объявление общей переменной: тип (bool или int[a..b]), имя и начальное значение.
    def parse_decl(self):
        start = self.expect_kw("shared")
        if self.is_kw("bool"):
            self.adv()
            kind, lo, hi = "bool", 0, 1
        elif self.is_kw("int"):
            self.adv()
            self.expect_sym("[")
            lo = self.expect_int()
            self.expect_sym("..")
            hi = self.expect_int()
            self.expect_sym("]")
            if lo > hi:
                self.err("нижняя граница диапазона больше верхней", start)
            kind = "int"
        else:
            self.err("ожидался тип bool или int[a..b]")
        name = self.expect_ident("имя переменной")
        self.expect_sym("=")
        init = self.parse_const(kind)
        self.expect_sym(";")
        return A.Decl(name.text, kind, lo, hi, init, start.line)

    # Начальное значение — константа: true/false для bool либо целое число.
    def parse_const(self, kind):
        t = self.tok
        if kind == "bool":
            if self.is_kw("true"):
                self.adv()
                return 1
            if self.is_kw("false"):
                self.adv()
                return 0
            self.err("начальное значение bool должно быть true или false")
        return self.expect_int()

    # Процесс; запись P[N] размножает тело N раз, повторно разбирая те же токены
    # с разными значениями параметров $i, $j.
    def parse_process(self):
        start = self.expect_kw("process")
        name = self.expect_ident("имя процесса")
        count = None
        if self.is_sym("["):
            self.adv()
            count = self.expect_int()
            self.expect_sym("]")
            if count < 1:
                self.err("число экземпляров процесса должно быть положительным", name)
        self.expect_sym("{")
        body_start = self.pos
        if count is None:
            body = self.parse_stmts_until("}")
            self.expect_sym("}")
            return [A.Process(name.text, body, start.line)]
        procs = []
        for i in range(count):
            self.pos = body_start
            # Параметры экземпляра: свой номер, следующий по кругу и общее число экземпляров.
            self.subst = {"i": str(i), "j": str((i + 1) % count), "n": str(count)}
            body = self.parse_stmts_until("}")
            self.subst = None
            procs.append(A.Process(f"{name.text}{i}", body, start.line))
        self.pos_after_replica()
        return procs

    # После последней реплики указатель стоит на закрывающей скобке общего тела.
    def pos_after_replica(self):
        # после последней реплики указатель стоит на '}' тела
        self.expect_sym("}")

    # ---- операторы ---------------------------------------------------
    # Оператор с необязательной меткой перед ним (метка нужна для предикатов P@метка).
    def parse_stmts_until(self, closing):
        stmts = []
        while not self.is_sym(closing):
            if self.tok.kind == "eof":
                self.err(f"не найден {closing!r}")
            stmts.append(self.parse_stmt())
        return stmts

    def parse_block(self):
        self.expect_sym("{")
        body = self.parse_stmts_until("}")
        self.expect_sym("}")
        return body

    def parse_stmt(self):
        label = None
        t = self.tok
        if t.kind == "ident" and self.peek().kind == "sym" and self.peek().text == ":":
            label = t.text
            self.adv()
            self.adv()
            t = self.tok
        line = t.line
        if self.is_kw("skip"):
            self.adv()
            self.expect_sym(";")
            return A.Skip(label, line)
        # await (g); блокирует процесс до истинности g;
        # await (g) { ... } — проверка и тело выполняются одним атомарным действием.
        if self.is_kw("await"):
            self.adv()
            self.expect_sym("(")
            guard = self.parse_expr()
            self.expect_sym(")")
            body = []
            if self.is_sym("{"):
                self.adv()
                while not self.is_sym("}"):
                    body.append(self.parse_assign())
                self.expect_sym("}")
            else:
                self.expect_sym(";")
            return A.Await(guard, body, label, line)
        # Ветвление; конструкция else if разбирается как вложенный if в ветке else.
        if self.is_kw("if"):
            self.adv()
            self.expect_sym("(")
            cond = self.parse_expr()
            self.expect_sym(")")
            then = self.parse_block()
            orelse = []
            if self.is_kw("else"):
                self.adv()
                if self.is_kw("if"):
                    orelse = [self.parse_stmt()]
                else:
                    orelse = self.parse_block()
            return A.If(cond, then, orelse, label, line)
        if self.is_kw("loop"):
            self.adv()
            return A.Loop(self.parse_block(), label, line)
        if t.kind == "ident":
            a = self.parse_assign()
            a.label = label
            return a
        self.err("ожидался оператор")

    def parse_assign(self):
        t = self.expect_ident("имя переменной")
        self.expect_sym("=")
        e = self.parse_expr()
        self.expect_sym(";")
        return A.Assign(t.text, e, None, t.line)

    # ---- выражения ---------------------------------------------------
    def parse_expr(self):
        return self.parse_imp()

    def _bin(self, op, l, r, t):
        return A.Binary(op, l, r, t.line, t.col)

    # Приоритеты операций от низшего к высшему: ->, ||, &&, == и !=, отношения,
    # + и -, * и %, унарные ! и -.
    def parse_imp(self):
        l = self.parse_or()
        if self.is_sym("->"):
            t = self.adv()
            return self._bin("->", l, self.parse_imp(), t)
        return l

    def parse_or(self):
        l = self.parse_and()
        while self.is_sym("||"):
            t = self.adv()
            l = self._bin("||", l, self.parse_and(), t)
        return l

    def parse_and(self):
        l = self.parse_eq()
        while self.is_sym("&&"):
            t = self.adv()
            l = self._bin("&&", l, self.parse_eq(), t)
        return l

    def parse_eq(self):
        l = self.parse_rel()
        while self.tok.kind == "sym" and self.tok.text in ("==", "!="):
            t = self.adv()
            l = self._bin(t.text, l, self.parse_rel(), t)
        return l

    def parse_rel(self):
        l = self.parse_add()
        while self.tok.kind == "sym" and self.tok.text in ("<", "<=", ">", ">="):
            t = self.adv()
            l = self._bin(t.text, l, self.parse_add(), t)
        return l

    def parse_add(self):
        l = self.parse_mul()
        while self.tok.kind == "sym" and self.tok.text in ("+", "-"):
            t = self.adv()
            l = self._bin(t.text, l, self.parse_mul(), t)
        return l

    def parse_mul(self):
        l = self.parse_unary()
        while self.tok.kind == "sym" and self.tok.text in ("*", "%"):
            t = self.adv()
            l = self._bin(t.text, l, self.parse_unary(), t)
        return l

    def parse_unary(self):
        if self.is_sym("!") or self.is_sym("-"):
            t = self.adv()
            return A.Unary(t.text, self.parse_unary(), t.line, t.col)
        return self.parse_primary()

    # Первичное выражение: число, константа, переменная, P@метка (только в спецификациях)
    # или выражение в скобках.
    def parse_primary(self):
        t = self.tok
        if t.kind == "int":
            self.adv()
            return A.Num(int(t.text), t.line, t.col)
        if self.is_kw("true") or self.is_kw("false"):
            self.adv()
            return A.BoolLit(t.text == "true", t.line, t.col)
        if t.kind == "ident":
            self.adv()
            if self.is_sym("@"):
                if not self.in_spec:
                    self.err("предикат P@метка допустим только в спецификациях")
                self.adv()
                lab = self.expect_ident("метка")
                return A.LabelAt(t.text, lab.text, t.line, t.col)
            return A.Var(t.text, t.line, t.col)
        if self.is_sym("("):
            self.adv()
            e = self.parse_expr()
            self.expect_sym(")")
            return e
        self.err(f"ожидалось выражение, найдено {t.text or 'конец текста'!r}")

    # ---- спецификации ------------------------------------------------
    # Спецификация: deadlock_free либо формула LTL; текст формулы сохраняется для отчётов.
    def parse_spec(self):
        start = self.expect_kw("spec")
        name = self.expect_ident("имя спецификации")
        self.expect_sym(":")
        self.in_spec = True
        first = self.pos
        if self.is_kw("deadlock_free"):
            self.adv()
            formula, kind = None, "deadlock"
        else:
            formula, kind = self.parse_ltl(), "ltl"
        end = self.pos
        self.expect_sym(";")
        self.in_spec = False
        text = " ".join(t.text for t in self.toks[first:end])
        return A.Spec(name.text, kind, formula, text, start.line)

    # Приоритеты LTL от низшего к высшему: ->/<->, ||, &&, U/R, унарные !, X, F, G.
    def parse_ltl(self):
        l = self.ltl_or()
        if self.is_sym("->"):
            self.adv()
            return ("imp", l, self.parse_ltl())
        if self.is_sym("<->"):
            self.adv()
            return ("iff", l, self.parse_ltl())
        return l

    def ltl_or(self):
        l = self.ltl_and()
        while self.is_sym("||"):
            self.adv()
            l = ("or", l, self.ltl_and())
        return l

    def ltl_and(self):
        l = self.ltl_until()
        while self.is_sym("&&"):
            self.adv()
            l = ("and", l, self.ltl_until())
        return l

    # U и R правоассоциативны и связывают сильнее && и ||.
    def ltl_until(self):
        l = self.ltl_unary()
        t = self.tok
        if t.kind == "ident" and t.text in ("U", "R"):
            self.adv()
            return (t.text, l, self.ltl_until())
        return l

    def ltl_unary(self):
        t = self.tok
        if self.is_sym("!"):
            self.adv()
            return ("not", self.ltl_unary())
        if t.kind == "ident" and t.text in LTL_UNARY:
            self.adv()
            return (t.text, self.ltl_unary())
        return self.ltl_primary()

    # Круглая скобка может начинать подформулу LTL или арифметическое выражение,
    # например (a + b) == c: сначала пробуем первое, при неудаче откатываемся.
    def ltl_primary(self):
        if self.is_sym("("):
            save = self.pos
            try:
                self.adv()
                f = self.parse_ltl()
                self.expect_sym(")")
                nt = self.tok
                if not (nt.kind == "sym" and (nt.text in CMP_OPS or nt.text in ARITH_OPS)):
                    return f
            except ModelError:
                pass
            self.pos = save
            return self.ltl_atom()
        t = self.tok
        if (self.is_kw("true") or self.is_kw("false")):
            nt = self.peek()
            if not (nt.kind == "sym" and nt.text in CMP_OPS):
                self.adv()
                return ("true",) if t.text == "true" else ("false",)
        return self.ltl_atom()

    # Атом формулы: арифметическое выражение с необязательным сравнением.
    def ltl_atom(self):
        l = self.parse_add()
        if self.tok.kind == "sym" and self.tok.text in CMP_OPS:
            t = self.adv()
            r = self.parse_add()
            l = A.Binary(t.text, l, r, t.line, t.col)
        return ("ap", l)


def parse(src):
    return Parser(src).parse_program()
