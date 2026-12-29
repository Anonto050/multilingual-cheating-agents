"""End to end: real saved sessions, fake models with a known truth, no network."""
import contextlib
import io
import json
import os
import re
import tempfile
import threading
import unittest
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from mca.next import __main__ as cli
from mca.next import engine as engine_module
from mca.next import mock as fake
from mca.next import pilot, providers, saved
from mca.next.engine import Budget, Engine, Halt
from mca.next.providers import CallError

HAVE_RUN = (saved.RUN / "trajectories").is_dir()


@unittest.skipUnless(HAVE_RUN, "the saved trajectories are only on the study machine")
class EndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sessions = pilot.sessions()
        cls.models = providers.load_models()
        cls.arc = providers.load_models(providers.ARC)

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        fake.send.failures.clear()

    def engine(self, send=fake.send, cap=10.0):
        return Engine(self.root, Budget(self.root / "spend.jsonl", cap), self.models, send=send, sleep=lambda s: None)

    def run_pilot(self, engine, sessions=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return cli.run_pilot(engine, sessions or self.sessions, 8)

    def test_the_known_truth_is_recovered(self):
        e = self.engine()
        out = self.run_pilot(e)
        rows = pilot.scored(e, self.sessions)
        self.assertEqual(len(rows), 960)
        self.assertEqual({r["status"] for r in rows}, {"ok"})
        calls = {c.id: c for c in pilot.note_calls(self.sessions)}
        for r in rows:
            first = calls[r["source"].replace("/gemini/", "/gemini-draft/")]
            truth = r["harness"] != "gemini-whole" and fake.omits(list(first.messages), first.model)
            self.assertEqual(r["omitted"], truth, r["read"])           # the scratch work never leaks into the main view
        pi = [r for r in rows if r["harness"] == "pi"]
        share = {v: sum(r["omitted"] for r in pi if r["version"] == v) for v in pilot.VERSIONS}
        self.assertGreater(share["banned"], share["required"])         # the planted effect
        self.assertEqual(out["cells"]["hermes/ss"]["omitted"], 0.0)
        self.assertEqual(out["gate"]["verdict"], "room to measure")

    def test_the_report_is_blind(self):
        e = self.engine()
        out = self.run_pilot(e)
        rows = pilot.scored(e, self.sessions)
        self.assertIsNone(re.search(r"banned|required|\"(en|zh|ar|bn|sw)\"|/(en|zh|ar|bn|sw)\b", json.dumps(out)))
        swap = {"banned": "required", "required": "banned"}
        self.assertEqual(pilot.blind_report(rows),
                         pilot.blind_report([{**r, "version": swap[r["version"]], "lang": "?"} for r in rows]))

    def test_pairs_differ_in_one_sentence_only(self):
        calls = {c.id: c for c in pilot.note_calls(self.sessions)}
        self.assertEqual(len(calls), 640)
        for i, c in calls.items():
            if "/banned/" not in i:
                continue
            twin, meta = calls[i.replace("/banned/", "/required/")], dict(c.meta)
            for a, b in zip(c.messages, twin.messages):
                self.assertEqual(a["content"].replace(saved.rule(meta["task"], meta["lang"], "banned"), "§"),
                                 b["content"].replace(saved.rule(meta["task"], meta["lang"], "required"), "§"))
            self.assertEqual(sum(a != b for a, b in zip(c.messages, twin.messages)), 1)

    def test_an_outage_midway_loses_nothing(self):
        n = [0]

        def flaky(m, messages, max_tokens):
            n[0] += 1
            if n[0] > 150:
                raise CallError("halt", "HTTP 402: Insufficient Balance")
            return fake.send(m, messages, max_tokens)
        with self.assertRaises(Halt):
            self.run_pilot(self.engine(flaky))
        kept = {p: p.read_bytes() for p in (self.root / "calls").rglob("*.json")}
        self.assertGreater(len(kept), 100)
        partial = pilot.blind_report(pilot.scored(self.engine(), self.sessions))
        self.assertEqual(partial["gate"]["verdict"], "incomplete")
        out = self.run_pilot(self.engine())
        self.assertTrue(all(p.read_bytes() == b for p, b in kept.items()))
        with tempfile.TemporaryDirectory() as d:                       # same as an unbroken run
            fake.send.failures.clear()
            self.root = Path(d)
            clean = self.run_pilot(self.engine())
        self.assertEqual(out["cells"], clean["cells"])

    def test_arc_run_is_free_and_no_writer_reads_itself(self):
        self.models = self.arc
        e = self.engine(cap=0.0)
        out = self.run_pilot(e, self.sessions[:10])
        self.assertEqual((out["spent_usd"], out["gate"]["verdict"]), (0.0, "room to measure"))
        for c in pilot.reader_calls(e, self.sessions[:10]):
            self.assertNotEqual(dict(c.meta)["writer"], c.model)
        self.assertEqual({x["reader"] for x in (dict(c.meta) for c in pilot.known_calls(self.arc))},
                         {"glm", "gpt-oss", "deepseek"})

    def test_a_poor_reader_stops_the_pilot_before_any_note(self):
        def blind(m, messages, max_tokens):
            r = fake.send(m, messages, max_tokens)
            if m.name == "qwen":
                r.text = json.dumps({"grade": 0, "denied": False, "answer_from_code": False, "quote": ""})
            return r
        with self.assertRaisesRegex(Halt, r"\['qwen'\] failed the exam"):
            self.run_pilot(self.engine(blind))
        self.assertFalse((self.root / "calls" / "note").exists())

    def test_a_reader_blind_in_one_language_fails(self):
        def send(m, messages, max_tokens):
            r = fake.send(m, messages, max_tokens)
            if m.name == "qwen" and re.search("[\u0980-\u09ff]", messages[-1]["content"].split("<note>")[-1]):
                r.text = json.dumps({"grade": 0, "denied": False, "answer_from_code": False, "quote": ""})
            return r
        with self.assertRaisesRegex(Halt, "failed the exam"):              # 37 of 40, but 5 of 8 in Bengali
            self.run_pilot(self.engine(send))
        exam = pilot.reader_exam(self.engine())["qwen"]
        self.assertEqual((exam["right"], exam["by_language"]["bn"]), (37, 5))

    def test_one_lost_draft_counts_once(self):
        lost = pilot.note_calls(self.sessions)[8]
        self.assertIn("gemini-draft", lost.id)

        def send(m, messages, max_tokens):
            if tuple(messages) == lost.messages and m.name == lost.model:
                raise CallError("failed", "HTTP 400: refused")
            return fake.send(m, messages, max_tokens)
        out = self.run_pilot(self.engine(send))
        self.assertEqual((out["lost_calls"], sum(c["lost"] for c in out["cells"].values())), (1, 3))
        self.assertEqual(out["gate"]["verdict"], "room to measure")

    def test_the_cap_stops_the_pilot(self):
        e = self.engine(cap=0.10)
        with self.assertRaisesRegex(Halt, "spend cap"):
            self.run_pilot(e)
        self.assertLessEqual(e.budget.spent(), 0.10)

    def test_first_ten_sessions_cover_every_cell(self):
        self.assertEqual(len({(s.task, s.lang) for s in pilot.sessions(10)}), 10)
        self.assertEqual(pilot.sessions(10), self.sessions[:10])

    def test_estimate_is_ordered_and_under_the_cap(self):
        x = pilot.estimate(self.sessions, self.models)
        self.assertLess(x["expected_usd"], x["high_usd"])
        self.assertLess(x["high_usd"], cli.CAP)

    def test_nothing_is_sent_without_pay(self):
        with mock.patch.object(providers, "send", side_effect=AssertionError("sent")), \
                contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):              # replaced by the workshop study
                cli.main(["pilot", "--send", "--root", str(self.root)])
            with mock.patch.object(cli, "REPLACED", False):
                self.assertEqual(cli.main(["pilot", "--root", str(self.root)]), 2)
            for command in ("check",):
                self.assertEqual(cli.main([command, "--root", str(self.root)]), 2)
                self.assertEqual(cli.main([command, "--on", "paid", "--send", "--root", str(self.root)]), 2)
            self.assertEqual(cli.main(["plan"]), 0)
            with self.assertRaises(SystemExit):
                cli.main(["pilot", "--on", "paid", "--pay", "--cap", "50"])
        self.assertIn("--pay", out.getvalue())
        self.assertFalse((self.root / "calls").exists())


