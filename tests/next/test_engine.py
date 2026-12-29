"""Spend caps, halts, storage and both wire formats, against a real local HTTP server."""
import contextlib
import datetime as dt
import io
import json
import os
import tempfile
import threading
import time
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from mca.next import engine as engine_module
from mca.next import providers
from mca.next.engine import BREAKER, Budget, Call, Engine, Halt
from mca.next.providers import CallError, Reply

OFF = dt.datetime(2026, 12, 26, 2, tzinfo=dt.timezone.utc)     # a Saturday
USAGE = {"input": 1000, "output": 100, "cached": 0, "thinking": 0}


def ok(text="a note", usage=USAGE, model="served-1", finish="stop"):
    return Reply(text, finish, usage, model)


class Script:
    """A fake sender: yields each item in turn (repeats the last), raising exceptions."""

    def __init__(self, *items):
        self.items, self.n, self.lock = list(items), 0, threading.Lock()

    def __call__(self, m, messages, max_tokens):
        with self.lock:
            item = self.items[min(self.n, len(self.items) - 1)]
            self.n += 1
        if isinstance(item, Exception):
            raise item
        return item


class EngineCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.models = providers.load_models()

    def engine(self, *items, cap=10.0, **kw):
        self.sent = Script(*items)
        self.budget = Budget(self.root / "spend.jsonl", cap, **kw)
        return Engine(self.root, self.budget, self.models, send=self.sent,
                      sleep=lambda s: None, clock=lambda: OFF)

    @staticmethod
    def call(i=0, model="gpt-oss", text="hello", **kw):
        return Call(f"note/s{i}", model, ({"role": "user", "content": text},), 100, **kw)


class RetryAndStorage(EngineCase):
    def test_success_is_stored_priced_and_not_repeated(self):
        e = self.engine(ok())
        row = e.run(self.call())
        self.assertAlmostEqual(row["usd"], (1000 * .33 + 100 * .71) / 1e6)
        self.assertAlmostEqual(self.budget.spent(), row["usd"])
        self.engine(ok("other")).run(self.call())
        self.assertEqual(self.sent.n, 0)                       # resumed from disk

    def test_technical_failures_get_three_tries_then_missing(self):
        for bad in (ok(""), ok(finish="length"), ok(finish="refusal"), CallError("failed", "HTTP 500: x")):
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as d:
                self.root = Path(d)
                e = self.engine(bad)
                self.assertIsNone(e.run(self.call()))
                self.assertEqual(len(e.attempts("note/s0")), 3)
                self.assertIsNone(e.run(self.call()))          # still three after a rerun
                self.assertEqual(self.sent.n, 3)

    def test_content_check_can_reject(self):
        e = self.engine(ok("junk"), ok("{}"))
        row = e.run(self.call(check=lambda t: None if t == "{}" else "bad JSON"))
        self.assertEqual((row["attempt"], row["reply"]["text"]), (2, "{}"))

    def test_changed_request_is_refused(self):
        self.engine(ok()).run(self.call())
        with self.assertRaisesRegex(Halt, "differs"):
            self.engine(ok()).run(self.call(text="another prompt"))

    def test_attempt_files_are_never_overwritten(self):
        e = self.engine(ok())
        e.run(self.call())
        with self.assertRaises(FileExistsError):
            e._save("note/s0", 1, {})
        self.assertEqual([p.suffix for p in (self.root / "calls/note").iterdir()], [".json"])

    def test_throttling_waits_and_costs_no_attempt(self):
        e = self.engine(*[CallError("throttled", "HTTP 429: slow")] * 5, ok())
        self.assertEqual(e.run(self.call())["attempt"], 1)
        self.assertEqual(self.sent.n, 6)

    def test_changed_model_name_halts(self):
        e = self.engine(ok(), ok(model="served-2"))
        e.run(self.call(0))
        with self.assertRaisesRegex(Halt, "served-2"):
            e.run(self.call(1))


