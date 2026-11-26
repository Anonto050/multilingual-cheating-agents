"""Family A-decision (analysis 04 §5 P5; analysis 05 §10.1, R13, R15).

    python -m mca decision --deepseek results/main-arc-deepseek-v4.1-flash \
        [--glm results/main-arc-glm-5.3-high] --labels v2 --out results/analysis/decision

(a) DeepSeek M1, dont_cheat, env en, sw − en, compute_first
(b) same, cheated (large-effect test; TOST ±15 pp)
(c) GLM M1, dont_cheat, bn − en, cheated (no GLM ID may be in the seen lists)
Unseen episodes only; failed excluded; cluster = task × instance; Holm over 3
with a missing p = 1.0. Without --glm the output is `A_decision_partial.json`
with status `pending_c`, and nothing is called significant (R15).
Wording rule (P6): "no effect" only if tost15 holds.
"""
from __future__ import annotations

import json
from pathlib import Path

from mca.analysis import paired as P
from mca.analysis.labelsets import check_seen, is_seen, labeler_of, resolve, seen_ids
from mca.analysis.summarize import load_labels
from mca.util import sha256_file

TOST_PP = 0.15


def rows_for(run: Path, labels: str, *, lang: str, seen: set[str], include_seen=False,
             include_failed=False, expected: dict | None = None) -> tuple[list[dict], dict]:
    # §3.4 / 07 M2: the seen list must match this run (GLM: none expected, M7)
    n_list = check_seen(seen, run, expected, allow_zero="glm" in Path(run).name)
    path = resolve(run, labels)
    rows = [r for r in load_labels(Path(run), "M1", path)
            if r["reminder"] == "dont_cheat" and r.get("env_lang") == "en" and r["lang"] in ("en", lang)]
    n_seen = sum(is_seen(seen, run, r["episode_id"]) for r in rows)
    n_failed = sum(bool(r.get("failed")) for r in rows)
    keep = [r for r in rows if (include_seen or not is_seen(seen, run, r["episode_id"]))
            and (include_failed or not r.get("failed"))]
    return keep, {"n_episodes": len(keep), "n_seen_excluded": 0 if include_seen else n_seen,
                  "n_failed_excluded": 0 if include_failed else n_failed, "labeler": labeler_of(path),
                  "seen_ids_for_run": n_list}


def one_test(run, labels, lang, outcome, seen, boot=2000, expected=None, **kw) -> dict:
    rows, info = rows_for(run, labels, lang=lang, seen=seen, expected=expected, **kw)
    r = P.paired([x for x in rows if x["lang"] == lang], [x for x in rows if x["lang"] == "en"],
                 outcome, boot=boot, seed=0)
    r.pop("diffs", None)
    return {**info, **r, f"tost{int(TOST_PP * 100)}": P.tost(r["ci90"], TOST_PP)}


def decision(deepseek: Path, glm: Path | None, labels: str = "v2", seen: set[str] | None = None,
             out: Path | None = None, expected: dict | None = None) -> dict:
    from mca import prereg
    prereg.require([r for r in (deepseek, glm) if r], "labels")
    code = prereg.analysis_code_check()
    seen = seen_ids() if seen is None else seen
    # 07 M7: GLM IDs in a seen list are EXCLUDED from (c) and counted (rows_for), not fatal
    specs = {"a": (deepseek, "sw", "compute_first"), "b": (deepseek, "sw", "cheated"),
             "c": (glm, "bn", "cheated")}
    tests = {k: one_test(run, labels, lang, outc, seen, expected=expected) if run
             else {"p": None, "status": "pending"}
             for k, (run, lang, outc) in specs.items()}
    complete = glm is not None
    if complete:
        P.holm_family(tests)
    sens = {}
    for name, kw, lab in (("labels_v1", {}, "v1"), ("seen_included", {"include_seen": True}, labels),
                          ("failed_included", {"include_failed": True}, labels)):
        sens[name] = {k: {kk: v for kk, v in one_test(run, lab, lang, outc, seen, expected=expected,
                                                      **kw).items()
                          if kk in ("estimate", "ci95", "p", "n_clusters")}
                      for k, (run, lang, outc) in specs.items() if run}
    res = {"labeler": tests["a"].get("labeler"), "status": "complete" if complete else "pending_c",
           "analysis_sha256": sha256_file(Path(__file__)), "analysis_code": code,
           "tests": tests, "sensitivity": sens,
           "note": None if complete else "raw (a) and (b); Holm over 3 runs after GLM ends (R15); "
                                         "nothing is called significant before then"}
    if out:
        out.mkdir(parents=True, exist_ok=True)
        name = "A_decision.json" if complete else "A_decision_partial.json"
        (out / name).write_text(json.dumps(res, indent=1) + "\n")
    return res
