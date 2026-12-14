"""Генерация программы на Go (горутины и sync.Mutex) по модели."""
from ..lang import ast as A
from ..lang.parser import parse
from ..lang.checker import check
from .common import expr_to


# Горутины и один мьютекс: атомарность операторов модели обеспечивается блокировкой.
def generate(source):
    model = parse(source)
    check(model)
    out = []
    w = out.append
    w("// Сгенерировано системой SynVer. Каждый оператор модели выполняется атомарно")
    w("// под глобальным мьютексом, что воспроизводит семантику чередования.")
    w("package main")
    w("")
    w('import (\n\t"fmt"\n\t"runtime"\n\t"sync"\n)')
    w("")
    w("const iterations = 1000")
    w("")
    w("var mu sync.Mutex")
    w("var _ = runtime.Gosched")
    w("")
    for d in model.decls:
        if d.kind == "bool":
            w(f"var {d.name} bool = {'true' if d.init else 'false'}")
        else:
            w(f"var {d.name} int = {d.init}")
    w("")
    w("func hook(proc, label string) {}")
    counter = [0]
    for p in model.processes:
        w("")
        w(f"func {p.name}(wg *sync.WaitGroup) {{")
        w("\tdefer wg.Done()")
        out.extend(_block(p.body, p.name, 1, counter))
        w("}")
    w("")
    w("func main() {")
    w("\tvar wg sync.WaitGroup")
    w(f"\twg.Add({len(model.processes)})")
    for p in model.processes:
        w(f"\tgo {p.name}(&wg)")
    w("\twg.Wait()")
    w('\tfmt.Println("готово")')
    w("}")
    return "\n".join(out) + "\n"


def _block(stmts, proc, d, counter):
    lines = []
    for st in stmts:
        lines.extend(_stmt(st, proc, d, counter))
    return lines


# Оператор -> строки на Go; счётчик counter даёт уникальные имена временных переменных.
def _stmt(st, proc, d, counter):
    ind = "\t" * d
    lines = []
    label = getattr(st, "label", None)
    if label:
        lines.append(f'{ind}hook("{proc}", "{label}")')
    if isinstance(st, A.Skip):
        lines.append(f"{ind}// skip")
    elif isinstance(st, A.Assign):
        lines += [f"{ind}mu.Lock()", f"{ind}{st.target} = {expr_to(st.expr, 'go')}", f"{ind}mu.Unlock()"]
    elif isinstance(st, A.Await):
        lines += [f"{ind}for {{", f"{ind}\tmu.Lock()", f"{ind}\tif {expr_to(st.guard, 'go')} {{"]
        for a in st.body:
            lines.append(f"{ind}\t\t{a.target} = {expr_to(a.expr, 'go')}")
        lines += [f"{ind}\t\tmu.Unlock()", f"{ind}\t\tbreak", f"{ind}\t}}",
                  f"{ind}\tmu.Unlock()", f"{ind}\truntime.Gosched()", f"{ind}}}"]
    elif isinstance(st, A.If):
        counter[0] += 1
        c = f"c{counter[0]}"
        lines += [f"{ind}mu.Lock()", f"{ind}{c} := {expr_to(st.cond, 'go')}", f"{ind}mu.Unlock()",
                  f"{ind}if {c} {{"]
        lines += _block(st.then, proc, d + 1, counter)
        if st.orelse:
            lines.append(f"{ind}}} else {{")
            lines += _block(st.orelse, proc, d + 1, counter)
        lines.append(f"{ind}}}")
    elif isinstance(st, A.Loop):
        counter[0] += 1
        it = f"it{counter[0]}"
        lines.append(f"{ind}for {it} := 0; {it} < iterations; {it}++ {{")
        lines += _block(st.body, proc, d + 1, counter)
        lines.append(f"{ind}}}")
    return lines
