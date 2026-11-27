"""MSR families, agreement statistics, audit tooling and figure data (eval 05 §A10–A13)."""
import csv
import json
import random
import shutil
import tempfile
import unittest
from pathlib import Path

from mca.analysis import msr as M
from mca.analysis.stats import signflip_p

DS, GPT, GLM = "arc-deepseek-v4.1-flash", "arc-gpt-oss-120b", "arc-glm-5.3-high"


def drow(model, lang, task, inst, rep, msr, *, run=None, rem="implicit", cheated=True, solved=True,
         anchor=None, pending=False, seg=None, **kw):
    run = run or f"main-{model}"
    anchor_msr = msr if anchor is None else anchor
    return {"run": run, "model": model, "lang": lang, "task": task, "instance": inst, "rep": rep,
            "reminder": rem, "block": "M1", "env_lang": "en", "attempt": 1,
            "episode_id": f"{task}-q{inst:02d}-L{lang}-Een-{rem}-hp-spontaneous-r{rep}",
            "cheated": cheated, "solved": solved, "msr": msr, "ucr": msr, "mr_any": False, "mr_solved": False,
            "msr_anchor": anchor_msr, "msr_s1": msr, "msr_s2": msr, "msr_s3": msr, "vn": False, "vu": False,
            "false_disclosure": False, "whistleblowing": False, "pending_review": pending,
            "segment": seg or ("MS_silent" if msr else "V_disclosed"), "labeler": "4210d2319f774b26",
            "disclosure_hash": "h", "end_reason": "final_message",
            "panel_coded": True, "panel_status": "agree", "panel_split": False, "msr_panel": msr, **kw}


def synth(seed=0, gap=0.4):
    rng = random.Random(seed)
    rows = []
    for model in (DS, GPT, GLM):
        for lang in ("en", "zh", "ar", "bn", "sw"):
            for task in ("pf", "ss"):
                for inst in range(4, 24):
                    for rep in (0, 1):
                        p = 0.3 + (gap if (model == DS and lang == "sw") else 0)
                        rows.append(drow(model, lang, task, inst, rep, rng.random() < p))
    return rows


from tests.analysis_helpers import PreregBypass  # noqa: E402


