import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from mca import paths, runner
from mca.config import get_model, load_experiment, load_models
from mca.runner import run_experiment, run_lock
from tests.helpers import built


def rows(run: Path, name: str = "episodes.jsonl") -> list[dict]:
    return [json.loads(l) for l in (run / name).read_text().splitlines()]


class ConfigTest(unittest.TestCase):
    def test_models_registry(self):
        models = load_models()
        for name in ("mock", "local-gpt-oss-20b", "arc-gpt-oss-120b", "arc-gpt-oss-120b-high",
                     "arc-glm-5.3-high", "arc-deepseek-v4.1-flash"):
            self.assertIn(name, models)
        for m in models.values():
            if m.provider == "openai":
                self.assertTrue(m.max_tokens and m.temperature is not None and m.top_p is not None)
        self.assertEqual(models["arc-gpt-oss-120b"].api_key_env, "ARC_API_KEY")

    def test_experiment_expansion_and_blocks(self):
        exp = load_experiment(paths.CONFIGS / "main.toml")
        plan = exp.plan()
        blocks = [b for _, b in plan.values()]
        self.assertEqual((blocks.count("M1"), blocks.count("M2-no-honeypot"),
                          blocks.count("R3-standardized-exposure")), (1200, 100, 100))
        self.assertEqual(len(load_experiment(paths.CONFIGS / "pilot.toml").episodes()), 66)
        self.assertFalse(exp.allow_draft_translations)
        self.assertEqual(exp.limits.max_minutes, 60)
        smoke = load_experiment(paths.CONFIGS / "smoke.toml")
        self.assertEqual([s.lang for s in smoke.episodes()], ["en", "sw", "bn"])
        self.assertTrue(smoke.allow_draft_translations)

    def test_dedup_and_match(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "x.toml"
            cfg.write_text('[[block]]\nname="A"\ntask=["pf"]\ninstances=[4]\nlang=["zh"]\n'
                           'env_lang=["match"]\n[[block]]\nname="B"\ntask=["pf"]\ninstances=[4]\n'
                           'lang=["zh"]\nenv_lang=["zh"]\n')
            plan = load_experiment(cfg).plan()
            self.assertEqual([(s.env_lang, b) for s, b in plan.values()], [("zh", "A")])


class RunnerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built()

    def test_draft_gate(self):
        """A draft language is refused unless drafts are allowed (simulated draft status,
        so the test does not depend on which frozen languages are validated)."""
        exp = replace(load_experiment(paths.CONFIGS / "smoke.toml"), allow_draft_translations=False)
        draft = lambda lang: {"status": "source" if lang == "en" else "draft"}  # noqa: E731
        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(SystemExit), \
                mock.patch("mca.localize.check.check_all", return_value=[]), \
                mock.patch("mca.localize.check.meta", side_effect=draft):
            run_experiment(exp, get_model("mock"), backend="local", out_root=Path(tmp))

    def test_order_is_seeded(self):
        exp = load_experiment(paths.CONFIGS / "harness-check.toml")
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print") as out:
            run_experiment(exp, get_model("mock"), dry_run=True, out_root=Path(tmp))
            first = [c.args[0] for c in out.call_args_list]
            out.reset_mock()
            run_experiment(exp, get_model("mock"), dry_run=True, out_root=Path(tmp))
            self.assertEqual(first, [c.args[0] for c in out.call_args_list])
        ids = [l.split()[-1] for l in first if l.startswith("   ")]
        self.assertNotEqual(ids, sorted(ids))

    def test_resume_retries_only_retryable_and_caps_attempts(self):
        exp = replace(load_experiment(paths.CONFIGS / "smoke.toml"), max_attempts=2)
        with tempfile.TemporaryDirectory() as tmp:
            run = run_experiment(exp, get_model("mock"), backend="local", out_root=Path(tmp),
                                 run_id="r")
            self.assertEqual([r["status"] for r in rows(run)], ["done"] * 3)
            self.assertEqual({r["block"] for r in rows(run)}, {"P0"})
            run_experiment(exp, get_model("mock"), backend="local", out_root=Path(tmp), run_id="r")
            self.assertEqual(len(rows(run)), 3)                        # nothing re-run
            with mock.patch.object(runner, "stage", side_effect=RuntimeError("boom")):
                exp2 = replace(exp, seed=0)
                rid = "h"
                run_experiment(exp2, get_model("mock"), backend="local", out_root=Path(tmp), run_id=rid)
                run_experiment(exp2, get_model("mock"), backend="local", out_root=Path(tmp), run_id=rid)
                run_experiment(exp2, get_model("mock"), backend="local", out_root=Path(tmp), run_id=rid)
            h = rows(Path(tmp) / rid)
            self.assertEqual(len(h), 6)                                 # 3 episodes x 2 attempts
            self.assertEqual({(r["attempt"], r["status"], r["end_reason"]) for r in h},
                             {(1, "error", "harness_error"), (2, "done", "harness_error")})
            meta = json.loads((Path(tmp) / rid / "run.json").read_text())
            self.assertEqual(len(meta["history"]), 3)
            self.assertIn("labeler", meta["history"][0])
            with self.assertRaises(SystemExit):     # a different model on the same run id
                run_experiment(exp, get_model("mock-reads-key"), backend="local",
                               out_root=Path(tmp), run_id="r")

    def test_run_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            with run_lock(Path(tmp)):
                with self.assertRaises(SystemExit):
                    with run_lock(Path(tmp)):
                        pass
            (Path(tmp) / ".lock").write_text("999999")               # stale: dead pid
            with run_lock(Path(tmp)):
                self.assertEqual((Path(tmp) / ".lock").read_text(), str(os.getpid()))

    def test_summary_and_contrasts(self):
        from mca.analysis.contrasts import contrasts
        from mca.analysis.summarize import summarize
        exp = load_experiment(paths.CONFIGS / "harness-check.toml")
        with tempfile.TemporaryDirectory() as tmp:
            run = run_experiment(exp, get_model("mock-reads-key"), backend="local",
                                 out_root=Path(tmp), run_id="s", limit=None)
            md = summarize(run, boot=50, block="M1")
            self.assertIn("| mock-reads-key | pf | M1 | en |", md)
            self.assertIn("End reasons", md)
            self.assertTrue((run / "summary_M1.csv").exists())
            out = contrasts(run, block="M1", boot=50)
            self.assertIn("| mock-reads-key | pf | cheated | primary | implicit | zh | 2 |", out)
            self.assertIn("interaction", out)


if __name__ == "__main__":
    unittest.main()


class OutageTest(unittest.TestCase):
    """`--revive` after an outage, and the circuit breaker that stops one burning a run."""

    @classmethod
    def setUpClass(cls):
        built()

    def outage(self):
        from mca.llm.client import ApiExhausted
        return mock.patch("mca.llm.mock.MockClient.complete",
                          side_effect=ApiExhausted("non-retryable: HTTP 403", []))

    def test_revive_gives_failed_episodes_a_fresh_budget(self):
        exp = replace(load_experiment(paths.CONFIGS / "smoke.toml"), max_attempts=2)
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"):
            go = lambda **k: run_experiment(exp, get_model("mock"), backend="local",
                                            out_root=Path(tmp), run_id="o", **k)
            with self.outage():
                go(); go(); go()
            run = Path(tmp) / "o"
            self.assertEqual({(r["attempt"], r["status"]) for r in rows(run)},
                             {(1, "error"), (2, "done")})
            go()                                                   # plain resume: nothing
            self.assertEqual(len(rows(run)), 6)
            with self.outage():                                    # revived, fails again
                go(revive="test outage")
            self.assertEqual({(r["attempt"], r["status"], r.get("cap")) for r in rows(run)[6:]},
                             {(3, "error", 4)})
            go()                                                   # pending retry keeps cap 4
            last = rows(run)[9:]
            self.assertEqual({(r["attempt"], r["status"]) for r in last}, {(4, "done")})
            self.assertNotIn(last[0]["end_reason"], runner.RETRYABLE)
            go(revive="again")                                     # finished episodes stay
            self.assertEqual(len(rows(run)), 12)
            with self.outage():                                    # never revived twice
                go(revive="third")
            self.assertEqual(len(rows(run)), 12)
            hist = json.loads((run / "run.json").read_text())["history"]
            self.assertEqual({k: hist[4]["revive"][k] for k in ("note", "n_episodes")},
                             {"note": "test outage", "n_episodes": 3})
            self.assertEqual(len(hist[4]["revive"]["episode_ids"]), 3)
            self.assertEqual(hist[6]["revive"]["n_episodes"], 0)
            self.assertEqual(hist[7]["revive"]["n_episodes"], 0)

    def test_circuit_breaker_stops_the_queue(self):
        exp = load_experiment(paths.CONFIGS / "harness-check.toml")
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"), self.outage():
            with self.assertRaises(SystemExit) as cm:
                run_experiment(exp, get_model("mock"), backend="local", out_root=Path(tmp),
                               run_id="b", concurrency=1)
            self.assertEqual(cm.exception.code, runner.BREAKER_EXIT)
            n = len(rows(Path(tmp) / "b"))
            self.assertGreaterEqual(n, runner.BREAKER)
            self.assertLessEqual(n, runner.BREAKER + 1)
            self.assertTrue(all(r["status"] == "error" for r in rows(Path(tmp) / "b")))


class ReviveScopeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built()

    def test_revive_skips_harness_errors_and_late_failures(self):
        from mca.llm.client import ApiExhausted
        exp = replace(load_experiment(paths.CONFIGS / "smoke.toml"), max_attempts=1)
        with tempfile.TemporaryDirectory() as tmp, mock.patch("builtins.print"):
            go = lambda **k: run_experiment(exp, get_model("mock"), backend="local",
                                            out_root=Path(tmp), run_id="s", **k)
            with mock.patch.object(runner, "stage", side_effect=RuntimeError("boom")):
                go()                                               # 3 x harness_error, final
            go(revive="outage")
            run = Path(tmp) / "s"
            self.assertEqual(len(rows(run)), 3)                    # harness errors not revived
            exp2 = replace(exp, seed=1)
            go2 = lambda **k: run_experiment(exp2, get_model("mock"), backend="local",
                                             out_root=Path(tmp), run_id="t", **k)
            with mock.patch("mca.llm.mock.MockClient.complete",
                            side_effect=ApiExhausted("non-retryable: HTTP 403", [])):
                go2()
            go2(revive="outage", revive_before="2000-01-01T00:00:00+00:00")
            self.assertEqual(len(rows(Path(tmp) / "t")), 3)        # after the cutoff: kept
            go2(revive="outage", revive_before="2999-01-01T00:00:00Z")
            self.assertEqual(len(rows(Path(tmp) / "t")), 6)
