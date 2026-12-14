"""Лексический анализатор SynVer-PL."""
from ..errors import ModelError

KEYWORDS = {
    "shared", "bool", "int", "process", "await", "if", "else", "loop",
    "skip", "spec", "true", "false", "deadlock_free",
}
SYMS3 = {"<->"}
SYMS2 = {"->", "&&", "||", "==", "!=", "<=", ">=", ".."}
SYMS1 = set("{}()[];:,=<>+-*%!@")


class Token:
    __slots__ = ("kind", "text", "line", "col")

    def __init__(self, kind, text, line, col):
        self.kind, self.text, self.line, self.col = kind, text, line, col

    def __repr__(self):
        return f"Token({self.kind},{self.text!r},{self.line}:{self.col})"


# Лексер возвращает список токенов с позицией (строка, столбец) для сообщений об ошибках.
def tokenize(src):
    toks, i, n, line, col = [], 0, len(src), 1, 1

    def adv(k=1):
        nonlocal i, line, col
        for _ in range(k):
            if i < n and src[i] == "\n":
                line += 1
                col = 1
            else:
                col += 1
            i += 1

    while i < n:
        c = src[i]
        if c in " \t\r\n":
            adv()
        elif src.startswith("//", i):
            while i < n and src[i] != "\n":
                adv()
        # Многострочный комментарий; незакрытый комментарий — ошибка с позицией начала.
        elif src.startswith("/*", i):
            sl, sc = line, col
            adv(2)
            while i < n and not src.startswith("*/", i):
                adv()
            if i >= n:
                raise ModelError("не закрыт комментарий /*", sl, sc)
            adv(2)
        elif c.isdigit():
            j = i
            while j < n and src[j].isdigit():
                j += 1
            toks.append(Token("int", src[i:j], line, col))
            adv(j - i)
        elif c.isalpha() or c in "_$":
            j = i
            while j < n and (src[j].isalnum() or src[j] in "_$"):
                j += 1
            text = src[i:j]
            kind = "kw" if text in KEYWORDS else "ident"
            toks.append(Token(kind, text, line, col))
            adv(j - i)
        # Составные символы разбираются по принципу самой длинной подстроки: <->, затем ->, &&, ...
        elif src[i:i + 3] in SYMS3:
            toks.append(Token("sym", src[i:i + 3], line, col))
            adv(3)
        elif src[i:i + 2] in SYMS2:
            toks.append(Token("sym", src[i:i + 2], line, col))
            adv(2)
        elif c in SYMS1:
            toks.append(Token("sym", c, line, col))
            adv()
        else:
            raise ModelError(f"недопустимый символ {c!r}", line, col)
    toks.append(Token("eof", "", line, col))
    return toks