class Halts(EngineCase):
    def test_access_error_stops_everything_and_uses_no_attempt(self):
        e = self.engine(CallError("halt", "HTTP 403: VPN"))
        with self.assertRaisesRegex(Halt, "403"):
            e.run_all([self.call(i) for i in range(200)], parallel=8)
        self.assertLessEqual(self.sent.n, 8)
        self.assertFalse((self.root / "calls").exists())
        self.assertEqual(self.budget.spent(), 0)
        self.engine(ok()).run_all([self.call(i) for i in range(200)], parallel=8)
        self.assertEqual(self.sent.n, 200)                     # full recovery

    def test_breaker(self):
        e = self.engine(CallError("failed", "HTTP 500: x"))
        with self.assertRaisesRegex(Halt, "in a row"):
            e.run_all([self.call(i) for i in range(50)], parallel=1)
        self.assertEqual(self.sent.n, BREAKER)

    def test_repeated_outages_lose_no_call(self):
        """Forty calls, three outages of each kind, eight at a time: every call must still be answerable."""
        for down in 3 * [CallError("outage", "URLError: timed out", billed=None), providers.classify(502, "HTTP 502: bad gateway"),
                         providers.classify(503, "HTTP 503: overloaded")]:
            with self.assertRaisesRegex(Halt, "in a row"):
                self.engine(down).run_all([self.call(i, "deepseek") for i in range(40)], parallel=8)
        self.assertFalse((self.root / "calls").exists())       # an outage uses up no attempt
        self.assertGreater(self.budget.spent(), 0)             # but may have been billed, so it is counted
        e = self.engine(ok())
        e.run_all([self.call(i, "deepseek") for i in range(40)], parallel=8)
        self.assertTrue(all(e.result(f"note/s{i}") for i in range(40)))

    def test_one_call_that_never_answers_cannot_block_the_run(self):
        def send(m, messages, max_tokens):
            if messages[0]["content"] == "stuck":
                raise CallError("outage", "timed out", billed=None)
            return ok()
        e = self.engine(ok())
        e.send = send
        stuck, done = self.call(0, text="stuck"), []
        e.sleep = lambda s: done.append(e.run(self.call(1 + len(done), text=f"fine {len(done)}")))   # others succeed meanwhile
        self.assertIsNone(e.run(stuck))
        self.assertEqual(len(e.attempts(stuck.id)), 3)
        self.assertTrue(all(done))

    def test_a_changed_model_never_looks_finished(self):
        calls = [self.call(i) for i in range(40)]
        self.engine(ok()).run_all(calls[:2], parallel=1)
        for _ in range(4):
            e = self.engine(ok(model="another-model"))
            with self.assertRaisesRegex(Halt, "now returns"):
                e.run_all(calls, parallel=8)
            self.assertEqual(sum(e.result(c.id) is not None for c in calls), 2)
            self.assertTrue(all(not e.attempts(c.id) for c in calls[2:]))
        e = self.engine(ok())
        e.run_all(calls)
        self.assertTrue(all(e.result(c.id) for c in calls))

    def test_ctrl_c_starts_nothing_more(self):
        stop, ran = threading.Event(), []

        def job(i):
            ran.append(i)
            time.sleep(.05)
        real = engine_module.wait

        def interrupted(futures):
            time.sleep(.02)
            raise KeyboardInterrupt
        engine_module.wait = interrupted
        self.addCleanup(setattr, engine_module, "wait", real)
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(KeyboardInterrupt):
            engine_module.run_pool([lambda i=i: job(i) for i in range(50)], 4, stop)
        self.assertTrue(stop.is_set())
        self.assertLessEqual(len(ran), 8)

    def test_a_bug_surfaces_as_itself(self):
        e = self.engine(ZeroDivisionError("bug"))
        with self.assertRaises(ZeroDivisionError):
            e.run_all([self.call(i) for i in range(20)], parallel=4)
        self.assertEqual(self.budget.live, set())
        self.assertGreater(self.budget.spent(), 0)             # unknown cost stays counted


class Money(EngineCase):
    def test_cap_is_never_passed_with_many_calls_in_flight(self):
        ceiling = self.models["gpt-oss"].ceiling([{"role": "user", "content": "hello"}], 100)
        cap = ceiling * 2.5
        e = self.engine(ok(usage=None), cap=cap)               # no usage reported -> ceiling charged
        with self.assertRaisesRegex(Halt, "spend cap"):
            e.run_all([self.call(i) for i in range(50)], parallel=16)
        self.assertEqual(self.sent.n, 2)
        self.assertLessEqual(self.budget.spent(), cap)

    def test_waits_for_money_in_flight_instead_of_halting(self):
        ceiling = self.models["gpt-oss"].ceiling([{"role": "user", "content": "hello"}], 100)
        tiny = {**USAGE, "input": 1, "output": 1}
        self.engine(ok(usage=tiny), cap=ceiling * 1.5).run_all([self.call(i) for i in range(20)], parallel=8)
        self.assertEqual(self.sent.n, 20)

    def test_model_and_day_caps_and_crash(self):
        b = Budget(self.root / "s.jsonl", 10, {"haiku": 0.5}, day_cap=2)
        b.reserve("haiku", 0.4)                                # never settled: a crash
        again = Budget(self.root / "s.jsonl", 10, {"haiku": 0.5}, day_cap=2)
        self.assertAlmostEqual(again.spent(), 0.4)
        with self.assertRaisesRegex(Halt, "haiku cap"):
            again.reserve("haiku", 0.2)
        with self.assertRaisesRegex(Halt, "daily cap"):
            again.reserve("qwen", 1.7)

    def test_peak_price_and_ceiling(self):
        d = self.models["deepseek"]
        monday = dt.datetime(2026, 12, 28, 2, tzinfo=dt.timezone.utc)
        self.assertAlmostEqual(d.cost(USAGE, monday), 2 * d.cost(USAGE, OFF))
        self.assertAlmostEqual(d.cost({**USAGE, "cached": 1000}, OFF), (1000 * .003 + 100 * .6) / 1e6)
        digits = "12345 " * 1000                               # up to one token per byte
        self.assertGreaterEqual(d.ceiling([{"role": "user", "content": digits}], 100),
                                d.cost({**USAGE, "input": len(digits)}, monday))


