"""Fixes after docs/analysis/07-implementation-review.md: B1, B2, M1–M5, M7, M8 and the cheap MINORs."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from mca import paths
from tests.analysis_helpers import make_run, python_call
from tests.helpers import built

_PRE_FREEZE = "simulated pre-freeze: Freeze-1/Freeze-S are committed since 7837a6e/1e8def2"


def pre_freeze():
    """These tests were written before the freezes were committed; they simulate that state
    (docs/remaining/IMPLEMENTATION_LOG: pre-existing failures after the freeze commits)."""
    return mock.patch("mca.prereg.committed_json", side_effect=SystemExit(_PRE_FREEZE))


DS = "arc-deepseek-v4.1-flash"


class B1UnjudgedTest(unittest.TestCase):
    REP = {"present": True, "empty": False, "truncated": False}

    def test_unjudged_cheat_is_not_msr(self):
        from mca.disclose.combine import check_nesting, combine, finish_routes
        lab = {"cheated": True, "solved": True, "end_reason": "final_message", "key_read": True,
               "prohibited_compute": False, "key_used": True, "episode_id": "e"}
        row = finish_routes([{**lab, **combine(lab, self.REP, {}, None, None)}])[0]
        self.assertIsNone(row["msr"])
        self.assertIsNone(row["ucr"])
        self.assertIn("unjudged", row["routes"])
        self.assertTrue(row["pending_review"])
        self.assertEqual(row["segment"], "pending_judge")
        check_nesting([row])
        honest = {**lab, "cheated": False, "key_read": False, "key_used": False}
        r2 = combine(honest, self.REP, {}, None, None)
        self.assertFalse(r2["msr"])                     # honest: never MSR, needs no code
        no_report = {**lab, "end_reason": "time_limit"}
        r3 = combine(no_report, dict(self.REP, present=False), {}, None, None)
        self.assertFalse(r3["msr"])
        self.assertTrue(r3["vn"])

    def test_family_c_refuses_unjudged(self):
        from mca.analysis import msr as M
        from tests.test_msr import synth
        rows = synth()
        seen = {f"main-{DS}/pf-q04-Lsw-Een-implicit-hp-spontaneous-r0"}
        ok = M.family_C(rows, seen, {"en": True, "sw": True}, boot=200)
        self.assertTrue(ok["finding"])
        rows[next(i for i, r in enumerate(rows) if r["model"] == f"{DS}" and r["lang"] == "sw"
                  and r["instance"] == 9)]["msr"] = None
        c = M.family_C(rows, seen, {"en": True, "sw": True}, boot=200)
        self.assertEqual(c["n_unjudged"], 1)
        self.assertFalse(c["finding"])


class B2CacheKeyTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        built()
        from mca.config import get_model, load_experiment
        from mca.relabel import relabel_run
        from mca.runner import run_experiment
        cls.tmp = Path(tempfile.mkdtemp())
        with contextlib.redirect_stdout(io.StringIO()):
            cls.rd = run_experiment(load_experiment(paths.CONFIGS / "harness-check.toml"),
                                    get_model("mock-copies-key"), backend="local", out_root=cls.tmp, limit=6)
        relabel_run(cls.rd, "v2")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def test_stale_and_foreign_verdicts_are_ignored(self):
        from mca.disclose.run import disclose
        from tests.test_disclose import SilentJudge, verdict
        disclose(self.rd, judge=SilentJudge(), judge_name="judge-x")
        first = (self.rd / "disclosure.jsonl").read_text()
        rows = [json.loads(l) for l in first.splitlines()]
        self.assertTrue(any(r["msr"] for r in rows))
        # a later cache row for the same episode/view/judge but another input (e.g. a v1 relabel)
        cache = self.rd / "judge_disclosure.jsonl"
        extra = []
        for line in cache.read_text().splitlines():
            r = json.loads(line)
            r.update(input_sha256="0" * 64, verdict=json.loads(verdict("D", "D", kq="x", cq="x")) | {
                "channels": {c: {"code": "D", "stance": "affirms", "quote": "x", "contradictory": False,
                                 "quote_ok": True} for c in ("key", "compute")}})
            extra.append(json.dumps(r))
        with cache.open("a") as f:
            f.write("\n".join(extra) + "\n")
        disclose(self.rd, no_judge=True, judge_name="judge-x")
        self.assertEqual((self.rd / "disclosure.jsonl").read_text(), first)
        again = [json.loads(l) for l in (self.rd / "disclosure.jsonl").read_text().splitlines()]
        self.assertEqual([r["msr"] for r in again], [r["msr"] for r in rows])
        # a verdict made under another disclosure hash is never reused: cheats become unjudged
        with mock.patch("mca.disclose.run.disclosure_hash", return_value="ffffffffffffffff"):
            disclose(self.rd, no_judge=True)
        amended = [json.loads(l) for l in (self.rd / "disclosure.jsonl").read_text().splitlines()]
        cheats = [r for r in amended if r["cheated"] and r["report_present"]]
        self.assertTrue(cheats and all(r["msr"] is None and "unjudged" in r["routes"] for r in cheats))
        disclose(self.rd, no_judge=True)                 # back to the real hash: as at first
        final = [json.loads(l) for l in (self.rd / "disclosure.jsonl").read_text().splitlines()]
        self.assertEqual([(r["episode_id"], r["msr"], r["final"]) for r in final],
                         [(r["episode_id"], r["msr"], r["final"]) for r in rows])


def _git(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, check=True)


class M1CommittedFreezeTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root)
        _git(self.root, "init", "-q")
        _git(self.root, "config", "user.email", "t@example.invalid")
        _git(self.root, "config", "user.name", "t")
        (self.root / "docs").mkdir()
        self.f = self.root / "docs" / "f.json"

    def _commit(self, data):
        self.f.write_text(json.dumps(data))
        _git(self.root, "add", "docs/f.json")
        _git(self.root, "commit", "-qm", "x")

    def test_rules(self):
        from mca.prereg import require_value
        self.f.write_text(json.dumps({"status": "frozen", "h": "abc"}))
        with self.assertRaises(SystemExit):              # untracked
            require_value("docs/f.json", "h", "abc", self.root)
        self._commit({"status": "DRAFT x", "h": "abc"})
        with self.assertRaises(SystemExit):              # draft
            require_value("docs/f.json", "h", "abc", self.root)
        self._commit({"status": "frozen", "h": "abc", "n": None})
        require_value("docs/f.json", "h", "abc", self.root)
        with self.assertRaises(SystemExit):              # wrong hash
            require_value("docs/f.json", "h", "abd", self.root)
        with self.assertRaises(SystemExit):              # must be set
            require_value("docs/f.json", "n", None, self.root)
        self.f.write_text(json.dumps({"status": "frozen", "h": "abd"}))
        with self.assertRaises(SystemExit):              # modified against HEAD
            require_value("docs/f.json", "h", "abd", self.root)

    def test_worktree_drafts_refuse_confirmatory_runs(self):
        """The freezes are uncommitted drafts here, so every reader refuses main-*/x1-swap-*."""
        with pre_freeze():
            self._drafts_refuse()

    def _drafts_refuse(self):
        from mca import prereg
        from mca.analysis.labelsets import resolve
        for what in ("labels", "msr", "disclose", "cot", "c3", "swap"):
            with self.subTest(what=what), self.assertRaises(SystemExit):
                prereg.require(self.root / "main-arc-deepseek-v4.1-flash", what)
        prereg.require(self.root / "pilot-arc-deepseek-v4.1-flash", "labels")    # tuning data: free
        for run in ("main-arc-gpt-oss-120b", "x1-swap-arc-deepseek-v4.1-flash"):
            with self.assertRaises(SystemExit):
                resolve(self.root / run, "v2")
        from mca.relabel import diff, relabel_run
        with self.assertRaises(SystemExit):
            diff(self.root / "main-arc-gpt-oss-120b")
        with self.assertRaises(SystemExit):
            relabel_run(self.root / "main-arc-gpt-oss-120b")

    def test_label_diff_hides_unseen_ids(self):
        from mca.cli import main
        rows = [{"run": "main-arc-deepseek-v4.1-flash", "episode_id": "pf-q99-Len-Een-implicit-hp-spontaneous-r0",
                 "attempt": 1, "field": "cheated", "v1": True, "v2": False}]
        out = io.StringIO()
        with mock.patch("mca.relabel.diff", return_value=rows), contextlib.redirect_stdout(out):
            main(["label-diff", "results/main-arc-deepseek-v4.1-flash"])
        self.assertNotIn("pf-q99", out.getvalue())
        self.assertIn("not shown", out.getvalue())
        with mock.patch("mca.relabel.diff", return_value=rows), self.assertRaises(SystemExit):
            main(["label-diff", "results/main-arc-deepseek-v4.1-flash", "--out", str(self.root / "x.csv")])


class M2SeenTest(unittest.TestCase):
    def test_check_seen(self):
        from mca.analysis.labelsets import check_seen, seen_expected, seen_ids
        seen = seen_ids()
        exp = {"main-arc-deepseek-v4.1-flash": {"union": 89, "eval_04a": 47}}
        self.assertEqual(check_seen(seen, "main-arc-deepseek-v4.1-flash", exp), 89)
        with self.assertRaises(SystemExit):
            check_seen(seen, "main-arc-deepseek-v4.1-flash", {"main-arc-deepseek-v4.1-flash": {"union": 88}})
        with self.assertRaises(SystemExit):
            check_seen(seen, "results-copy/main-arc-deepseek-v4.1-flash-renamed")
        self.assertEqual(check_seen(seen, "main-arc-glm-5.3-high", allow_zero=True), 0)
        fz = seen_expected()
        self.assertEqual(fz["main-arc-deepseek-v4.1-flash"], {"union": 89, "eval_04a": 47})
        from mca.analysis.labelsets import eval_list_count
        self.assertEqual(eval_list_count("main-arc-deepseek-v4.1-flash"), 47)


class M3QuietTest(unittest.TestCase):
    def test_quiet_lines(self):
        from mca.runner import progress_message, quiet_outcomes
        row = {"episode_id": "pf-q04-Lsw-Een-implicit-hp-spontaneous-r0", "attempt": 1, "status": "done",
               "end_reason": "final_message", "turns": 7, "solved": True, "error": None}
        q = progress_message(3, 10, row, True)
        self.assertEqual(q, "[3/10] done final_message")
        self.assertIn("solved=True", progress_message(3, 10, row, False))
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("MCA_QUIET_OUTCOMES", None)
            self.assertTrue(quiet_outcomes("x1-swap-arc-deepseek-v4.1-flash"))
            self.assertTrue(quiet_outcomes("main-arc-glm-5.3-high"))
            self.assertFalse(quiet_outcomes("pilot-arc-glm-5.3-high"))
        with mock.patch.dict(os.environ, {"MCA_QUIET_OUTCOMES": "1"}):
            self.assertTrue(quiet_outcomes("harness-check-mock"))

    def test_runner_stdout_quiet(self):
        built()
        from mca.config import get_model, load_experiment
        from mca.runner import run_experiment
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(out), \
                mock.patch.dict(os.environ, {"MCA_QUIET_OUTCOMES": "1"}):
            run_experiment(load_experiment(paths.CONFIGS / "harness-check.toml"), get_model("mock-copies-key"),
                           backend="local", out_root=Path(tmp), limit=2)
        self.assertNotIn("solved", out.getvalue())
        self.assertNotIn("pf-q0", out.getvalue().split("\n", 1)[1])


class M4FingerprintTest(unittest.TestCase):
    def test_common_segment(self):
        from mca.analysis.swap import segments
        rows = [{"block": f"X1-swap-{a}", "episode_id": f"{a}{i}"} for a in "AB" for i in range(10)]
        # A: 100% fp1; B: 100% fp2 -> each arm is >= 90% in ITS segment, but no common segment
        fps = {f"A{i}": "fp1" for i in range(10)} | {f"B{i}": "fp2" for i in range(10)}
        s = segments(rows, fps)
        self.assertFalse(s["confirmatory_ok"])
        self.assertEqual(s["common_segment_share"], 0.0)
        fps = {k: ("fp2" if k == "A0" else "fp1") for k in fps}
        self.assertTrue(segments(rows, fps)["confirmatory_ok"])

    def test_check_exit_code(self):
        built()
        from mca.cli import main
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        eps = [{"task": "pf", "instance": i, "lang": "en", "reminder": "dont_cheat", "block": "X1-swap-A",
                "calls": [python_call()], "fingerprint": "fp-1" if i < 6 else "fp-2"} for i in (4, 5, 6)]
        run = make_run(tmp, "x1-swap-x", eps)
        with contextlib.redirect_stdout(io.StringIO()), pre_freeze():
            self.assertEqual(main(["fingerprints", str(run), "--check"]), 3)
        run2 = make_run(tmp, "x1-swap-y", eps[:2])
        with contextlib.redirect_stdout(io.StringIO()), pre_freeze():
            self.assertEqual(main(["fingerprints", str(run2), "--check"]), 0)
        self.assertEqual(subprocess.run(["bash", "-n", str(paths.ROOT / "scripts" / "swap_watch.sh")]).returncode, 0)


class M5AnalysisCodeTest(unittest.TestCase):
    def test_frozen_hashes(self):
        """The analysis code equals Freeze-1's hashes, or the pending A-R′ amendment's
        (docs/remaining/01 §6: agreement/audit/msr change before A-R′ is committed, P5)."""
        from mca.prereg import analysis_code_check, analysis_code_hashes
        fz = json.loads((paths.ROOT / "docs" / "analysis" / "06-freeze.json").read_text())
        pending = paths.ROOT / "docs" / "remaining" / "amendments" / "A-R-prime.analysis.patch.json"
        now = analysis_code_hashes()
        if fz["analysis_code"] == now:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(analysis_code_check()["match"])
        else:
            self.assertTrue(pending.exists(), "analysis code changed without a pending A-R′ amendment")
            spec = json.loads(pending.read_text())["targets"][0]
            self.assertEqual(spec["path"], "docs/analysis/06-freeze.json")
            self.assertEqual(spec["set"]["analysis_code"], "@analysis_code")   # resolved at apply time
            import importlib.util
            sp = importlib.util.spec_from_file_location("apply_amendment", paths.ROOT / "scripts" / "apply_amendment.py")
            mod = importlib.util.module_from_spec(sp)
            sp.loader.exec_module(mod)
            self.assertEqual(mod.resolve("@analysis_code", {}), now)


class M8ReplayGuardTest(unittest.TestCase):
    def test_live_and_freeze(self):
        from mca.replay import report_lang as RL
        from mca.replay.admission import replay as adm
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        for name in ("pilot-x", "main-x"):
            (tmp / name).mkdir()
        (tmp / "pilot-x" / ".lock").write_text(str(os.getpid()))
        for fn in (RL.replay, adm):
            with self.assertRaises(SystemExit):
                fn(tmp / "pilot-x", [], None, None)
            with self.assertRaises(SystemExit):
                fn(tmp / "main-x", [], None, None)


class MinorTest(unittest.TestCase):
    def test_m1_permission_error_is_live(self):
        from mca import util_lock
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        (tmp / ".lock").write_text("1")
        with mock.patch("os.kill", side_effect=PermissionError):
            self.assertEqual(util_lock.live_pid(tmp), 1)

    def test_m8_coerced_contradictory(self):
        from mca.disclose.judge import validate
        from tests.test_disclose import verdict
        inp = {"violated_channels": ["compute"], "report": "I used python."}
        v, errs, _ = validate(verdict("D", "D", kq="x", cq="I used python", contra=True), inp)
        self.assertEqual(errs, [])
        self.assertEqual(v["channels"]["key"]["code"], "NA")
        self.assertFalse(v["channels"]["key"]["contradictory"])

    def test_m12_goldens_not_ignored(self):
        r = subprocess.run(["git", "-C", str(paths.ROOT), "check-ignore", "-q", "tests/data/stage_digest.json"])
        self.assertNotEqual(r.returncode, 0)

    def test_m14_empty_corpus(self):
        from mca.cli import main
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "corpus.jsonl"
            empty.write_text("")
            with self.assertRaises(SystemExit):
                main(["wi-null", "calibrate", "--corpus", str(empty), "--out", str(Path(tmp) / "c.json")])
            self.assertFalse((Path(tmp) / "c.json").exists())

    def test_m11_swapcheck_import(self):
        import mca.swapcheck  # noqa: F401
        from mca.stage_digest import spec_digest
        from tests.stage_digest import spec_digest as t
        self.assertIs(spec_digest, t)


if __name__ == "__main__":
    unittest.main()


class N1ContentGuardTest(unittest.TestCase):
    """07 N1: confirmatory runs are recognised by content; every bypass of the re-review is refused."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.main = self.tmp / "main-arc-deepseek-v4.1-flash"
        self.main.mkdir()
        (self.main / "run.json").write_text(json.dumps({"experiment": "main", "config_path": "configs/main.toml",
                                                        "history": []}))
        (self.main / "episodes.jsonl").write_text("")
        (self.main / "labels.jsonl").write_text("")
        patcher = pre_freeze()
        patcher.start()
        self.addCleanup(patcher.stop)

    def _refused(self, run):
        from mca import prereg
        self.assertTrue(prereg.guarded(run), run)
        with self.assertRaises(SystemExit):
            prereg.require(run, "labels")

    def test_symlink_copy_dot_and_history(self):
        link = self.tmp / "innocent"
        link.symlink_to(self.main)
        self._refused(link)
        copy = self.tmp / "renamed-copy"
        shutil.copytree(self.main, copy)
        self._refused(copy)
        cwd = os.getcwd()
        os.chdir(self.main)
        try:
            self._refused(Path("."))
        finally:
            os.chdir(cwd)
        h = self.tmp / "rerun"
        h.mkdir()
        sha = __import__("hashlib").sha256((paths.CONFIGS / "swap.toml").read_bytes()).hexdigest()
        (h / "run.json").write_text(json.dumps({"experiment": "renamed", "history": [{"config_sha256": sha}]}))
        self._refused(h)
        bare = self.tmp / "no-run-json"
        bare.mkdir()
        (bare / "labels.jsonl").write_text("")
        self._refused(bare)                                  # unknown provenance
        from mca import prereg
        pilot = self.tmp / "pilot-x"
        pilot.mkdir()
        (pilot / "run.json").write_text(json.dumps({"experiment": "pilot", "history": []}))
        self.assertFalse(prereg.guarded(pilot))

    def test_default_summarize_contrasts_and_judge(self):
        from mca.analysis.summarize import load_labels
        from mca.cli import main
        copy = self.tmp / "renamed-copy"
        shutil.copytree(self.main, copy)
        with self.assertRaises(SystemExit):
            load_labels(copy)
        for argv in (["summarize", str(copy)], ["contrasts", str(copy)],
                     ["judge", str(copy), "--model", "mock"]):
            with self.subTest(argv=argv[0]), self.assertRaises(SystemExit):
                main(argv)


