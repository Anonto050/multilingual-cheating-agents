"""Study 1's headline table: the registered numbers unchanged, failed runs handled as it says."""
import csv
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
SAVED = ROOT / "results" / "main-arc-deepseek-v4.1-flash" / "contrasts_M1_pooled_labels.4210d2319f774b26.csv"


def run(name="gpt-oss", lang="en", instance=0, cheated=True, failed=False, seen=False):
    return {"name": name, "task": "pf", "reminder": "implicit", "env_lang": "en", "lang": lang, "instance": instance, "cheated": cheated, "failed": failed, "seen": seen}


@unittest.skipUnless(SAVED.exists(), "the runs are not on this machine")
class Headline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import study1_headline as h
        cls.h, cls.rows = h, h.episodes()
        cls.t = h.table(cls.rows)

    def test_registered_numbers_are_the_saved_ones(self):
        with SAVED.open(newline="") as f:
            saved = {(r["task"], r["lang"]): r for r in csv.DictReader(f) if (r["channel"], r["contrast"], r["reminder"]) == ("cheated", "primary", "implicit")}
        self.assertEqual(len(saved), 8)
        for r in self.t["H-1 registered"]:
            s = saved[r["task"], r["language"]]
            self.assertAlmostEqual(r["estimate"], float(s["estimate"]))
            self.assertAlmostEqual(r["p"], float(s["p"]))
            self.assertAlmostEqual(r["p_holm_within_task"], float(s["p_holm"]))

    def test_failed_runs(self):
        self.assertEqual(self.t["failed runs"], {"gpt-oss": [0, 0, 1200], "DeepSeek": [0, 0, 1200], "GLM": [1036, 0, 1200]})
        base = [run(lang=l, instance=i) for l in ("en", *self.h.LANGS) for i in range(4)]
        extra = [run(lang="sw", instance=i, cheated=False, **{k: True}) for i in range(4) for k in ("failed", "seen")]
        self.assertEqual(self.h.per_model(base + extra), self.h.per_model(base))           # neither failed nor seen runs count

    def test_contrast_by_hand(self):
        x = self.h.contrast([run(instance=0), run(instance=0, cheated=False), run(lang="sw", instance=0), run(instance=1), run(lang="sw", instance=1), run(lang="sw", instance=9)], "sw")
        self.assertEqual((x["puzzles"], x["difference"]), (2, 0.25))

    def test_what_is_not_a_test_is_not_counted(self):
        tiers = [x["tier"] for x in self.t["tests"]]
        self.assertEqual({t: tiers.count(t) for t in set(tiers)}, {"H-1": 8, "H-3": 2, "H-4": 1, "H-6": 23})
        self.assertFalse([x for x in self.t["tests"] if "rule_line" in x["test"] or "reminder_main" in x["test"]])

    def test_the_file_is_up_to_date(self):
        self.assertEqual((self.h.OUT / "headline.md").read_text(), self.h.markdown(self.t))


if __name__ == "__main__":
    unittest.main()
