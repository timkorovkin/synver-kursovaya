"""Модульные и интеграционные тесты вычислительного ядра (unittest/pytest)."""
import os
import random
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from engine.codegen import generate
from engine.errors import ModelError
from engine.examples import list_examples
from engine.ltl.formula import AtomTable, nnf
from engine.ltl.buchi import build_buchi
from engine.mc.explorer import Explorer
from engine.mc.liveness import fair_scc_search, nested_dfs
from engine.mc.product import Product
from engine.mc.system import build_system
from engine.limits import Limits
from engine.runner import run_job
from engine.sandbox import IsolatedJob
from engine.synth.cegis import synthesize
from engine.synth.template import Template
from engine.verify import Verifier, check_lasso_counterexample, verify_source

EX = {e["id"]: e["source"] for e in list_examples()}
PETERSON = EX["peterson"]


def verdicts(res):
    return {r["spec"]: r["verdict"] for r in res["results"]}


BIG = ("shared int[0..300] a = 0; shared int[0..300] b = 0;"
       "process A { loop { if (a < 300) { a = a + 1; } else { a = 0; } } }"
       "process B { loop { if (b < 300) { b = b + 1; } else { b = 0; } } }"
       "spec s: G (a <= 300);")


class ParserTests(unittest.TestCase):
    def err(self, src):
        with self.assertRaises(ModelError) as c:
            build_system(src)
        return c.exception

    def test_missing_semicolon_has_position(self):
        e = self.err("shared bool a = false;\nprocess P { a = true }\n")
        self.assertEqual(e.line, 2)

    def test_undeclared_variable(self):
        self.assertIn("не объявлена", self.err("process P { x = 1; }").message)

    def test_range_violation_constant(self):
        e = self.err("shared int[0..1] t = 0; process P { t = 2; }")
        self.assertIn("вне диапазона", e.message)

    def test_type_mismatch(self):
        self.assertIn("ожидался тип", self.err("shared bool b = false; process P { b = 3; }").message)

    def test_duplicate_label(self):
        self.err("shared bool b = false; process P { a: skip; a: skip; }")

    def test_unknown_label_in_spec(self):
        self.err("process P { a: skip; } spec s: G !P@zzz;")

    def test_replication_creates_processes(self):
        sy = build_system("shared bool b = false; process P[3] { x: b = true; }")
        self.assertEqual(sy.proc_names, ["P0", "P1", "P2"])

    def test_all_examples_parse(self):
        for e in list_examples():
            src = e["source"]
            if e["kind"] == "verify":
                build_system(src)
            else:
                Template(src)


class SystemTests(unittest.TestCase):
    def test_independent_processes_state_count(self):
        k = 4
        body = " ".join(["skip;"] * k)
        src = f"process A {{ {body} }} process B {{ {body} }} spec s: G true;"
        ex = Explorer(build_system(src), Limits()).run()
        self.assertEqual(len(ex.parent), (k + 1) ** 2)

    def test_atomic_await_body(self):
        src = "shared int[0..3] c = 0; process A { await (c == 0) { c = c + 1; c = c + 1; } } spec s: G (c <= 2);"
        ex = Explorer(build_system(src), Limits()).run()
        self.assertEqual(len(ex.parent), 2)   # промежуточное c = 1 не наблюдается

    def test_runtime_range_error_reported_as_unknown(self):
        src = "shared int[0..1] c = 0; process A { loop { c = c + 1; } } spec s: G (c <= 1);"
        r = verify_source(src)
        self.assertEqual(verdicts(r)["s"], "unknown")


