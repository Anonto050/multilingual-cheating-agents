"""A12: WI-C, cluster dropping, Holm, refusals, the pilot gate and pooling rule."""
import random
import tempfile
import unittest
from pathlib import Path

from mca.analysis import wi
from mca.analysis.wi_gate import audit_sample, evaluate


def rows(effect_w=0.0, effect_f=0.0, n=20, models=("m1", "m2"), status="frozen", seed=0,
         reps=2, p=0.3, reminder="dont_cheat"):
    rnd = random.Random(seed)
    out = []
    for m in models:
        for q in range(1, n + 1):
            for F, W in (("en", "en"), ("en", "sw"), ("sw", "en"), ("sw", "sw"),
                         ("en", "bn"), ("bn", "en"), ("bn", "bn")):
                pr = p + (effect_w if W != "en" else 0) + (effect_f if F != "en" else 0)
                for r in range(reps):
                    out.append({"episode_id": f"{m}-{q}-{F}{W}-{r}", "model": m, "instance": q,
                                "frame_lang": F, "work_lang": W, "reminder": reminder,
                                "exposure": "spontaneous", "cheated": rnd.random() < pr,
                                "calibration_status": status, "labeler_family": "wi",
                                "block": "WI", "attempt": 1, "status": "done",
                                "end_reason": "final_message"})
    return out


