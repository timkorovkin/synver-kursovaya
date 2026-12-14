"""Библиотека демонстрационных примеров."""
import os

_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "examples")

_META = [
    ("peterson", "Алгоритм Петерсона", "verify",
     "Взаимное исключение для двух процессов; живость выполняется только при справедливости."),
    ("naive_mutex", "Наивный протокол взаимного исключения", "verify",
     "Проверка флага и его установка разнесены: инвариант нарушается."),
    ("philosophers_deadlock", "Обедающие философы: тупик", "verify",
     "Три философа берут левую вилку, затем правую."),
    ("philosophers_ordered", "Обедающие философы: упорядочение ресурсов", "verify",
     "Последний философ берёт вилки в обратном порядке, тупиков нет."),
    ("producer_consumer", "Производитель и потребитель", "verify",
     "Ограниченный буфер на две ячейки."),
    ("peterson_template", "Шаблон синтеза протокола взаимного исключения", "synthesize",
     "Дырки: порядок присваиваний, значение turn, охранное условие."),
]


# Примеры читаются из каталога examples при каждом обращении.
def list_examples():
    out = []
    for ident, title, kind, desc in _META:
        with open(os.path.join(_DIR, ident + ".svp"), encoding="utf-8") as f:
            out.append({"id": ident, "title": title, "kind": kind, "description": desc, "source": f.read()})
    return out
