"""Шаблоны синтеза: модель SynVer-PL с дырками ??имя.

Заголовок шаблона задаёт области дырок:
    hole guard in { "true", "!flag$j", "turn == $i" };
Каждая альтернатива — фрагмент исходного текста, подставляемый вместо ??guard.
Фрагменты могут содержать другие дырки (например, ??val).
"""
import itertools
import re

from ..errors import ModelError

HOLE_DECL = re.compile(r'hole\s+(\w+)\s+in\s*\{(.*?)\}\s*;', re.S)
STRING = re.compile(r'"((?:[^"\\]|\\.)*)"')


# Шаблон: текст модели без заголовка hole и таблица областей значений дырок.
class Template:
    def __init__(self, source):
        self.holes = {}      # имя -> список альтернатив (порядок объявления)
        pieces = []
        last = 0
        for m in HOLE_DECL.finditer(source):
            name = m.group(1)
            alts = STRING.findall(m.group(2))
            if not alts:
                raise ModelError(f"у дырки {name!r} нет альтернатив",
                                 source[:m.start()].count("\n") + 1, 1)
            if name in self.holes:
                raise ModelError(f"повторное объявление дырки {name!r}",
                                 source[:m.start()].count("\n") + 1, 1)
            self.holes[name] = alts
            pieces.append(source[last:m.start()])
            pieces.append("\n" * m.group(0).count("\n"))   # сохраняем нумерацию строк
            last = m.end()
        pieces.append(source[last:])
        self.body = "".join(pieces)
        used = set(re.findall(r'\?\?(\w+)', self.body))
        for alts in self.holes.values():
            for a in alts:
                used |= set(re.findall(r'\?\?(\w+)', a))
        unknown = used - set(self.holes)
        if unknown:
            raise ModelError(f"не объявлена дырка {sorted(unknown)[0]!r}")
        if not self.holes:
            raise ModelError("в шаблоне нет ни одной дырки (hole ... in { ... };)")

    @property
    def names(self):
        return list(self.holes)

    def size(self):
        n = 1
        for alts in self.holes.values():
            n *= len(alts)
        return n

    # Кандидаты — декартово произведение областей дырок в порядке объявления.
    def candidates(self):
        """Кандидаты — кортежи индексов альтернатив в порядке объявления дырок."""
        return itertools.product(*[range(len(a)) for a in self.holes.values()])

    # Подстановка выбранных фрагментов; повторные проходы нужны для вложенных дырок.
    def instantiate(self, cand):
        choice = {n: self.holes[n][i] for n, i in zip(self.holes, cand)}
        text = self.body
        for _ in range(8):   # вложенные дырки
            new = re.sub(r'\?\?(\w+)', lambda m: choice[m.group(1)], text)
            if new == text:
                break
            text = new
        return text

    def describe(self, cand):
        return {n: self.holes[n][i] for n, i in zip(self.holes, cand)}

    # Простота решения: суммарная длина выбранных фрагментов (меньше — проще).
    def score(self, cand):
        """Простота решения: суммарная длина выбранных фрагментов."""
        return sum(len(self.holes[n][i]) for n, i in zip(self.holes, cand))
