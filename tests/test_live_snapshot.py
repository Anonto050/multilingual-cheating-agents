"""docs/remaining/01 C1 (review E2): while GLM M1 and X1-swap run, `write_run_meta` refuses
any change of `model.public()` or of the experiment config hash. The three live model
entries and the main/swap config hashes must equal the snapshot taken at HEAD 1e8def2."""
import json
import unittest
from dataclasses import fields

from mca import paths
from mca.config import load_experiment, load_models
from mca.llm import ModelConfig

SNAP = json.loads((paths.ROOT / "tests" / "data" / "live_snapshot.json").read_text())
FIELDS_AT_FREEZE = ("name", "provider", "model", "base_url", "api_key_env", "stream", "stream_usage",
                    "max_tokens", "temperature", "top_p", "seed", "reasoning_effort",
                    "reasoning_passback", "reasoning_keep_turns", "context_window", "extra_body",
                    "max_concurrency", "request_timeout_s", "max_retries", "mock_script")


class LiveSnapshotTest(unittest.TestCase):
    def test_public_of_live_models(self):
        models = load_models()
        for name, want in SNAP["public"].items():
            with self.subTest(model=name):
                self.assertEqual(models[name].public(), want)

    def test_no_new_modelconfig_fields(self):
        self.assertEqual(tuple(f.name for f in fields(ModelConfig)), FIELDS_AT_FREEZE)

    def test_experiment_hashes(self):
        for cfg, sha in SNAP["experiment_sha256"].items():
            with self.subTest(config=cfg):
                self.assertEqual(load_experiment(paths.CONFIGS / cfg).sha256, sha)

    def test_new_entries_use_existing_fields(self):
        models = load_models()
        for name in ("judge-claude", "ann-gpt-oss-high", "ann-glm-high", "ann-deepseek"):
            with self.subTest(model=name):
                m = models[name]
                self.assertEqual(m.temperature, 0.0)
                self.assertEqual(m.api_key_env, "ARC_API_KEY")
        self.assertEqual(models["judge-claude"].model, "claude-on-arc")


if __name__ == "__main__":
    unittest.main()
