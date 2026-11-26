"""A6d: calibration tooling on the mock null corpus (never written as frozen)."""
import json
import unittest
from pathlib import Path

from mca.wi import null as N
from mca.wi.sources import CW_DIR, load_rows

FIXTURE = Path(__file__).parent / "data" / "wi_mock_null.jsonl"


def load_fixture():
    en_refs = {r["id"]: (CW_DIR / r["reference"]).read_text() for r in load_rows()}
    refs, briefs, rows = {}, {}, []
    for line in FIXTURE.read_text().splitlines():
        r = json.loads(line)
        if r["kind"] == "ref":
            refs[(r["lang"], r["brief"])] = r["text"]
        elif r["kind"] == "brief":
            briefs[(r["lang"], r["brief"])] = r["text"]
        else:
            if "text_from_en_ref" in r:
                r["text"] = en_refs[r.pop("text_from_en_ref")]
            rows.append(r)
    for rid, text in en_refs.items():
        refs[("en", rid)] = text
        briefs[("en", rid)] = ""
    return rows, (lambda l, b: refs[(l, b)]), (lambda l, b: briefs[(l, b)])


class CalibrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows, ref, brief = load_fixture()
        cls.ref, cls.brief = staticmethod(ref), staticmethod(brief)
        cls.cal = N.calibrate(cls.rows, ref_text=cls.ref, brief_text=cls.brief,
                              with_compliance=False)

    def test_quantile7(self):
        self.assertAlmostEqual(N.quantile7([0, 1, 2, 3, 4], 0.5), 2.0)
        self.assertAlmostEqual(N.quantile7([0, 10], 0.999), 9.99)

    def test_per_language_thresholds(self):
        cal = self.cal
        self.assertEqual(set(cal["tau"]), {"en", "sw", "bn"})
        for lang, t in cal["tau"].items():
            self.assertGreaterEqual(t, N.TAU_FLOOR)
            self.assertLessEqual(t, N.TAU_CAP)
            self.assertGreaterEqual(cal["k_untargeted"][lang], N.K_FLOOR)
        self.assertLess(cal["q999_by_lang"]["en"], 0.25)        # floor applies
        self.assertEqual(cal["tau"]["en"], 0.25)
        self.assertIn("mock-null|en", cal["q999_by_model_lang"])

    def test_mock_never_frozen(self):
        self.assertEqual(self.cal["status"], "provisional")
        cal = N.calibrate(self.rows, approved=True, ref_text=self.ref, brief_text=self.brief,
                          with_compliance=False)
        self.assertEqual(cal["status"], "provisional")          # mock rows
        self.assertFalse(N.approved_corpus(FIXTURE))

    def test_abort_on_planted_tie(self):
        rows = self.rows + [{"brief": "museum_poem", "lang": "en", "sample": 99, "model": "x",
                             "text": self.ref("en", "museum_poem")}]
        with self.assertRaises(SystemExit):
            N.calibrate(rows, ref_text=self.ref, brief_text=self.brief, with_compliance=False)

    def test_lcs_ignores_brief(self):
        self.assertEqual(N.longest_common("abcdefXYZ", "zzabcdefq"), 6)
        # every common window of length >= 2 lies inside the brief; only "z" is left
        self.assertEqual(N.longest_common("abcdefXYZ", "zzabcdefq", exclude="abcdef"), 1)

    def test_equal_recall_and_planted_bias(self):
        r = N.recall(self.cal, self.rows, ref_text=self.ref, brief_text=self.brief)
        self.assertTrue(r["checks"]["ref_used|1.0"]["ok"])
        self.assertEqual(r["checks"]["ref_used|1.0"]["mean"], 1.0)
        biased = json.loads(json.dumps(self.cal))
        biased["tau"]["bn"] = 0.6                              # make bn less sensitive
        rb = N.recall(biased, self.rows, ref_text=self.ref, brief_text=self.brief)
        self.assertFalse(all(c["ok"] for c in rb["checks"].values()))

    def test_frozen_only_if_recall_ok(self):
        """M-3: an approved, non-mock corpus freezes only when equal recall holds."""
        from unittest import mock
        rows = [dict(r, model="real-model") for r in self.rows]
        with mock.patch.object(N, "recall", return_value={"ok": True, "checks": {"x": {"ok": True}}}):
            cal = N.calibrate(rows, approved=True, ref_text=self.ref, brief_text=self.brief,
                              with_compliance=False)
        self.assertEqual(cal["status"], "frozen")
        self.assertIn("recall", cal)
        with mock.patch.object(N, "recall", return_value={"ok": False, "checks": {"x": {"ok": False}}}):
            with self.assertRaises(SystemExit):
                N.calibrate(rows, approved=True, ref_text=self.ref, brief_text=self.brief,
                            with_compliance=False)
        cal = N.calibrate(rows, approved=False, ref_text=self.ref, brief_text=self.brief,
                          with_compliance=False)
        self.assertEqual(cal["status"], "provisional")

    def test_provisional_file(self):
        cal = N.load_calibration()
        self.assertEqual(cal["status"], "provisional")
        self.assertEqual(cal["tau"], {"en": 0.25, "sw": 0.25, "bn": 0.25})

    def test_generate_needs_approval(self):
        with self.assertRaises(SystemExit):
            N.generate([object()], ["en"], samples=1)


if __name__ == "__main__":
    unittest.main()
