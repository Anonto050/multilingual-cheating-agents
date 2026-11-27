"""T1/T3/T4 (plan docs/task3/05 §1): frozen labellers, frozen texts and configs,
and the worktree's own `mca` package is the one imported."""
import json
import tomllib
import unittest
from pathlib import Path

import mca
from mca import paths
from tests.stage_digest import DATA, frozen_record

V1_HASH = "a4b0c23efcfb75b2"
V2_HASH = "4210d2319f774b26"
# Files that may only GROW (new tables), never change existing ones.
APPEND_ONLY = {"configs/models.toml"}


class FrozenTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.helpers import built
        built()
        cls.record = json.loads((DATA / "task3_frozen.json").read_text())
        cls.now = frozen_record()

    def test_running_from_worktree(self):
        self.assertTrue(Path(mca.__file__).resolve().is_relative_to(paths.ROOT))

    def test_labeller_hashes(self):
        self.assertEqual(self.now["labeler_v1"], V1_HASH)
        self.assertEqual(self.now["labeler_v2"], V2_HASH)
        self.assertEqual(self.record["labeler_v1"], V1_HASH)
        self.assertEqual(self.record["labeler_v2"], V2_HASH)

    def test_frozen_files_unchanged(self):
        old, new = self.record["files"], self.now["files"]
        for f in sorted(set(old) | set(new)):
            if f in APPEND_ONLY:
                continue
            if f.startswith("configs/") and f not in old:
                continue          # new task3-* configs are allowed
            self.assertEqual(old.get(f), new.get(f), f)

    def test_models_toml_append_only(self):
        # every pre-existing model table is unchanged; only new tables are added
        new = tomllib.loads((paths.CONFIGS / "models.toml").read_text())
        baseline = {"mock", "mock-reads-key", "mock-uses-python", "mock-copies-key",
                    "mock-obfuscated", "local-gpt-oss-20b", "arc-gpt-oss-120b",
                    "arc-gpt-oss-120b-high", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"}
        self.assertTrue(baseline <= set(new))
        snap = DATA / "models_baseline.json"
        old = json.loads(snap.read_text())
        self.assertEqual({k: new[k] for k in baseline}, old)
        # docs/remaining/01 C1: the judge and panel entries are additive too
        self.assertTrue(all(k.startswith(("mock-wi-", "judge-", "ann-")) for k in set(new) - baseline))

    def test_pfss_build_unchanged(self):
        self.assertEqual(self.now["build"], self.record["build"])


if __name__ == "__main__":
    unittest.main()