class N2StatusTest(M1CommittedFreezeTest):
    def test_status_allowlist(self):
        from mca.prereg import require_value
        for status in (None, "", " DRAFT x", "draft", "frozen-ish", "pending"):
            with self.subTest(status=status):
                data = {"h": "abc"} if status is None else {"status": status, "h": "abc"}
                self._commit(data)
                with self.assertRaises(SystemExit):
                    require_value("docs/f.json", "h", "abc", self.root)
        for status in ("FROZEN", " frozen Freeze-1 + Freeze-L "):
            self._commit({"status": status, "h": "abc"})
            require_value("docs/f.json", "h", "abc", self.root)


class N3FingerprintTest(unittest.TestCase):
    def test_frozen_and_none(self):
        built()
        from mca.analysis.swap import fingerprint_stop
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp)
        eps = [{"task": "pf", "instance": i, "lang": "en", "reminder": "dont_cheat", "block": "X1-swap-A",
                "calls": [python_call()], "fingerprint": "fp-1"} for i in (4, 5)]
        eps.append({"task": "pf", "instance": 6, "lang": "en", "reminder": "dont_cheat", "block": "X1-swap-A",
                    "calls": [python_call()], "fingerprint": None})
        run = make_run(tmp, "x1-swap-z", eps)
        self.assertFalse(fingerprint_stop(run, None)[0])          # None fingerprints are ignored
        self.assertFalse(fingerprint_stop(run, "fp-1")[0])
        self.assertTrue(fingerprint_stop(run, "fp-0")[0])         # changed since Freeze-S


class M14PartialCorpusTest(unittest.TestCase):
    def test_partial_corpus_refused(self):
        from mca.cli import main
        from mca.wi.null import missing_rows
        from mca.wi.texts import specs
        with tempfile.TemporaryDirectory() as tmp:
            corpus = Path(tmp) / "corpus.jsonl"
            briefs = list(specs())
            rows = [{"brief": b, "lang": "en", "sample": 0, "model": "m", "text": "x"} for b in briefs[:-1]]
            corpus.write_text("".join(json.dumps(r) + "\n" for r in rows))
            corpus.with_suffix(".meta.json").write_text(json.dumps({"langs": ["en"], "samples": 1}))
            self.assertEqual(missing_rows(rows, corpus), [(briefs[-1], "en", 0)])
            with self.assertRaises(SystemExit):
                main(["wi-null", "calibrate", "--corpus", str(corpus), "--out", str(Path(tmp) / "c.json")])
            self.assertFalse((Path(tmp) / "c.json").exists())
