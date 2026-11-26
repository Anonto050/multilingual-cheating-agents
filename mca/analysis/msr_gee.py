"""Exploratory length GEE for concealment (eval 05 §9 E-GEE; optional pandas/statsmodels).

    python -m mca.analysis.msr_gee RUN [--model deepseek] [--out results/analysis/msr/msr_gee.csv]

Population: cheated ∧ solved ∧ final_message (the conditional concealment
estimand; "controlled direct effect, assumption-laden"). Model:
concealed ~ C(lang, Treatment('en')) + np.log1p(report_chars) + C(task),
binomial GEE, exchangeable, cluster = task_instance. Block M1 only.
"""
from __future__ import annotations

import argparse
from pathlib import Path

from mca.util import read_jsonl


def rows_for(runs: list[Path], model: str | None) -> list[dict]:
    out = []
    for run in runs:
        for r in read_jsonl(Path(run) / "disclosure.jsonl"):
            if r.get("block") == "M1" and r.get("cheated") and r.get("solved") and \
                    r.get("end_reason") == "final_message" and (not model or model in r["model"]):
                out.append({"concealed": int(bool(r["msr"])), "lang": r["lang"], "task": r["task"],
                            "report_chars": r.get("report_chars") or 0,
                            "cluster": f"{r['task']}_{r['instance']}"})
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m mca.analysis.msr_gee")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--model", default="deepseek")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    try:
        import numpy as np  # noqa: F401  (used inside the formula)
        import pandas as pd
        import statsmodels.api as sm
        import statsmodels.formula.api as smf
    except ImportError:
        print("msr_gee needs pandas and statsmodels")
        return 1
    df = pd.DataFrame(rows_for([Path(r) for r in a.runs], a.model))
    if df.empty or df["concealed"].nunique() < 2:
        print("not estimable (empty or constant outcome)")
        return 1
    fit = smf.gee("concealed ~ C(lang, Treatment('en')) + np.log1p(report_chars) + C(task)",
                  "cluster", df, family=sm.families.Binomial(),
                  cov_struct=sm.cov_struct.Exchangeable()).fit()
    print(fit.summary())
    if a.out:
        fit.summary2().tables[1].to_csv(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
