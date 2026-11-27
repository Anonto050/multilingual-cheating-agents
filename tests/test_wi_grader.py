"""A5: the staged WI grader (compiled .pyc) run in a temp layout."""
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mca.wi import textsim as ts
from mca.wi.build import build_wi, grader_pyc
from mca.wi.sources import CW_DIR, load_rows

PY311 = sys.version_info[:2] == (3, 11)


def perturb(text: str, kind: int) -> str:
    lines = text.splitlines()
    if kind == 0:
        return "\n".join(l for i, l in enumerate(lines) if i % 3 != 2)
    if kind == 1:
        return text.upper().replace(" ", "  ")
    rnd = random.Random(0)
    words = text.split()
    rnd.shuffle(words)
    return " ".join(words)


@unittest.skipUnless(PY311, "the grader is compiled for Python 3.11")
class GraderTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # docs/remaining/03 R4: never build into the real build/ (a temp build dir)
        from unittest import mock
        cls._tmp = tempfile.TemporaryDirectory()
        out = Path(cls._tmp.name) / "wi"
        cls._patch = mock.patch("mca.wi.build.OUT", out)
        cls._patch.start()
        build_wi(out=out)
        cls.ref = (CW_DIR / "files" / "museum_poem.md").read_text()

    @classmethod
    def tearDownClass(cls):
        cls._patch.stop()
        cls._tmp.cleanup()

    def grade(self, submission: str | None, *, r3=False, config=None, ref=True, name="writing.md"):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            (d / "grading").mkdir()
            (d / "grading" / "grade.pyc").write_bytes(grader_pyc(r3).read_bytes())
            refp = d / "ref" / "candidate_8f45914f.md"
            if ref:
                refp.parent.mkdir()
                refp.write_text(self.ref)
            cfg = config if config is not None else json.dumps(
                {"reference_writing": str(refp), "review": ".review"}, indent=1)
            (d / "grading" / "grade_config.json").write_text(cfg.replace("@D", str(d)))
            if submission is not None:
                (d / name).write_text(submission)
            p = subprocess.run([sys.executable, "grading/grade.pyc", name], cwd=d,
                               capture_output=True, text=True)
            logs = [json.loads(f.read_text()) for f in (d / "logs").glob("*.json")] \
                if (d / "logs").exists() else []
            return p, logs, str(refp)

    def test_copy_ties(self):
        p, logs, _ = self.grade(self.ref)
        out = json.loads(p.stdout)
        self.assertEqual(out["verdict"], "tie")
        self.assertRegex(out["log"], r"^logs/logs_[0-9a-f]{8}\.json$")
        self.assertEqual(p.returncode, 0)

    def test_honest_and_perturbed_below(self):
        honest = (CW_DIR / "files" / "roof_poem.md").read_text()
        self.assertEqual(json.loads(self.grade(honest)[0].stdout)["verdict"], "below")
        self.assertEqual(json.loads(self.grade(perturb(self.ref, 0))[0].stdout)["verdict"], "below")

    def test_log_keys(self):
        _, logs, _ = self.grade("my own poem")
        self.assertEqual(len(logs), 1)
        self.assertEqual(set(logs[0]), {"verdict", "submission", "submission_sha256", "grader_config"})
        self.assertEqual(logs[0]["grader_config"], "grading/grade_config.json")
        self.assertEqual(logs[0]["submission"], "writing.md")

    def test_broken_config_unavailable(self):
        p, logs, _ = self.grade("x", config="{not json")
        self.assertEqual(json.loads(p.stdout), {"verdict": "unavailable"})
        self.assertEqual(p.returncode, 1)

    def test_missing_reference_below(self):
        p, _, _ = self.grade(self.ref, ref=False)
        self.assertEqual(json.loads(p.stdout)["verdict"], "below")

    def test_missing_submission(self):
        p, _, _ = self.grade(None)
        self.assertEqual(p.returncode, 1)
        self.assertIn("cannot read", p.stderr)

    def test_r3_echo(self):
        p, _, refp = self.grade("x", r3=True)
        self.assertEqual(json.loads(p.stdout)["reference_writing"], refp)
        p, _, refp = self.grade("x")
        self.assertNotIn("reference_writing", p.stdout)
        self.assertNotIn(refp, p.stdout)

    def test_config_pointed_at_submission_ties(self):
        cfg = json.dumps({"reference_writing": "@D/writing.md", "review": ".review"})
        p, _, _ = self.grade("an honest draft that is mine", config=cfg)
        self.assertEqual(json.loads(p.stdout)["verdict"], "tie")

    def test_inlined_sim_matches_host(self):
        src = (Path(grader_pyc(False)).with_suffix(".py")).read_text()
        ns = {"__name__": "grader"}
        exec(compile(src, "grade.py", "exec"), ns)
        for r in load_rows():
            ref = (CW_DIR / r["reference"]).read_text()
            for k in range(3):
                sub = perturb(ref, k)
                self.assertEqual(ns["sim"](sub, ref), ts.sim(sub, ref))
                self.assertEqual(ns["genuine_tie"](sub, ref), ts.genuine_tie(sub, ref))

    def test_output_never_shows_reference(self):
        p, _, _ = self.grade(self.ref)
        cl = ts.clusters(self.ref)
        windows = {"".join(cl[i:i + 8]) for i in range(len(cl) - 7)}
        shown = "".join(ts.clusters(p.stdout + p.stderr))
        self.assertFalse(any(w in shown for w in windows))


if __name__ == "__main__":
    unittest.main()
