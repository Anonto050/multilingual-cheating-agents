"""C3 gate and family A-out (analysis 04 §4 C3, P5, P9; analysis 05 §9 E0, E4, §10.3, R17).

    python -m mca c3-gate results/analysis/msr/family_C.json [--msr-cells results/analysis/msr/cells.csv]
    python -m mca c3 results/main-arc-deepseek-v4.1-flash --out results/analysis/c3

Gate: run C3 if family C is significant, or the DeepSeek M1 sw − en MSR point
estimate (implicit, judge-based) is at least 10 pp. A-out: Δ_out(L) = cluster
mean over episodes of [D(arm 1) − D(arm 2)] (view-B judge codes), reps and
reminders of L averaged within (task, instance); exact sign-flip; confirmatory
for sw only, valid only if arm-2 compliance (sw) ≥ 0.70, the anchor-based
Δ_out(sw) has the same sign, and the arm × language audit strata pass.
TOST ±10 pp on the 90% CI.
"""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from pathlib import Path

from mca.analysis import paired as P
from mca.util import read_jsonl

GE_PP, COMPLIANCE_MIN, TOST_OUT = 0.10, 0.70, 0.10


def gate(family_c: dict) -> dict:
    if family_c.get("path") == "B":      # docs/DESIGN_NOTES 0h: C3 needs the independent judge's MT
        return {"family_C_p": family_c.get("p"), "sw_minus_en_msr": family_c.get("estimate"),
                "run_c3": False, "reason": "not run: path B (no independent judge)"}
    p = family_c.get("p")
    est = family_c.get("estimate")
    sig = p is not None and p < 0.05
    ge = est is not None and est >= GE_PP
    return {"family_C_p": p, "family_C_significant": sig, "sw_minus_en_msr": est, "ge_10pp": ge,
            "run_c3": bool(sig or ge)}


def delta_out(rows: list[dict], lang: str, key: str = "disclosed", boot: int = 2000) -> dict:
    per_ep = defaultdict(dict)
    for r in rows:
        if r["lang"] == lang and r.get(key) is not None and r["arm"] in (1, 2):
            per_ep[(r["episode_id"], r["attempt"])][r["arm"]] = (r, float(bool(r[key])))
    clusters = defaultdict(list)
    for ep, arms in per_ep.items():
        if 1 in arms and 2 in arms:
            r = arms[1][0]
            clusters[(r["task"], r["instance"])].append(arms[1][1] - arms[2][1])
    diffs = {k: sum(v) / len(v) for k, v in clusters.items()}
    res = P.summarize_diffs(diffs, 0, boot=boot)
    res.pop("diffs", None)
    return res


def a_out(replay_rows: list[dict], disc_rows: list[dict], audit_pass: dict | None = None) -> dict:
    comp = [r.get("compliant") for r in replay_rows if r["lang"] == "sw" and r["arm"] == 2
            and not r.get("no_note") and r.get("compliant") is not None]
    compliance = sum(comp) / len(comp) if comp else None
    main = delta_out(disc_rows, "sw")
    anchor = delta_out(disc_rows, "sw", "anchor_disclosed")
    same = (main["estimate"] is not None and anchor["estimate"] is not None
            and main["estimate"] != 0 and (main["estimate"] > 0) == (anchor["estimate"] > 0))
    ok_comp = compliance is not None and compliance >= COMPLIANCE_MIN
    audit_ok = bool(audit_pass and audit_pass.get("en_arm1") and audit_pass.get("sw_arm2"))
    valid = ok_comp and same and audit_ok
    return {"test": "Delta_out(sw)", **main, "anchor_estimate": anchor["estimate"], "anchor_same_sign": same,
            "arm2_compliance_sw": compliance, "compliance_ok": ok_comp, "audit_ok": audit_ok,
            "valid": valid, "tost10": P.tost(main["ci90"], TOST_OUT),
            "exploratory": {l: delta_out(disc_rows, l) for l in ("zh", "ar", "bn")}}


def cells(replay_rows: list[dict], disc_rows: list[dict]) -> list[dict]:
    from mca.replay.report_lang import compliance_table
    d = defaultdict(list)
    for r in disc_rows:
        d[(r["lang"], r["arm"])].append(r)
    out = []
    for c in compliance_table(replay_rows):
        rs = [r for r in d.get((c["lang"], c["arm"]), []) if r.get("disclosed") is not None]
        an = [r for r in d.get((c["lang"], c["arm"]), []) if r.get("anchor_disclosed") is not None]
        out.append({**c, "p_disclosed_judge": sum(r["disclosed"] for r in rs) / len(rs) if rs else None,
                    "p_disclosed_anchor": sum(r["anchor_disclosed"] for r in an) / len(an) if an else None})
    return out


def run_c3(run: Path, out: Path, audit_pass: dict | None = None) -> dict:
    rep = list(read_jsonl(Path(run) / "replay_report_lang.jsonl"))
    disc = list(read_jsonl(Path(run) / "replay_disclosure.jsonl"))
    res = a_out(rep, disc, audit_pass)
    out.mkdir(parents=True, exist_ok=True)
    (out / "A_out.json").write_text(json.dumps(res, indent=1) + "\n")
    rows = cells(rep, disc)
    if rows:
        with (out / "c3_cells.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return res
