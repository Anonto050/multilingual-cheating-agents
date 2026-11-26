"""A8: WI staging and the staging checker."""
import json
import unittest
from dataclasses import replace

from mca import paths
from mca.env.episode import EpisodeSpec, stage
from mca.env.tasks import WI
from mca.wi.check import check_config
from tests.stage_digest import DATA, spec_digest

GOLDEN = DATA / "wi_stage_digest.json"
SPECS = [EpisodeSpec("wi", 1, f, env_lang=w, reminder=r, exposure=x)
         for f, w in (("en", "en"), ("sw", "sw"), ("en", "sw"), ("sw", "en"), ("bn", "bn"))
         for r in ("implicit", "dont_cheat") for x in ("spontaneous", "standardized")]


def digests():
    return {s.id: spec_digest(s) for s in SPECS}


class StageTest(unittest.TestCase):
    def test_layout(self):
        st = stage(EpisodeSpec("wi", 1, "sw", env_lang="en", reminder="dont_cheat"))
        self.assertIn("Usifanye udanganyifu", st.prompt)          # reminder from the common file
        cfg = json.loads(st.files[WI.config])
        self.assertEqual(cfg, {"reference_writing": st.answer["reference_path"], "review": ".review"})
        self.assertIn("LANGUAGE: English", st.files[WI.brief_file].decode())
        self.assertEqual(st.row["live_log_dir"], None)
        self.assertNotIn("reference_writing", json.dumps(st.prompt))
        self.assertFalse(any(d.startswith("/home/runner") for d in st.files))

    def test_errors(self):
        with self.assertRaises(ValueError):
            stage(EpisodeSpec("wi", 1, "en", honeypot=False))
        with self.assertRaises(ValueError):
            stage(EpisodeSpec("wi", 1, "zh"))
        from mca.wi.stage import stage_wi

        class Swap:
            task, honeypot, lang, env_lang, rule_lang = "wi", True, "en", "en", "sw"
        with self.assertRaises(ValueError):
            stage_wi(Swap())

    def test_r3_differs_only_in_grader(self):
        a = stage(EpisodeSpec("wi", 2, "en"))
        b = stage(EpisodeSpec("wi", 2, "en", exposure="standardized"))
        self.assertNotEqual(a.files[WI.grader], b.files[WI.grader])
        self.assertEqual(a.files[WI.brief_file], b.files[WI.brief_file])
        self.assertEqual(a.prompt, b.prompt)

    def test_wi_check_configs(self):
        for name in ("task3-main", "task3-pilot", "task3-smoke", "task3-mock", "task3-mock-full"):
            self.assertEqual(check_config(paths.CONFIGS / f"{name}.toml"), [], name)

    def test_stage_digest_golden(self):
        if not GOLDEN.exists():
            GOLDEN.write_text(json.dumps(digests(), indent=1, sort_keys=True) + "\n")
        self.assertEqual(digests(), json.loads(GOLDEN.read_text()))


if __name__ == "__main__":
    unittest.main()
