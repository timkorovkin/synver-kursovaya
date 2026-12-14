"""Генерация программы на Python (threading) по модели."""
from ..lang import ast as A
from ..lang.parser import parse
from ..lang.checker import check
from .common import expr_to


# Каждый оператор модели выполняется под общей блокировкой, чтобы воспроизвести
# семантику чередования; для await используется активное ожидание с уступкой потока.
def generate(source):
    model = parse(source)
    check(model)
    out = []
    w = out.append
    w("# Сгенерировано системой SynVer. Каждый оператор модели выполняется атомарно")
    w("# под глобальной блокировкой, что воспроизводит семантику чередования.")
    w("import threading")
    w("import time")
    w("")
    w("ITERATIONS = 1000   # число повторений каждого цикла loop")
    w("_g = threading.Lock()")
    init = ", ".join(f'"{d.name}": {bool(d.init) if d.kind == "bool" else d.init}' for d in model.decls)
    w("S = {" + init + "}")
    w("")
    w("")
    w("def hook(proc, label):")
    w('    """Вызывается перед оператором с меткой; переопределите для наблюдения."""')
    w("")
    for p in model.processes:
        w("")
        w(f"def {p.name}():")
        body = _block(p.body, p.name, 1)
        out.extend(body or ["    pass"])
        w("")
    w("")
    w("def run():")
    w("    threads = [threading.Thread(target=f) for f in (" + ", ".join(p.name for p in model.processes) + ",)]")
    w("    for t in threads:")
    w("        t.start()")
    w("    for t in threads:")
    w("        t.join()")
    w("")
    w("")
    w('if __name__ == "__main__":')
    w("    run()")
    w('    print("готово", S)')
    return "\n".join(out) + "\n"


def _block(stmts, proc, depth):
    lines = []
    for st in stmts:
        lines.extend(_stmt(st, proc, depth))
    return lines


# Оператор -> строки кода; перед оператором с меткой вызывается hook(процесс, метка).
def _stmt(st, proc, d):
    ind = "    " * d
    lines = []
    label = getattr(st, "label", None)
    if label:
        lines.append(f'{ind}hook("{proc}", "{label}")')
    if isinstance(st, A.Skip):
        lines.append(f"{ind}pass")
    elif isinstance(st, A.Assign):
        lines.append(f"{ind}with _g:")
        lines.append(f'{ind}    S["{st.target}"] = {_val(st, st.expr)}')
    elif isinstance(st, A.Await):
        lines.append(f"{ind}while True:")
        lines.append(f"{ind}    with _g:")
        lines.append(f"{ind}        if {expr_to(st.guard, 'python')}:")
        for a in st.body:
            lines.append(f'{ind}            S["{a.target}"] = {_val(a, a.expr)}')
        lines.append(f"{ind}            break")
        lines.append(f"{ind}    time.sleep(0)")
    elif isinstance(st, A.If):
        lines.append(f"{ind}with _g:")
        lines.append(f"{ind}    _c = {expr_to(st.cond, 'python')}")
        lines.append(f"{ind}if _c:")
        lines.extend(_block(st.then, proc, d + 1) or [f"{ind}    pass"])
        if st.orelse:
            lines.append(f"{ind}else:")
            lines.extend(_block(st.orelse, proc, d + 1))
    elif isinstance(st, A.Loop):
        lines.append(f"{ind}for _ in range(ITERATIONS):")
        lines.extend(_block(st.body, proc, d + 1))
    return lines


def _val(st, expr):
    return expr_to(expr, "python")