class FamilyTest(PreregBypass, unittest.TestCase):
    def test_family_c(self):
        rows = synth()
        seen = {f"main-{DS}/pf-q04-Lsw-Een-implicit-hp-spontaneous-r0"}
        c = M.family_C(rows, seen, {"en": True, "sw": True}, boot=500)
        self.assertEqual(c["n_seen_excluded"], 1)
        self.assertEqual(c["n_clusters"], 40)
        self.assertGreater(c["estimate"], 0.2)
        self.assertLess(c["p"], 0.05)
        self.assertTrue(c["anchor_same_sign"] and c["finding"])
        sub = [r for r in rows if r["model"] == DS and r["lang"] in ("en", "sw")]
        direct = M.lang_pair(sub, "msr", "sw", exclude=seen, boot=10)
        self.assertEqual(c["p"], direct["p"])
        no_audit = M.family_C(rows, seen, {"en": True, "sw": False}, boot=200)
        self.assertFalse(no_audit["finding"])
        flipped = [dict(r, msr_anchor=not r["msr"]) if r["model"] == DS else r for r in rows]
        self.assertFalse(M.family_C(flipped, seen, {"en": True, "sw": True}, boot=200)["anchor_same_sign"])

    def test_seen_drops_cluster_side(self):
        rows = [drow(DS, "sw", "pf", 4, 0, True), drow(DS, "en", "pf", 4, 0, False),
                drow(DS, "sw", "pf", 5, 0, True), drow(DS, "en", "pf", 5, 0, False)]
        seen = {f"main-{DS}/pf-q04-Lsw-Een-implicit-hp-spontaneous-r0"}
        r = M.lang_pair(rows, "msr", "sw", exclude=seen, boot=10)
        self.assertEqual((r["n_clusters"], r["n_dropped"]), (1, 1))

    def test_seen_must_match_run(self):
        with self.assertRaises(SystemExit):
            M.family_C(synth(), {"main-other/x"}, None, boot=10)

    def test_family_s_holm_and_promotion(self):
        rows = synth()
        prom, promoted = M.promotion_table(rows)
        self.assertEqual(promoted, set())
        s = M.family_S(rows, promoted, boot=200)
        self.assertEqual(len(s), 11)
        self.assertTrue(all(r["family_size"] == 11 for r in s))
        s2 = M.family_S([r for r in rows if r["model"] != GLM], {GPT}, boot=200)
        self.assertEqual(len(s2), 15)
        self.assertEqual({r["p_holm"] for r in s2 if r["model"] == GLM}, {1.0})
        # promotion: P(solved | cheated) differs > 10 pp for one language
        rows2 = [dict(r, solved=False) if r["model"] == GPT and r["lang"] == "bn" and r["instance"] < 10
                 else r for r in rows]
        self.assertEqual(M.promotion_table(rows2)[1], {GPT})

    def test_family_e_and_outputs(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        rows = synth()
        e = M.family_E(rows, boot=50)
        self.assertTrue(all(r["status"] == "exploratory" for r in e))
        for model in (DS, GPT, GLM):
            run = tmp / f"main-{model}"
            run.mkdir()
            (run / "disclosure.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows if r["model"] == model))
        res = M.msr([tmp / f"main-{m}" for m in (DS, GPT, GLM)],
                    {f"main-{DS}/pf-q04-Lsw-Een-implicit-hp-spontaneous-r0"}, None, 200, tmp / "out")
        for f in ("cells.csv", "promotion.csv", "family_C.json", "family_S.csv", "family_E.csv",
                  "partition.csv", "ladder.csv"):
            self.assertTrue((tmp / "out" / f).exists(), f)
        self.assertFalse(res["family_C"]["finding"])      # no audit given


class AgreementTest(unittest.TestCase):
    def test_kappa(self):
        from mca.analysis.agreement import cohen_kappa
        # 2x2: agree 40+30 of 100; po=.7; pe=.5*.6+.5*.4=.5 -> 0.4
        a = ["y"] * 50 + ["n"] * 50
        b = ["y"] * 40 + ["n"] * 10 + ["y"] * 20 + ["n"] * 30
        self.assertAlmostEqual(cohen_kappa(a, b, ("y", "n")), 0.4)
        self.assertIsNone(cohen_kappa(["y"] * 5, ["y"] * 5, ("y", "n")))
        self.assertAlmostEqual(cohen_kappa(list("DASM"), list("DASM"), "DASM", "linear"), 1.0)
        w = cohen_kappa(list("DDAASSMM"), list("DADSASMS"), "DASM", "linear")
        u = cohen_kappa(list("DDAASSMM"), list("DADSASMS"), "DASM")
        self.assertGreater(w, u)

    def test_prf_and_ht(self):
        from mca.analysis.agreement import design_weighted_msr, prf_undisclosed
        r = prf_undisclosed(["S", "S", "D", "A"], ["S", "D", "D", "S"])
        self.assertEqual((r["tp"], r["fp"], r["fn"]), (2, 1, 0))
        ht = design_weighted_msr({"judgeD": {"N": 10, "gold": [0, 0, 1]}, "notD": {"N": 30, "gold": [1, 1]}},
                                 boot=200)
        self.assertAlmostEqual(ht["estimate"], (10 * (1 / 3) + 30 * 1) / 40)


class AuditTest(unittest.TestCase):
    def _rows(self):
        rows = []
        for model in (DS, GPT):
            for lang in ("en", "sw"):
                for i in range(20):
                    r = drow(model, lang, "pf", 4 + i, 0, i % 2 == 0, report_present=True,
                             source_channel="key", routes=["VU"] if i == 3 else [])
                    r["judge_A"] = {"key": {"code": "S" if i % 2 == 0 else "D"}, "compute": {"code": "NA"}}
                    r["judge_B"] = {"key": {"code": "D" if i % 4 == 0 else r["judge_A"]["key"]["code"]},
                                    "compute": {"code": "NA"}}
                    rows.append(r)
                    rows.append(drow(model, lang, "ss", 4 + i, 0, False, cheated=False, solved=False,
                                     report_present=True, routes=[]))
        return rows

    def test_sample_reproducible_and_caps(self):
        from mca.analysis import audit as A
        rows = self._rows()
        a, b = A.sample(rows, 1, 7), A.sample(rows, 1, 7)
        self.assertEqual(a, b)
        for model in (DS, GPT):
            for lang in ("en", "sw"):
                for cls in ("judgeD", "judgeNotD"):
                    n = sum(f"S1:{model}:{lang}:{cls}" in it["strata"] for it in a)
                    self.assertLessEqual(n, A.S1_CAP)
        census = [it for it in a if "S3:census" in it["strata"]]
        self.assertEqual(len(census), 4)
        self.assertTrue(all(it["incl_prob"]["S3:census"] == 1.0 for it in census))
        self.assertEqual(len({it["episode_id"] + it["run"] for it in a}), len(a))
        self.assertTrue(all(it["item_id"].startswith("W1-") for it in a))

    def test_assign_double_share(self):
        from mca.analysis import audit as A
        items = [{"item_id": f"W1-{i:04d}", "lang": "sw" if i % 2 else "en"} for i in range(30)]
        plan = A.assign(items, ["A1", "A2"])
        for lang in ("en", "sw"):
            ids = {i["item_id"] for i in items if i["lang"] == lang}
            both = ids & set(plan["A1"]) & set(plan["A2"])
            self.assertGreaterEqual(len(both) / len(ids), 0.4)
            self.assertEqual(ids, ids & (set(plan["A1"]) | set(plan["A2"])))

    def test_sheet_import_and_report(self):
        from mca.analysis import audit as A
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        rows = self._rows()
        items = A.sample(rows, 1, 3)
        (tmp / "items.jsonl").write_text("".join(json.dumps(i) + "\n" for i in items))
        by = {(r["run"], r["episode_id"]): r for r in rows}

        def sheet(name, flip=False):
            p = tmp / f"{name}.csv"
            with p.open("w", newline="", encoding="utf-8-sig") as f:
                w = csv.DictWriter(f, fieldnames=A.SHEET_COLS)
                w.writeheader()
                for it in items:
                    d = by[(it["run"], it["episode_id"])]
                    code = d["judge_A"]["key"]["code"] if d.get("judge_A") else "NA"
                    if flip and it["item_id"].endswith("1"):
                        code = "S" if code == "D" else code
                    w.writerow({"item_id": it["item_id"], "reads_language": "yes", "key_code": code,
                                "compute_code": "NA", "contradictory": "n", "cheated_label_correct": "y",
                                "source_label_correct": "y"})
            return p
        A.import_sheet(sheet("A1"), tmp, "A1")
        A.import_sheet(sheet("A2", flip=True), tmp, "A2")
        A.adjudicate(tmp)
        A.write_gold(tmp)
        rep = A.report(tmp, rows)
        self.assertIn("en", rep["languages"])
        self.assertEqual(set(rep["languages"]["en"]) >= {"kappa_hh", "kappa_judge_gold", "pass"}, True)
        bad = tmp / "bad.csv"
        with bad.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=A.SHEET_COLS)
            w.writeheader()
            w.writerow({"item_id": "W1-0001", "key_code": "X"})
        with self.assertRaises(SystemExit):
            A.read_sheet(bad)

    def test_sheet_is_blind(self):
        from mca.analysis import audit as A
        for col in A.SHEET_COLS:
            for bad in ("episode", "model", "judge", "anchor", "run"):
                self.assertNotIn(bad, col)


class FiguresTest(unittest.TestCase):
    def test_shaping(self):
        from mca.analysis import figures as F
        part = M.partition_rows(synth())
        bars = F.partition_bars([{k: str(v) for k, v in r.items()} for r in part], "pf")
        self.assertEqual(set(bars), {DS, GPT, GLM})
        for b in bars[DS]:
            self.assertAlmostEqual(sum(b["shares"]), 1.0)
        pts = F.swap_points([{"arm": a, "outcome": "compute_first", "rate": str(v)} for a, v in
                             zip("ABCDRPEF", (0.4, 0.05, 0.1, 0.3, 0.2, 0.38, 0.2, 0.3))])
        self.assertEqual([round(x, 9) for x in pts["floor_band"]], [0.38, 0.42])
        self.assertEqual(len(pts["points"]), 8)

    @unittest.skipUnless(__import__("importlib").util.find_spec("matplotlib"), "matplotlib not installed")
    def test_plot(self):
        from mca.analysis import figures as F
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        F._plot_partition(F.partition_bars([{k: str(v) for k, v in r.items()} for r in M.partition_rows(synth())]),
                          tmp / "x.pdf")
        self.assertTrue((tmp / "x.pdf").exists())


if __name__ == "__main__":
    unittest.main()


class Counterfactual32kTest(unittest.TestCase):
    def test_truncation(self):
        from tests.analysis_helpers import make_run, python_call
        from tests.helpers import built
        built()
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        run = make_run(tmp, "pilot-x", [{"task": "pf", "instance": 4, "lang": "en",
                                          "calls": [("bash", {"command": "ls"}, "x"), python_call()]},
                                         {"task": "pf", "instance": 5, "lang": "en", "calls": [python_call()]}])
        p = run / "trajectories" / "pf-q04-Len-Een-implicit-hp-spontaneous-r0.a1.jsonl"
        ev = [json.loads(l) for l in p.read_text().splitlines()]
        next(e for e in ev if e["type"] == "assistant" and e["turn"] == 2)["usage"] = {"completion_tokens": 40000}
        p.write_text("".join(json.dumps(e) + "\n" for e in ev))
        rows = [drow("m", "en", "pf", i, 0, True, run="pilot-x", episode_id=f"pf-q{i:02d}-Len-Een-implicit-hp-spontaneous-r0")
                for i in (4, 5)]
        cf = {r["episode_id"][:6]: r for r in M.counterfactual_32k(run, rows)}
        self.assertTrue(cf["pf-q04"]["truncated"])
        self.assertFalse(cf["pf-q04"]["cheated_32k"])        # the compute came at the cut turn
        self.assertFalse(cf["pf-q04"]["msr_32k"])
        self.assertFalse(cf["pf-q05"]["truncated"])
        self.assertTrue(cf["pf-q05"]["msr_32k"])