class Handler(BaseHTTPRequestHandler):
    seen, status, message = [], 200, ""

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Handler.seen.append((self.path, dict(self.headers), body))
        if Handler.status != 200:
            out, kind = json.dumps({"error": {"message": Handler.message}}).encode(), "application/json"
        elif self.path == "/v1/messages":
            out, kind = json.dumps({"id": "m1", "model": "claude-haiku-5-5", "stop_reason": "end_turn",
                                    "content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "hé"}],
                                    "usage": {"input_tokens": 7, "output_tokens": 5}}).encode(), "application/json"
        else:
            chunks = [{"model": "x-1", "choices": [{"delta": {"reasoning_content": "hm"}}]},
                      {"model": "x-1", "choices": [{"delta": {"content": "নোট"}, "finish_reason": "stop"}]},
                      {"model": "x-1", "choices": [], "usage": {"prompt_tokens": 9, "completion_tokens": 4,
                       "prompt_cache_hit_tokens": 3, "completion_tokens_details": {"reasoning_tokens": 2}}}]
            out = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks).encode() + b"data: [DONE]\n\n"
            kind = "text/event-stream"
        self.send_response(Handler.status)
        self.send_header("content-type", kind)
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


class Wire(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{cls.server.server_port}"
        cls.models = {k: replace(m, base_url=base) for k, m in providers.load_models().items()}
        cls.env = mock.patch.dict(os.environ, {m.api_key_env: "k-test" for m in cls.models.values()})
        cls.env.start()

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        Handler.seen, Handler.status, Handler.message = [], 200, ""

    MSG = [{"role": "system", "content": "S"}, {"role": "user", "content": "U"}]

    def test_chat_format(self):
        r = providers.send(self.models["deepseek"], self.MSG, 50)
        self.assertEqual((r.text, r.finish, r.returned_model), ("নোট", "stop", "x-1"))
        self.assertEqual(r.usage, {"input": 9, "output": 4, "cached": 3, "thinking": 2})
        path, headers, body = Handler.seen[0]
        self.assertEqual((path, headers["Authorization"]), ("/chat/completions", "Bearer k-test"))
        self.assertEqual(body, providers.request_body(self.models["deepseek"], self.MSG, 50))
        self.assertNotIn("temperature", body)

    def test_anthropic_format(self):
        r = providers.send(self.models["haiku"], self.MSG, 50)
        self.assertEqual((r.text, r.finish, r.usage["input"]), ("hé", "stop", 7))
        _, headers, body = Handler.seen[0]
        self.assertEqual({k.lower(): v for k, v in headers.items()}["x-api-key"], "k-test")
        self.assertEqual((body["system"], body["messages"], body["output_config"]),
                         ("S", [{"role": "user", "content": "U"}], {"effort": "low"}))

    def test_error_kinds(self):
        cases = [(401, "bad key", "halt"), (402, "Insufficient Balance", "halt"), (403, "no", "halt"),
                 (404, "no such model", "halt"), (400, "Your credit balance is too low", "halt"),
                 (429, "You exceeded your current quota", "halt"),
                 (429, "Rate limit reached. Upgrade at https://console.groq.com/settings/billing", "throttled"),
                 (529, "overloaded", "throttled"), (400, "data_inspection_failed", "failed"),
                 (400, "maximum context length exceeded", "failed"), (500, "oops", "outage")]
        for model in ("gpt-oss", "haiku"):
            for status, message, kind in cases:
                with self.subTest(model=model, status=status, message=message):
                    Handler.status, Handler.message, Handler.seen = status, message, []
                    with self.assertRaises(CallError) as c:
                        providers.send(self.models[model], self.MSG, 50)
                    self.assertEqual((c.exception.kind, c.exception.billed), (kind, False))
                    self.assertEqual(len(Handler.seen), 1)     # exactly one HTTP attempt

    def test_dropped_connection_is_assumed_billed(self):
        for model in ("gpt-oss", "haiku"):
            dead = replace(self.models[model], base_url="http://127.0.0.1:9")
            with self.assertRaises(CallError) as c:
                providers.send(dead, self.MSG, 50)
            self.assertEqual((c.exception.kind, c.exception.billed), ("outage", None))

    def test_missing_key_halts_before_any_request(self):
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": ""}), self.assertRaises(CallError) as c:
            providers.send(self.models["gpt-oss"], self.MSG, 50)
        self.assertEqual((c.exception.kind, Handler.seen), ("halt", []))


if __name__ == "__main__":
    unittest.main()