class VerificationTests(unittest.TestCase):
    def test_peterson_weak_fairness(self):
        r = verify_source(PETERSON, {"fairness": "weak"})
        self.assertEqual(verdicts(r), {"mutex": "holds", "live0": "holds", "nodead": "holds"})
        self.assertEqual(r["stats"]["states"], 42)

    def test_peterson_without_fairness_has_valid_lasso(self):
        v = Verifier(PETERSON, fairness="none")
        res = {r.spec: r for r in v.run()}
        self.assertEqual(res["live0"].verdict, "violated")
        spec = next(s for s in v.system.model.specs if s.name == "live0")
        self.assertTrue(check_lasso_counterexample(v.system, spec, res["live0"].trace))
        # в цикле выполняется только процесс P1
        self.assertEqual({p for p, _ in res["live0"].trace.loop}, {1})

    def test_naive_protocol_shortest_trace(self):
        r = verify_source(EX["naive_mutex"])
        x = r["results"][0]
        self.assertEqual(x["verdict"], "violated")
        self.assertEqual(len(x["counterexample"]["prefix"]), 7)   # 6 шагов
        self.assertEqual(x["counterexample"]["kind"], "trace")

    def test_philosophers_deadlock_and_fix(self):
        r = verify_source(EX["philosophers_deadlock"])
        self.assertEqual(verdicts(r)["nodead"], "violated")
        self.assertEqual(verdicts(r)["neighbours"], "holds")
        r2 = verify_source(EX["philosophers_ordered"])
        self.assertEqual(verdicts(r2), {"nodead": "holds", "neighbours": "holds"})

    def test_limits_give_unknown(self):
        r = verify_source(PETERSON, {"max_states": 5})
        self.assertEqual(verdicts(r)["mutex"], "unknown")

    def test_timeout_gives_unknown(self):
        r = verify_source(BIG, {"timeout_s": 0.05, "max_states": 10 ** 9})
        self.assertEqual(verdicts(r)["s"], "unknown")
        self.assertEqual(r["results"][0]["reason"], "timeout")

    def test_ltl_operators(self):
        base = "shared bool p = false; shared bool q = false; process A { loop { a: p = true; b: p = false; } } "
        cases = [
            ("G F p", "holds"), ("F G p", "violated"), ("G (p -> F !p)", "holds"), ("G (!p -> X p)", "holds"), ("G (p -> X p)", "violated"),
            ("G (p -> X !p)", "holds"), ("!p U p", "holds"), ("G !q", "holds"),
            ("F q", "violated"), ("X p", "holds"), ("G (A@a -> X A@b)", "holds"),
        ]
        for f, want in cases:
            r = verify_source(base + f"spec s: {f};", {"fairness": "none"})
            self.assertEqual(verdicts(r)["s"], want, f)

    def test_stutter_on_deadlock_for_liveness(self):
        src = "shared bool g = false; process A { w: await (g); } spec s: F A@w;"
        # в тупике процесс остаётся в w навсегда: F A@w выполняется, G !A@w нарушается
        self.assertEqual(verdicts(verify_source(src))["s"], "holds")


def random_model(rng):
    stmts = []
    for i in range(rng.randint(2, 4)):
        kind = rng.choice(["set", "set", "await", "skip"])
        v = rng.choice(["a", "b"])
        if kind == "set":
            stmts.append(f"l{i}: {v} = {rng.choice(['true', 'false', '!a', '!b'])};")
        elif kind == "await":
            stmts.append(f"l{i}: await ({rng.choice(['a', 'b', '!a', '!b'])});")
        else:
            stmts.append(f"l{i}: skip;")
    return stmts


class RandomCrossCheck(unittest.TestCase):
    """Сравнение вложенного DFS и SCC-поиска (без справедливости) и проверка
    того, что каждый контрпример действительно нарушает формулу."""

    FORMULAS = ["G F a", "F G a", "G (a -> F b)", "a U b", "G (b -> X a)", "F (a && b)",
                "G F (a && !b)", "!a U (b && X a)", "G (a -> X b)", "F G (a || b)"]

    def test_agreement_and_soundness(self):
        rng = random.Random(7)
        for _ in range(200):
            procs = " ".join(f"process {n} {{ loop {{ {' '.join(random_model(rng))} }} }}" for n in "PQ")
            f = rng.choice(self.FORMULAS)
            src = f"shared bool a = false; shared bool b = false; {procs} spec s: {f};"
            try:
                sy = build_system(src)
            except ModelError:
                continue
            spec = sy.model.specs[0]
            atoms = AtomTable()
            buchi = build_buchi(nnf(spec.formula, atoms, neg=True))
            fns = atoms.compile(sy)
            lim = Limits()
            r1 = nested_dfs(Product(sy, buchi, fns), lim)
            r2 = fair_scc_search(Product(sy, buchi, fns), Limits(), fair=False)
            self.assertEqual(r1[0] is None, r2[0] is None, (src, f))
            for pre, loop, _ in (r1, r2):
                if pre is not None:
                    from engine.verify import Trace
                    tr = Trace([(p, n[0]) for p, n in pre], [(p, n[0]) for p, n in loop])
                    self.assertTrue(check_lasso_counterexample(sy, spec, tr), (src, f))