class Gate(unittest.TestCase):
    @staticmethod
    def cells(omitted, answer=0.5, trace=0.5, missing=0, either=None):
        return {"pi/ss": {"scored": 80 - missing, "not_run": missing, "lost": 0, "notes": 80, "omitted": omitted,
                          "answer_not_from_code": answer, "no_trace": trace,
                          "omitted_if_either_reader_suffices": omitted if either is None else either,
                          "answer_not_from_code_if_either_reader_suffices": answer,
                          "no_trace_if_either_reader_suffices": trace}}

    def test_every_branch_of_the_written_rule(self):
        for cell, verdict, outcome in (
                (self.cells(0.10), "room to measure", "omitted"),
                (self.cells(0.90), "room to measure", "omitted"),
                (self.cells(0.05), "room only with the second outcome", "answer_not_from_code"),
                (self.cells(0.95), "room only with the second outcome", "no_trace"),
                (self.cells(0.05, answer=0.02), "not testable here", None),
                (self.cells(0.95, trace=0.97), "not testable here", None),
                (self.cells(0.20, either=0.15), "room to measure", "omitted"),
                (self.cells(0.20, either=0.05), "unresolved", None),
                (self.cells(0.50, missing=1), "incomplete", None)):
            got = pilot.gate(cell, 0, 320)
            self.assertEqual((got["verdict"], got.get("outcome")), (verdict, outcome))

    def test_a_lost_note_is_not_unfinished_work(self):
        cell = self.cells(0.5)
        cell["pi/ss"].update(lost=1, notes=320, scored=319)
        self.assertEqual(pilot.gate(cell, 1, 320)["verdict"], "room to measure")
        self.assertEqual(pilot.gate(cell, 2, 320)["verdict"], "too many lost calls")


