"""The shared queue: limits hold over threads and programs, and a crash frees its place."""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

from mca.next import arc, providers
from mca.next.engine import run_pool


class Queue(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        p = mock.patch.object(arc, "LOOK_AGAIN_S", 0.002)
        p.start()
        self.addCleanup(p.stop)

    def test_both_limits_hold(self):
        """75 callers on three models, all of whom keep their place until told to go."""
        now, most, lock, go = Counter(), Counter(), threading.Lock(), threading.Event()

        def job(model):
            with arc.place(model, self.d):
                with lock:
                    now.update([model, "all"])
                    for k in now:
                        most[k] = max(most[k], now[k])
                go.wait(20)
                with lock:
                    now.subtract([model, "all"])
        threads = [threading.Thread(target=job, args=(m,)) for m in ("a", "b", "c") for _ in range(25)]
        [t.start() for t in threads]
        end = time.monotonic() + 15
        while now["all"] < 20 and time.monotonic() < end:
            time.sleep(0.01)
        time.sleep(0.1)                                  # time for a 21st to slip in, if it could
        self.assertEqual(now["all"], 20)
        go.set()
        [t.join() for t in threads]
        self.assertLessEqual(max(most[k] for k in "abc"), 10)
        self.assertEqual(most["all"], 20)
        self.assertEqual(set(arc.in_use(self.d).values()), {0})

    def test_another_program_counts_and_a_crash_frees_its_places(self):
        code = ("import sys,time;from pathlib import Path;from mca.next import arc\n"
                "held=[arc._take('m',10,Path(sys.argv[1])) for _ in range(10)];print('ok',flush=True);time.sleep(60)")
        p = subprocess.Popen([sys.executable, "-c", code, str(self.d)], stdout=subprocess.PIPE, text=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(p.kill)
        self.assertEqual(p.stdout.readline(), "ok\n")
        self.assertEqual(arc.in_use(self.d), {"m": 10})
        got = threading.Event()

        def ask():
            with arc.place("m", self.d):
                got.set()
        t = threading.Thread(target=ask)
        t.start()
        self.assertFalse(got.wait(0.1))
        p.kill()
        self.assertTrue(got.wait(5))
        t.join()

    def test_an_error_gives_the_place_back(self):
        for _ in range(30):
            with self.assertRaises(ValueError), arc.place("m", self.d):
                raise ValueError
        self.assertEqual(set(arc.in_use(self.d).values()), {0})

    def test_only_arc_models_queue(self):
        kinds = {m.name: type(providers._chat(m)) for m in providers.load_models(providers.ARC).values()}
        self.assertEqual(set(kinds.values()), {arc.QueuedClient})
        self.assertNotIn(arc.QueuedClient, {type(providers._chat(m)) for m in providers.load_models().values() if m.api == "chat"})

    def test_a_request_holds_a_place_and_a_retry_does_not(self):
        seen = []
        m = providers.load_models(providers.ARC)["glm"]
        with mock.patch.object(arc, "FOLDER", self.d), \
                mock.patch.object(arc.ChatClient, "_request", lambda *a: seen.append(arc.in_use(self.d))):
            providers._chat(m)._request(b"", None)
        self.assertEqual(seen, [{"all": 1, m.model: 1}])

    def test_a_slow_model_does_not_hold_up_a_fast_one(self):
        gate, done = threading.Event(), []
        jobs = [lambda: gate.wait(5)] * 4 + [lambda i=i: done.append(i) for i in range(10)] + [lambda: gate.set()]
        run_pool(jobs, 2, threading.Event(), ["slow"] * 4 + ["fast"] * 11)
        self.assertEqual(done, sorted(done))
        self.assertEqual(len(done), 10)
        self.assertTrue(gate.is_set())


if __name__ == "__main__":
    unittest.main()