class SynthesisTests(unittest.TestCase):
    def test_peterson_found_among_solutions(self):
        r = synthesize(EX["peterson_template"], {"find_all": True})
        self.assertEqual(r["status"], "found")
        guards = {s["holes"]["guard"] for s in r["solutions"]}
        self.assertIn("!flag$j || turn == $i", guards)
        self.assertGreater(r["report"]["pruned_by_replay"], 0)
        self.assertEqual(r["report"]["candidates_total"], 32)
        for s in r["solutions"]:
            res = verify_source(s["source"])
            self.assertTrue(all(x["verdict"] == "holds" for x in res["results"]))

    def test_no_solution_in_poor_space(self):
        src = EX["peterson_template"].replace(
            'hole guard in {', 'hole guard in { "true", "turn == $i" }; hole unused in {').replace(
            '"true", "!flag$j", "turn == $i", "turn == $j",', '"x"').split("hole unused")[0] + \
            EX["peterson_template"].split("};", 3)[3]
        src = src.replace("??guard", "??guard")
        r = synthesize(src.replace('"turn == $i" };', '"true" };'))
        self.assertIn(r["status"], ("none", "error"))

    def test_template_errors(self):
        r = synthesize("process P { skip; }")
        self.assertEqual(r["status"], "error")


class CodegenTests(unittest.TestCase):
    def solution(self):
        t = Template(EX["peterson_template"])
        return t.instantiate((0, 1, 4))   # flag; turn=$j; guard !flag$j || turn==$i

    def test_python_program_keeps_mutual_exclusion(self):
        code = generate(self.solution(), "python").replace("ITERATIONS = 1000", "ITERATIONS = 300")
        ns = {}
        exec(compile(code, "generated", "exec"), ns)
        inside, bad, lock = [0], [], threading.Lock()

        def hook(proc, label):
            with lock:
                if label == "critical":
                    inside[0] += 1
                    if inside[0] > 1:
                        bad.append(proc)
                elif label == "exit":
                    inside[0] -= 1

        ns["hook"] = hook
        ns["run"]()
        self.assertEqual(bad, [])

    def test_promela_and_go_contents(self):
        p = generate(self.solution(), "promela")
        self.assertIn("active proctype P0", p)
        self.assertIn("ltl mutex { [] !", p)
        g = generate(self.solution(), "go")
        self.assertIn("package main", g)
        self.assertIn("func P1(wg *sync.WaitGroup)", g)

    def test_unknown_language(self):
        with self.assertRaises(ValueError):
            generate(PETERSON, "cobol")


class RunnerTests(unittest.TestCase):
    def test_validate_reports_error_position(self):
        r = run_job({"kind": "validate", "source": "process P { x = 1; }"})
        self.assertEqual(r["status"], "error")
        self.assertEqual(r["errors"][0]["line"], 1)

    def test_validate_ok(self):
        r = run_job({"kind": "validate", "source": PETERSON})
        self.assertTrue(r["ok"])
        self.assertEqual(len(r["model"]["specs"]), 3)

    def test_validate_template(self):
        r = run_job({"kind": "validate", "source": EX["peterson_template"], "params": {"template": True}})
        self.assertEqual(r["template"]["candidates"], 32)
        bad = run_job({"kind": "validate", "source": "process P { skip; }", "params": {"template": True}})
        self.assertEqual(bad["status"], "error")

    def test_isolated_job(self):
        r = IsolatedJob({"kind": "verify", "source": PETERSON}, timeout_s=10).run()
        self.assertEqual(verdicts(r)["mutex"], "holds")

    def test_isolated_cancel(self):
        job = IsolatedJob({"kind": "verify", "source": BIG,
                           "params": {"timeout_s": 60, "max_states": 10 ** 9}}, timeout_s=60)
        out = []
        t = threading.Thread(target=lambda: out.append(job.run()))
        t.start()
        time.sleep(0.3)
        job.cancel()
        t.join(10)
        self.assertEqual(out[0]["status"], "cancelled")


if __name__ == "__main__":
    unittest.main(verbosity=2)
