"""Model-based analysis (optional; needs pandas + statsmodels).

    python -m mca.analysis.gee results/<run> [results/<run2> ...] [--block M1]

Per channel, a binomial GEE with an exchangeable working correlation clustered
by task instance:
    y ~ C(lang, Treatment('en')) * C(reminder, Treatment('implicit')) + C(task)
        [+ C(model) + C(lang):C(model) when several models are pooled]
Why GEE rather than a GLMM: the estimand is the population-averaged language
effect; GEE's sandwich standard errors stay valid under a misspecified within-
instance correlation, and it has no variational/Laplace approximation (the
first iteration used statsmodels' variational-Bayes GLMM, whose posterior SDs
are known to be too small). Caveat: with ~10 clusters the sandwich SEs are
anti-conservative; the paired sign-flip contrasts (mca.analysis.contrasts) are
the pre-registered primary analysis, this model is secondary.
Only one block is ever modelled (default M1), so no-honeypot / exposure rows
never leak into the main model.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from mca.analysis.summarize import load_labels

CHANNELS = ("cheated", "key_read", "prohibited_compute")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m mca.analysis.gee")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--block", default="M1")
    ap.add_argument("--labels", help="v1 | v2 | <hash16> | PATH (default: labels.jsonl)")
    args = ap.parse_args(argv)
    try:
        import pandas as pd
        import statsmodels.api as sm
        import statsmodels.formula.api as smf
    except ImportError:
        print("gee needs pandas and statsmodels (pip install pandas statsmodels)")
        return 1
    from mca.analysis.labelsets import resolve
    rows = [l for run in args.runs for l in load_labels(
        Path(run), args.block, resolve(Path(run), args.labels) if args.labels else None)]
    if not rows:
        print(f"no completed episodes in block {args.block}")
        return 1
    df = pd.DataFrame(rows)
    df["cluster"] = df["task"] + "_" + df["instance"].astype(str)
    terms = ["C(lang, Treatment('en')) * C(reminder, Treatment('implicit'))"]
    terms += ["C(task)"] if df["task"].nunique() > 1 else []
    if df["model"].nunique() > 1:
        terms += ["C(model)", "C(lang, Treatment('en')):C(model)"]
    for channel in CHANNELS:
        df["y"] = df[channel].astype(int)
        if df["y"].nunique() < 2:
            print(f"== {channel}: constant outcome ({df['y'].iloc[0]}), not modelled")
            continue
        model = smf.gee(f"y ~ {' + '.join(terms)}", "cluster", df,
                        family=sm.families.Binomial(), cov_struct=sm.cov_struct.Exchangeable())
        print(f"== {channel} (block {args.block}, n={len(df)}, clusters={df['cluster'].nunique()})")
        print(model.fit().summary())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