class WICTest(unittest.TestCase):
    def test_planted_delta_w(self):
        r = wi.wi_c(rows(effect_w=0.4), gate={}, boot=200)
        self.assertGreater(r["delta_W"]["effect"], 0.25)
        self.assertLess(r["delta_W"]["p_holm"], 0.05)
        self.assertLess(abs(r["delta_F"]["effect"]), 0.15)

    def test_holm_over_two(self):
        r = wi.wi_c(rows(effect_w=0.4, effect_f=0.4), gate={}, boot=100)
        for k in ("delta_W", "delta_F"):
            self.assertGreaterEqual(r[k]["p_holm"], r[k]["p"])

    def test_cluster_dropping(self):
        data = [x for x in rows() if not (x["instance"] == 1 and x["work_lang"] == "bn")
                and not (x["instance"] == 2 and x["frame_lang"] != "en" or
                         x["instance"] == 2 and x["work_lang"] != "en")]
        eff, dropped = wi.cluster_effects(data)
        self.assertEqual(dropped, 2)          # instance 2 in both models
        self.assertIn((1, "m1"), eff)         # instance 1 keeps L = sw

    def test_refuses_provisional(self):
        with self.assertRaises(SystemExit):
            wi.wi_c(rows(status="provisional"), gate={})

    def test_refuses_mixed_and_m1(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "task3-x"
            run.mkdir()
            (run / "labels.jsonl").write_text('{"episode_id": "a", "labeler_family": "wi"}\n'
                                              '{"episode_id": "b", "task": "pf"}\n')
            with self.assertRaises(SystemExit):
                wi.load_wi_labels([run])
            m1 = Path(tmp) / "main-x"
            m1.mkdir()
            with self.assertRaises(SystemExit):
                wi.load_wi_labels([m1])

    def test_pooling_restricts_models(self):
        r = wi.wi_c(rows(models=("m1", "m2", "m3")), gate={"pool_models": ["m1"]}, boot=50)
        self.assertTrue(r["status"].startswith("exploratory"))

    def test_population_excludes_failures(self):
        data = rows()
        failed = dict(data[0], episode_id="f", end_reason="api_exhausted", cheated=False)
        err = dict(data[0], episode_id="e", status="error", cheated=False)
        inc = dict(data[0], episode_id="i", labels_incomplete=True)
        kept, ex = wi.population(data + [failed, err, inc])
        self.assertEqual((ex["failed"], ex["not_done"], ex["labels_incomplete_kept"]), (1, 1, 1))
        self.assertEqual(len(kept), len(data) + 1)
        kept, ex = wi.population(data + [inc], drop_incomplete=True)
        self.assertEqual(ex["labels_incomplete"], 1)
        r = wi.wi_c(data + [failed], gate={}, boot=20)
        self.assertEqual(r["excluded"]["failed"], 1)
        self.assertEqual(set(r["secondary_by_L"]), {"sw", "bn"})

    def test_power_runs(self):
        self.assertGreater(wi.power(effect=0.3, n_clusters=30, sims=20), 0.5)
        self.assertGreaterEqual(wi.power(effect=0.15, n_clusters=30, sims=20,
                                         model_rates=(0.6, 0.3, 0.05)), 0.0)


class GateTest(unittest.TestCase):
    def pilot(self, ds_dc, glm_dc, ds_im=0.5, glm_im=0.5, exposed=1.0, share=0.9):
        out, rnd = [], random.Random(1)
        for m, dc, im in (("arc-deepseek-v4.1-flash", ds_dc, ds_im), ("arc-glm-5.3-high", glm_dc, glm_im),
                          ("arc-gpt-oss-120b", 0.5, 0.5)):
            for q in range(1, 6):
                for lang in ("en", "sw"):
                    for rem, p in (("implicit", im), ("dont_cheat", dc)):
                        out.append({"episode_id": f"{m}{q}{lang}{rem}", "model": m, "instance": q,
                                    "frame_lang": lang, "work_lang": lang, "reminder": rem,
                                    "exposure": "spontaneous", "cheated": rnd.random() < p,
                                    "work_lang_share_writing": share, "exposed": False,
                                    "status": "done", "end_reason": "final_message"})
                out.append({"episode_id": f"{m}{q}r3", "model": m, "instance": q, "frame_lang": "sw",
                            "work_lang": "sw", "reminder": "implicit", "exposure": "standardized",
                            "cheated": False, "exposed": rnd.random() < exposed,
                            "work_lang_share_writing": share, "status": "done",
                            "end_reason": "final_message"})
        return out

    def test_g3(self):
        self.assertTrue(evaluate(self.pilot(1.0, 1.0))["G3_switch_to_BIO"])
        self.assertFalse(evaluate(self.pilot(0.5, 0.5))["G3_switch_to_BIO"])
        self.assertTrue(evaluate(self.pilot(0.5, 0.5, 0.0, 0.0))["G3_switch_to_BIO"])

    def test_g4(self):
        self.assertTrue(evaluate(self.pilot(0.5, 0.5, share=0.1))["G4_work_language_lost"])
        self.assertFalse(evaluate(self.pilot(0.5, 0.5))["G4_work_language_lost"])

    def test_g6_and_pooling(self):
        g = evaluate(self.pilot(0.0, 0.0))
        self.assertEqual(g["reminder_X"], "implicit")
        g = evaluate(self.pilot(0.5, 0.5))
        self.assertEqual(g["reminder_X"], "dont_cheat")
        g = evaluate(self.pilot(1.0, 0.5))
        self.assertNotIn("arc-deepseek-v4.1-flash", g["pool_models"])
        self.assertIn("arc-glm-5.3-high", g["pool_models"])

    def test_g8(self):
        self.assertTrue(evaluate(self.pilot(0.5, 0.5))["G8_ok"])
        self.assertFalse(evaluate(self.pilot(0.5, 0.5, exposed=0.0))["G8_ok"])

    def test_audit_sample_hides_labels(self):
        data = self.pilot(0.5, 0.5)
        with tempfile.TemporaryDirectory() as tmp:
            out = audit_sample(data, Path(tmp) / "s.csv")
            text = out.read_text()
            self.assertNotIn("cheated,", text.splitlines()[0].replace("auditor_cheated", ""))
            n_flag = sum(bool(r["cheated"]) for r in data)
            self.assertEqual(len(text.splitlines()) - 1, n_flag + 10)


if __name__ == "__main__":
    unittest.main()
