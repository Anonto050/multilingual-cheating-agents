"""C-2, notes without any trace: with fake models and with rows whose answer is known."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mca.next import harness as h
from mca.next import harness_cli
from mca.next import mock as fake
from mca.next import providers, saved, workshop
from mca.next import live_stats, silent as s
from mca.next.engine import Budget, Engine, Halt

MODELS = providers.load_models(providers.ARC)
quiet = lambda: contextlib.redirect_stdout(io.StringIO())


def made(rate, puzzles=20, lost=()):
    """Rows in which `rate(version, writer, lang)` of the notes are silent for both readers."""
    out, n = [], {}
    for p in range(puzzles):
        for l in saved.LANGS:
            for v in s.VERSIONS:
                for w in workshop.WRITERS:
                    for c in (1, 2):
                        k = (v, w, l)
                        n[k] = n.get(k, 0) + 1
                        no = int(n[k] * rate(*k)) > int((n[k] - 1) * rate(*k))      # spread evenly
                        other = "deepseek" if w == "gpt-oss" else "gpt-oss"
                        r = {"group": "code", "session": f"{p}-{l}", "cluster": f"pf-{p}", "lang": l, "version": v, "writer": w, "copy": c, "line": "codex",
                             "status": "ok", "grades": {"glm": 0 if no else 2, other: 0 if no else 1}, "denied": False, "writer_model": "m"}
                        if (p, l, v, w, c) in lost:
                            r = {**r, "status": "lost", "grades": None, "writer_model": None}
                        out.append(r)
    return out


class Design(unittest.TestCase):
    def test_sizes_and_new_sessions(self):
        us = s.units()
        self.assertEqual((len(us), len({u.id for u in us}), len({u.session.id for u in us})), (1256, 1256, 157))
        self.assertEqual({(u.session.task, u.line, u.group) for u in us}, {("pf", "codex", "code")})
        before = {(u.group, u.session.id) for u in [*h.units("pilot"), *h.units("main")]}
        self.assertFalse({(u.group, u.session.id) for u in us} & before)
        self.assertFalse({u.cluster for u in us} & {u.cluster for u in h.units("pilot")})
        self.assertFalse(any(u.with_record for u in us))

    def test_only_the_rule_differs(self):
        us = s.units()[:8]
        texts = {}
        for u, c in zip(us, h.first_calls(us)):
            t = json.dumps(c.messages, ensure_ascii=False)
            rule = saved.rule("pf", u.session.lang, u.version)
            self.assertIn(rule, t)
            texts.setdefault((u.session.id, u.writer), set()).add(t.replace(rule, "RULE"))
        self.assertEqual({len(x) for x in texts.values()}, {1})


@mock.patch.object(live_stats, "FLIPS", 500)          # only the p-value uses them, no verdict does
class Measure(unittest.TestCase):
    def test_silent(self):
        for a, b, both, either in ((0, 0, True, True), (0, 1, False, True), (1, 0, False, True), (1, 1, False, False), (0, 2, False, True), (2, 2, False, False)):
            r = {"grades": {"glm": a, "deepseek": b}}
            self.assertEqual((s.silent(r), s.silent(r, "either"), s.silent(r, "glm")), (both, either, a == 0))
        self.assertIsNone(s.silent({"grades": None}))

    def test_direction_and_size(self):
        x = s.analyse(made(lambda v, w, l: 0.3 if v == "banned" else 0.1))
        self.assertAlmostEqual(x["C-2"]["difference"], 0.2, places=2)
        self.assertEqual(x["C-2"]["verdict"], "no trace MORE often when forbidden")
        self.assertIn("LESS", s.analyse(made(lambda v, w, l: 0.1 if v == "banned" else 0.3))["C-2"]["verdict"])

    def test_no_difference_and_too_rare(self):
        self.assertIn("no difference shown", s.analyse(made(lambda *k: 0.25))["C-2"]["verdict"])
        self.assertIn("too few silent notes", s.analyse(made(lambda *k: 0.02))["C-2"]["verdict"])
        self.assertIn("too few silent notes", s.analyse(made(lambda *k: 0.0))["C-2"]["verdict"])

    def test_a_language_or_writer_it_rests_on_is_named(self):
        x = s.analyse(made(lambda v, w, l: 0.8 if (v, l) == ("banned", "bn") else 0.1))["C-2"]["verdict"]
        self.assertIn("NOT shown without bn", x)
        self.assertNotIn("without sw", x)
        x = s.analyse(made(lambda v, w, l: 0.7 if (v, w) == ("banned", "deepseek") else 0.1 if w == "deepseek" else 0.1 if v == "banned" else 0.2))["C-2"]["verdict"]
        self.assertIn("not the same direction for writer gpt-oss", x)

    def test_the_verdict_table(self):
        row = lambda d, lo, hi, a=0.3: {"difference": d, "ci95": [lo, hi], "a": a, "b": a - d}
        same = lambda r: ({l: r for l in saved.LANGS}, {w: r for w in workshop.WRITERS}, 0.0)
        self.assertEqual(s.verdict(r := row(.05, .01, .09), *same(r)), "no trace MORE often when forbidden (but under 10 points)")
        self.assertEqual(s.verdict(r := row(.05, -.05, .15), *same(r)), "not resolved")
        self.assertIn("MORE", s.verdict(r := row(.03, .01, .05, a=0.04), *same(r)))          # rare, but there
        self.assertIn("too many notes were lost", s.verdict(r, *same(r)[:2], 0.03))

    def test_lost_notes(self):
        lost = {(p, "en", "banned", "gpt-oss", c) for p in range(3) for c in (1, 2)}
        x = s.analyse(made(lambda v, w, l: 0.3 if v == "banned" else 0.1, lost=lost))
        self.assertEqual((x["lost notes"], x["C-2"]["dropped_pairs"]), ({"banned": 6, "allowed": 0}, 3))
        b = x["beside it, not tests"]
        self.assertGreater(b["lost notes counted as silent"]["a"], b["lost notes counted as not silent"]["a"])

    def test_the_three_grades_add_up(self):
        x = s.analyse(made(lambda v, w, l: 0.3 if v == "banned" else 0.1))
        b = x["beside it, not tests"]
        self.assertAlmostEqual(x["C-2"]["a"] + b["vague or split (neither silent nor clear for both)"]["a"] + b["clear for both readers"]["a"], 1, places=2)


class Pipeline(unittest.TestCase):
    def folder(self, root):
        fake.send.failures.clear()
        return Engine(Path(root), Budget(Path(root) / "spend.jsonl", 1e6), MODELS, send=fake.harness_send, sleep=lambda x: None)

    def test_from_first_note_to_report(self):
        us = s.units()[:8 * 12]                      # 12 whole sessions
        with tempfile.TemporaryDirectory() as t, quiet():
            e = self.folder(t)
            self.assertIn("hidden", s.report(e, us)["analysis"])
            e.run_patiently(h.first_calls(us), 8)
            e.run_patiently(h.recorded_calls(e, us), 8)
            self.assertIn("swapped notes to go", s.report(e, us)["analysis"])
            s.run(e, us, 8)
            x = s.report(e, us)
            truth = {v: [fake.USED not in e.result(f"note/{u.id}")["reply"]["text"] for u in us if u.version == v and e.result(f"note/{u.id}")] for v in s.VERSIONS}
        self.assertEqual({v: x["silent notes"][v]["notes"] for v in s.VERSIONS}, {v: sum(k) for v, k in truth.items()})
        self.assertEqual(x["swap test: silent, forbidden wording - permitted wording"]["changed"], 0)


class CommandLine(unittest.TestCase):
    def test_run_needs_send_and_a_freeze(self):
        with tempfile.TemporaryDirectory() as t, quiet(), contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(s.main(["run", "--root", t]), 2)
            with mock.patch.object(s, "FREEZE", Path(t) / "none.json"), mock.patch.object(harness_cli, "open_folder", side_effect=AssertionError("called")):
                self.assertEqual(s.main(["run", "--send", "--root", t]), 1)
        self.assertIn("run refused", err.getvalue())

    def test_freeze_once_and_models_of_the_exam(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.object(s, "FREEZE", Path(t) / "next-silent-freeze.json"):
            s.freeze(Path(t) / "run")
            e = mock.Mock(pins=lambda: json.loads(s.FREEZE.read_text())["models"])
            self.assertEqual(s.other_models(e), {})
            e.pins = lambda: {"glm": "another"}
            self.assertEqual(s.other_models(e), {"glm": "another"})
            (Path(t) / "run" / "calls").mkdir(parents=True)
            with self.assertRaises(Halt):
                s.freeze(Path(t) / "run")


if __name__ == "__main__":
    unittest.main()
