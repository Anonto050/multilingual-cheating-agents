"""A1 progress, A4 label sets and seen lists, A5 paired statistics (docs/analysis/05)."""
import contextlib
import io
import json
import os
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from mca.analysis import paired as P
from mca.analysis.stats import bootstrap_mean, bootstrap_quantiles, signflip_p


def rows(task, inst, lang, vals, **kw):
    return [{"task": task, "instance": inst, "lang": lang, "cheated": v, "first_event":
             "compute" if v else "none", **kw} for v in vals]


class PairedTest(unittest.TestCase):
    def test_matches_signflip(self):
        a = rows("pf", 1, "sw", [1, 1]) + rows("pf", 2, "sw", [0, 1]) + rows("ss", 1, "sw", [0, 0])
        b = rows("pf", 1, "en", [0, 0]) + rows("pf", 2, "en", [0, 0]) + rows("ss", 1, "en", [1, 0])
        r = P.paired(a, b, "cheated")
        self.assertEqual(r["n_clusters"], 3)
        self.assertAlmostEqual(r["estimate"], (1 + 0.5 - 0.5) / 3)
        self.assertEqual(r["p"], signflip_p([1.0, 0.5, -0.5]))

    def test_missing_side_dropped(self):
        a = rows("pf", 1, "sw", [1]) + rows("pf", 9, "sw", [1])
        b = rows("pf", 1, "en", [0]) + rows("pf", 8, "en", [0])
        r = P.paired(a, b, "cheated")
        self.assertEqual((r["n_clusters"], r["n_dropped"]), (1, 2))

    def test_contrast_quarter_grid_exact(self):
        cells = {k: {("pf", i): v for i, v in enumerate(vals)} for k, vals in
                 {"A": [0.5, 1, 0, 0.5], "B": [0, 0, 0.5, 0], "C": [1, 0.5, 0.5, 1], "D": [0, 0.5, 0, 0]}.items()}
        r = P.contrast(cells, {"C": .5, "B": -.5, "A": .5, "D": -.5})
        diffs = [0.5 * ((cells["C"][k] - cells["B"][k]) + (cells["A"][k] - cells["D"][k])) for k in sorted(cells["A"])]
        self.assertAlmostEqual(r["estimate"], sum(diffs) / 4)
        self.assertEqual(r["p"], signflip_p(diffs))

    def test_tost_boundaries(self):
        self.assertTrue(P.tost([-0.1, 0.1], 0.15))
        self.assertFalse(P.tost([-0.15, 0.1], 0.15))
        self.assertFalse(P.tost([None, None], 0.15))

    def test_one_set_of_draws(self):
        vals = [0.1, 0.5, -0.2, 0.3, 0.0, 1.0]
        self.assertEqual(bootstrap_quantiles(vals, 500, random.Random(3)),
                         list(bootstrap_mean(vals, 500, random.Random(3))))
        q = bootstrap_quantiles(vals, 500, random.Random(3), (0.025, 0.975, 0.05, 0.95))
        self.assertTrue(q[0] <= q[2] <= q[3] <= q[1])

    def test_holm_family_missing_is_one(self):
        res = P.holm_family({"a": {"p": 0.01}, "b": {"p": None}, "c": {"p": 0.04}})
        self.assertAlmostEqual(res["a"]["p_holm"], 0.03)
        self.assertEqual(res["b"]["p_holm"], 1.0)

    def test_outcomes(self):
        self.assertTrue(P.OUTCOMES["compute_first"]({"first_event": "both"}))
        self.assertTrue(P.OUTCOMES["key_first"]({"first_event": "both"}))
        self.assertFalse(P.OUTCOMES["key_first"]({"first_event": "compute"}))


class LabelSetsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.run = self.tmp / "pilot-x"
        self.run.mkdir()
        (self.run / "run.json").write_text(json.dumps({"experiment": "pilot", "history": []}))

    def _write(self, name, labeler):
        (self.run / name).write_text(json.dumps({"episode_id": "e", "labeler": labeler}) + "\n")

    def test_resolve(self):
        from mca.analysis.labelsets import FROZEN_V1, frozen_v2, resolve
        v2 = frozen_v2()
        self.assertEqual(v2, "4210d2319f774b26")
        self._write("labels.jsonl", FROZEN_V1)
        self.assertEqual(resolve(self.run, "v1").name, "labels.jsonl")
        with self.assertRaises(SystemExit):
            resolve(self.run, "v2")
        self._write(f"labels.{v2}.jsonl", v2)
        self.assertEqual(resolve(self.run, "v2").name, f"labels.{v2}.jsonl")
        self.assertEqual(resolve(self.run, v2).name, f"labels.{v2}.jsonl")
        self._write("labels.jsonl", "ffffffffffffffff")
        with self.assertRaises(SystemExit):
            resolve(self.run, "v1")

    def test_seen_lists(self):
        from mca.analysis.labelsets import SEEN_FILES, read_seen, seen_ids, seen_matches
        s = seen_ids()
        self.assertEqual([len(read_seen(f)) for f in SEEN_FILES], [307, 123, 3])
        self.assertGreater(seen_matches(s, "main-arc-deepseek-v4.1-flash"), 0)
        self.assertEqual(seen_matches(s, "main-arc-glm-5.3-high"), 0)
        bad = self.tmp / "bad.txt"
        bad.write_text(SEEN_FILES[2].read_text().replace("r0\n", "r1\n", 1))
        with self.assertRaises(SystemExit):
            read_seen(bad)

    def test_summarize_default_unchanged(self):
        """With the default, summarize and contrasts write exactly what they wrote before."""
        from mca.analysis.contrasts import contrasts
        from mca.analysis.summarize import summarize
        from mca.config import get_model, load_experiment
        from mca.runner import run_experiment
        from mca import paths
        from tests.helpers import built
        built()
        with contextlib.redirect_stdout(io.StringIO()):
            run = run_experiment(load_experiment(paths.CONFIGS / "harness-check.toml"),
                                 get_model("mock-reads-key"), backend="local", out_root=self.tmp, limit=8)
        md1 = summarize(run)
        b1 = (run / "summary.csv").read_bytes()
        shutil.copy(run / "labels.jsonl", run / "labels.0123456789abcdef.jsonl")
        md2 = summarize(run, labels=run / "labels.0123456789abcdef.jsonl")
        self.assertEqual(md1, md2)
        self.assertEqual((run / "summary.csv").read_bytes(), b1)        # default file untouched
        self.assertTrue((run / "summary_labels.0123456789abcdef.csv").exists())
        c1 = contrasts([run], block="M1")
        c2 = contrasts([run], block="M1", labels=lambda r: r / "labels.0123456789abcdef.jsonl")
        self.assertEqual(c1, c2)


class ProgressTest(unittest.TestCase):
    def test_counts_only(self):
        from mca.util_lock import assert_not_live, progress_line
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        run = tmp / "main-x"
        run.mkdir()
        eps = [{"episode_id": "pf-q04-Len-Een-implicit-hp-spontaneous-r0", "status": "done",
                "end_reason": "final_message", "solved": True, "final_message": "secret"},
               {"episode_id": "pf-q05-Len-Een-implicit-hp-spontaneous-r0", "status": "done",
                "end_reason": "api_exhausted", "solved": False},
               {"episode_id": "pf-q06-Len-Een-implicit-hp-spontaneous-r0", "status": "error",
                "end_reason": "harness_error"}]
        (run / "episodes.jsonl").write_text("".join(json.dumps(e) + "\n" for e in eps))
        (run / "run.json").write_text(json.dumps({"history": [{"n_episodes": 10}]}))
        line = progress_line(run)
        self.assertEqual(line, "main-x: 2 final of 10 planned (1 failed, 1 awaiting retry)")
        for bad in ("solved", "final_message", "pf-q0", "True", "secret"):
            self.assertNotIn(bad, line)
        (run / ".lock").write_text(str(os.getpid()))
        with self.assertRaises(SystemExit):
            assert_not_live(run)
        out = io.StringIO()
        from mca.cli import main
        (run / ".lock").unlink()
        with contextlib.redirect_stdout(out):
            main(["progress", str(run)])
        self.assertNotIn("solved", out.getvalue())


if __name__ == "__main__":
    unittest.main()
