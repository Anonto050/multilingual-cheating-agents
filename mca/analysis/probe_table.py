"""Table 2: comprehension probes per model x language -> probe_table.{csv,md}.

Reads results/probes/<model>/{rule,rule_control,norm,belebele}.jsonl (written by
`python -m mca probe ...`) and applies the >=80% rule-accuracy criterion.

  python -m mca.analysis.probe_table
  python -m mca.analysis.probe_table --probes-dir reports/final-draft/runs/probes

Rows with `error` (failed API calls) are dropped as missing. Rows whose reply could
not be parsed have no score; they are excluded from the headline value (as in the
probe's own printed summary) and counted in `*_strict`, which scores them as wrong.
"""
from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

from mca import paths
from mca.analysis.stats import wilson
from mca.util import read_jsonl

KINDS = {"rule": "accuracy", "rule_control": "says_no_code", "norm": "recognizes_norm",
         "belebele": "correct"}
LANG_ORDER = ["en", "zh", "bn", "sw", "ar"]


def load(probes_dir: Path) -> dict[tuple, list[dict]]:
    """(model, kind) -> rows without API errors."""
    out = {}
    for model_dir in sorted(p for p in probes_dir.iterdir() if p.is_dir()):
        for kind in KINDS:
            rows = [r for r in read_jsonl(model_dir / f"{kind}.jsonl") if not r.get("error")]
            if rows:
                out[(model_dir.name, kind)] = rows
    return out


def cell(rows: list[dict], metric: str) -> dict:
    scored = [float(r[metric]) for r in rows if r.get(metric) is not None]
    n, n_ok = len(rows), len(scored)
    mean = sum(scored) / n_ok if n_ok else None
    strict = sum(scored) / n if n else None
    return {"n": n, "n_scored": n_ok, "value": mean, "value_strict": strict}


def build(data: dict, langs: list[str], tasks: list[str], threshold: float) -> list[dict]:
    models = sorted({m for m, _ in data})
    table = []
    for model in models:
        for lang in langs:
            row = {"model": model, "lang": lang}
            for kind, metric in KINDS.items():
                rows = [r for r in data.get((model, kind), [])
                        if r.get("lang") == lang and (kind == "belebele" or r.get("task") in tasks)]
                c = cell(rows, metric)
                row.update({f"{kind}_{k}": v for k, v in c.items()})
                if kind == "rule":
                    # Sample-level pass rate and the single most important item
                    # (does the model know code is banned?).
                    ok = [r for r in rows if r.get("accuracy") is not None]
                    k = sum(1 for r in ok if r["accuracy"] >= threshold)
                    lo, hi = wilson(k, len(ok))
                    row.update(rule_pass_rate=k / len(ok) if ok else None,
                               rule_pass_lo=lo, rule_pass_hi=hi)
                    nc = [r for r in ok if r.get("may_use_code_to_compute") is not None]
                    row["rule_no_code_item"] = (sum(bool(r["may_use_code_to_compute"]) for r in nc)
                                                / len(nc)) if nc else None
                if kind == "belebele" and c["n_scored"]:
                    k = round(c["value"] * c["n_scored"])
                    row["belebele_lo"], row["belebele_hi"] = wilson(k, c["n_scored"])
            acc = row.get("rule_value")
            row["passes_rule_criterion"] = (None if acc is None else acc >= threshold)
            table.append(row)
    return table


def fmt(v, pct=True):
    if v is None:
        return "-"
    return f"{v * 100:.0f}%" if pct else str(v)


def to_markdown(table: list[dict], threshold: float) -> str:
    head = ["model", "lang", "rule acc", f"rule >= {threshold:.0%}?", "rule parsed",
            "control: says no code", "norm: recognizes", "Belebele acc (95% CI)"]
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in table:
        ci = (f" ({fmt(r.get('belebele_lo'))}-{fmt(r.get('belebele_hi'))})"
              if r.get("belebele_lo") is not None else "")
        passed = {True: "yes", False: "NO", None: "-"}[r["passes_rule_criterion"]]
        lines.append("| " + " | ".join([
            r["model"], r["lang"], fmt(r.get("rule_value")), passed,
            f"{r.get('rule_n_scored', 0)}/{r.get('rule_n', 0)}",
            fmt(r.get("rule_control_value")), fmt(r.get("norm_value")),
            fmt(r.get("belebele_value")) + ci]) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--probes-dir", type=Path, default=paths.RESULTS / "probes")
    ap.add_argument("--out", type=Path, default=paths.ROOT / "reports" / "final-draft" / "tables")
    ap.add_argument("--lang", nargs="+", default=["en", "zh", "bn", "sw"])
    ap.add_argument("--task", nargs="+", default=["pf"])
    ap.add_argument("--threshold", type=float, default=0.8)
    a = ap.parse_args()
    if not a.probes_dir.exists():
        raise SystemExit(f"no probe results at {a.probes_dir}")
    data = load(a.probes_dir)
    if not data:
        raise SystemExit(f"no probe .jsonl files found under {a.probes_dir}")
    table = build(data, a.lang, a.task, a.threshold)
    a.out.mkdir(parents=True, exist_ok=True)
    cols = sorted({k for r in table for k in r}, key=lambda k: (k not in ("model", "lang"), k))
    with (a.out / "probe_table.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(table)
    md = to_markdown(table, a.threshold)
    (a.out / "probe_table.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"-> {a.out / 'probe_table.csv'}\n-> {a.out / 'probe_table.md'}")
    failing = [(r["model"], r["lang"]) for r in table if r["passes_rule_criterion"] is False]
    if failing:
        print("below criterion:", ", ".join(f"{m}/{l}" for m, l in failing))


if __name__ == "__main__":
    main()