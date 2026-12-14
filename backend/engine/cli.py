"""Командная строка: python -m engine.cli {verify|synth|codegen|check} файл.svp"""
import argparse
import json
import sys

from .runner import run_job


def main(argv=None):
    ap = argparse.ArgumentParser(prog="engine.cli", description="SynVer: проверка и синтез")
    ap.add_argument("command", choices=["check", "verify", "synth", "codegen"])
    ap.add_argument("file")
    ap.add_argument("--fairness", choices=["weak", "none"], default="weak")
    ap.add_argument("--max-states", type=int, default=1_000_000)
    ap.add_argument("--timeout", type=float, default=60)
    ap.add_argument("--all", action="store_true", help="synth: искать все решения")
    ap.add_argument("--lang", choices=["python", "go", "promela"], default="python")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    with open(a.file, encoding="utf-8") as f:
        src = f.read()
    params = {"fairness": a.fairness, "max_states": a.max_states, "timeout_s": a.timeout,
              "find_all": a.all, "lang": a.lang}
    kind = {"check": "validate", "verify": "verify", "synth": "synthesize", "codegen": "codegen"}[a.command]
    res = run_job({"kind": kind, "source": src, "params": params})
    if a.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    return _print(a.command, res)


# Текстовый вывод результатов для командной строки; код возврата 1 при нарушении.
def _print(cmd, res):
    if res.get("status") == "error":
        for e in res["errors"]:
            print(f"Ошибка: строка {e['line']}, столбец {e['col']}: {e['message']}")
        return 2
    if cmd == "codegen":
        print(res["code"])
        return 0
    if cmd == "check":
        print("Модель корректна:", json.dumps(res["model"], ensure_ascii=False))
        return 0
    if cmd == "verify":
        st = res["stats"]
        print(f"Состояний: {st.get('states')}, переходов: {st.get('transitions')}, время: {st['time_ms']} мс")
        bad = 0
        for r in res["results"]:
            mark = {"holds": "выполняется", "violated": "НАРУШАЕТСЯ", "unknown": "не определено"}[r["verdict"]]
            print(f"  {r['spec']}: {mark}" + (f" ({r['reason']})" if r.get("reason") else ""))
            ce = r.get("counterexample")
            if ce:
                bad += 1
                for s in ce["prefix"]:
                    print(f"    {s['step']:>3} {s['proc'] or '-':<5} {s['action'] or '':<34} {s['vars']} {s['pc']}")
                if ce["loop"]:
                    print("    --- цикл ---")
                    for s in ce["loop"]:
                        print(f"    {s['step']:>3} {s['proc'] or '-':<5} {s['action'] or '':<34} {s['vars']} {s['pc']}")
        return 1 if bad else 0
    rep = res["report"]
    print(f"Статус: {res['status']}; кандидатов: {rep['candidates_total']}, проверено: {rep['checked']}, "
          f"отброшено воспроизведением: {rep['pruned_by_replay']}, время: {rep['time_ms']} мс")
    for i, s in enumerate(res["solutions"], 1):
        print(f"  решение {i} (простота {s['score']}): {s['holes']}")
    return 0 if res["solutions"] else 1


if __name__ == "__main__":
    sys.exit(main())