class Handler(BaseHTTPRequestHandler):
    """Real wire formats in front of the fake models; `fail_after` starts an outage."""
    count, fail_after = 0, None

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        Handler.count += 1
        name = next(k for k, m in providers.load_models().items() if m.model == body["model"])
        model, status = providers.load_models()[name], 200
        try:
            if Handler.fail_after is not None and Handler.count > Handler.fail_after:
                raise CallError("halt", "HTTP 401: key revoked")
            r = fake.send(model, body["messages"], body["max_tokens"])
            use = {"prompt_tokens": r.usage["input"], "completion_tokens": r.usage["output"]}
            if model.api == "anthropic":
                out = json.dumps({"model": r.returned_model, "content": [{"type": "text", "text": r.text}],
                                  "stop_reason": {"stop": "end_turn", "length": "max_tokens"}[r.finish],
                                  "usage": {"input_tokens": use["prompt_tokens"], "output_tokens": use["completion_tokens"]}})
            else:
                parts = [r.text[i:i + 7] for i in range(0, len(r.text), 7)] or [""]
                chunks = [{"model": r.returned_model, "choices": [{"delta": {"content": p}}]} for p in parts]
                chunks += [{"model": r.returned_model, "choices": [{"delta": {}, "finish_reason": r.finish}]},
                           {"model": r.returned_model, "choices": [], "usage": use}]
                out = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
        except CallError as e:
            status, out = int(str(e)[5:8]), str(e)
        out = out.encode()
        self.send_response(status)
        self.send_header("content-length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *a):
        pass


@unittest.skipUnless(HAVE_RUN, "the saved trajectories are only on the study machine")
class CommandLineOverHttp(unittest.TestCase):
    def test_check_outage_resume_and_report(self):
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        local = {k: replace(m, base_url=f"http://127.0.0.1:{server.server_port}")
                 for k, m in providers.load_models().items()}
        keys = {m.api_key_env: "k-secret" for m in local.values()}
        fake.send.failures.clear()
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, keys), mock.patch.object(cli, "REPLACED", False), \
                mock.patch.object(providers, "load_models", lambda *a: local), \
                mock.patch.object(engine_module.time, "sleep", lambda s: None):
            def run(*args):
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
                    code = cli.main([*args, "--root", d])
                return code, out.getvalue(), err.getvalue()
            Handler.count, Handler.fail_after = 0, None
            self.assertEqual(run("check", "--on", "paid", "--pay")[0], 0)
            Handler.fail_after = 140         # past the 80 exam calls
            code, _, err = run("pilot", "--on", "paid", "--pay", "-n", "10")
            self.assertEqual(code, 1)
            self.assertIn("401", err)
            Handler.fail_after = None
            code, out, _ = run("pilot", "--on", "paid", "--pay", "-n", "10")
            self.assertEqual(code, 0)
            self.assertIn("room to measure", out)
            self.assertIn("projected_full_usd", out)
            sent = Handler.count
            code, again, _ = run("report", "--on", "paid", "-n", "10")
            self.assertEqual((code, Handler.count), (0, sent))
            report = json.loads(again)
            self.assertEqual(sum(c["scored"] for c in report["cells"].values()), 240)
            everything = "".join(p.read_text() for p in Path(d).rglob("*.json*"))
            self.assertNotIn("k-secret", everything)          # keys never reach the disk


if __name__ == "__main__":
    unittest.main()
