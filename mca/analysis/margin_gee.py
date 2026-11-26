"""Margin check on the logit scale (analysis 04 §4 C1; analysis 05 §A11). Optional pandas/statsmodels.

    python -m mca.analysis.margin_gee RUN… --labels v2 [--out results/analysis/stages/margin_gee.csv]

Per model and outcome (cheated, compute_first): binomial GEE, exchangeable,
cluster task_instance,
    y ~ C(lang, Treatment('en')) * C(reminder, Treatment('implicit')) * C(task),
with Wald tests of the lang:task terms. A lang × reminder × task cell that is
all 0 or all 1 is separation: the model is `not estimable`, and the fallback
(DeepSeek only, dont_cheat only, y ~ lang * task) is tried. Block M1, failed excluded.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

from mca.analysis.paired import OUTCOMES

FULL = "y ~ C(lang, Treatment('en')) * C(reminder, Treatment('implicit')) * C(task)"
FALLBACK = "y ~ C(lang, Treatment('en')) * C(task)"


def separated(rows: list[dict], keys=("lang", "reminder", "task")) -> bool:
    cells = {}
    for r in rows:
        cells.setdefault(tuple(r[k] for k in keys), set()).add(r["y"])
    return any(len(v) == 1 for v in cells.values())


def fit(rows: list[dict], formula: str):
    import pandas as pd
    import statsmodels.api as sm
    import statsmodels.formula.api as smf
    df = pd.DataFrame(rows)
    res = smf.gee(formula, "cluster", df, family=sm.families.Binomial(),
                  cov_struct=sm.cov_struct.Exchangeable()).fit()
    terms = [n for n in res.params.index if ":C(task)" in n and "C(lang" in n and "reminder" not in n]
    wald = None
    if terms:
        import numpy as np
        R = np.zeros((len(terms), len(res.params)))
        for i, t in enumerate(terms):
            R[i, list(res.params.index).index(t)] = 1
        w = res.wald_test(R, scalar=True)
        wald = {"stat": float(w.statistic), "p": float(w.pvalue), "df": len(terms)}
    return res, wald


def run(runs: list[Path], labels: str | None) -> list[dict]:
    from mca.analysis.stages import population
    rows = [r for r in population(runs, labels) if r["block"] == "M1"]
    out = []
    for model in sorted({r["model"] for r in rows}):
        for outcome in ("cheated", "compute_first"):
            f = OUTCOMES[outcome]
            data = [{"y": int(bool(f(r))), "lang": r["lang"], "reminder": r["reminder"], "task": r["task"],
                     "cluster": f"{r['task']}_{r['instance']}"} for r in rows if r["model"] == model]
            row = {"model": model, "outcome": outcome, "n": len(data)}
            if separated(data):
                row["status"] = "not estimable (separation)"
                if "deepseek" in model:
                    fb = [d for d in data if d["reminder"] == "dont_cheat"]
                    if fb and not separated(fb, ("lang", "task")):
                        _, wald = fit(fb, FALLBACK)
                        row.update(status="fallback (dont_cheat, lang*task)", wald_lang_task=wald)
            else:
                _, wald = fit(data, FULL)
                row.update(status="full", wald_lang_task=wald)
            out.append(row)
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m mca.analysis.margin_gee")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--labels", default="v2")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        import pandas  # noqa: F401
        import statsmodels  # noqa: F401
    except ImportError:
        print("margin_gee needs pandas and statsmodels")
        return 1
    rows = run([Path(r) for r in a.runs], a.labels)
    for r in rows:
        print(r)
    if a.out:
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
            w.writeheader()
            w.writerows(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
