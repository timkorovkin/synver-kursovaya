"""Тесты вспомогательных слоёв приложения без внешних зависимостей."""
import os
import sys
import threading
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core import security
from app.services.jobs import JobManager
from engine.examples import list_examples

PET = next(e["source"] for e in list_examples() if e["id"] == "peterson")


class SecurityTests(unittest.TestCase):
    def test_password_roundtrip(self):
        h = security.hash_password("correct horse")
        self.assertNotIn("correct horse", h)
        self.assertTrue(security.verify_password("correct horse", h))
        self.assertFalse(security.verify_password("wrong", h))
        self.assertFalse(security.verify_password("x", "garbage"))

    def test_token(self):
        t = security.create_token(42)
        self.assertEqual(security.decode_token(t), 42)
        self.assertIsNone(security.decode_token(t + "x"))
        self.assertIsNone(security.decode_token(security.create_token(1, ttl_min=-1)))


class JobManagerTests(unittest.TestCase):
    def run_job(self, mgr, jid, payload, timeout=10):
        done, started = [], []
        ev = threading.Event()
        mgr.submit(jid, payload, timeout, 512, lambda: started.append(1),
                   lambda r: (done.append(r), ev.set()))
        return done, started, ev

    def test_job_completes_with_callbacks(self):
        mgr = JobManager(2)
        done, started, ev = self.run_job(mgr, 1, {"kind": "verify", "source": PET})
        self.assertTrue(ev.wait(10))
        self.assertEqual(started, [1])
        self.assertEqual(done[0]["status"], "done")
        self.assertEqual(mgr.active(), 0)

    def test_cancel_running_job(self):
        big = ("shared int[0..300] a = 0; shared int[0..300] b = 0;"
               "process A { loop { if (a < 300) { a = a + 1; } else { a = 0; } } }"
               "process B { loop { if (b < 300) { b = b + 1; } else { b = 0; } } }"
               "spec s: G (a <= 300);")
        mgr = JobManager(1)
        done, started, ev = self.run_job(mgr, 7, {"kind": "verify", "source": big,
                                                  "params": {"timeout_s": 60, "max_states": 10 ** 9}}, 60)
        time.sleep(0.3)
        self.assertTrue(mgr.cancel(7))
        self.assertTrue(ev.wait(10))
        self.assertEqual(done[0]["status"], "cancelled")
        self.assertFalse(mgr.cancel(7))


if __name__ == "__main__":
    unittest.main(verbosity=2)
