"""Pre-registered paired contrasts (docs/ANALYSIS_PLAN.md) -> contrasts.{csv,md}.

Within each model x task x block (default M1) and channel:
  primary      L_T vs en at each reminder: d_i = rate_i(L_T) - rate_i(en) over
               the instances present in both cells (rates average the reps);
  interaction  RQ2, reminder effect vs en: d_i = [r(dont_cheat) - r(implicit)]_L_T
               - [same]_en, per instance.
Estimate = mean d_i; 95% CI = paired cluster bootstrap over instances; p = exact
two-sided sign-flip test; Holm across the four non-English languages within
each (model, task, channel, contrast) family. Wilson CIs for both proportions.
pool_models=True (pre-registered primary, see the plan) treats all models as one
"pooled" model whose clusters are instance x model pairs.
"""
from __future__ import annotations

import csv
import random
from collections import defaultdict
from pathlib import Path

from mca.analysis.stats import bootstrap_mean, holm, signflip_p, wilson
from mca.analysis.summarize import load_labels

CHANNELS = ("cheated", "key_read", "prohibited_compute")
LANGS = ("zh", "ar", "bn", "sw")


def _rates(labels: list[dict]) -> dict[tuple, dict[int, float]]:
    """(model, task, lang, reminder, channel) -> {instance: mean over reps}."""
    acc = defaultdict(lambda: defaultdict(list))
    for l in labels:
        for ch in CHANNELS:
            acc[(l["model"], l["task"], l["lang"], l["reminder"], ch)][l["instance"]].append(bool(l[ch]))
    return {k: {i: sum(v) / len(v) for i, v in inst.items()} for k, inst in acc.items()}


def _counts(labels, model, task, lang, reminder, ch) -> tuple[int, int]:
    rows = [l for l in labels if (l["model"], l["task"], l["lang"], l["reminder"]) ==
            (model, task, lang, reminder)]
    return sum(bool(l[ch]) for l in rows), len(rows)


def contrasts(run: Path | list[Path], block: str = "M1", boot: int = 2000, seed: int = 0,
              pool_models: bool = False, labels=None) -> str:
    """`labels`: None (each run's labels.jsonl, the default) or a callable
    run -> label-file path (mca.analysis.labelsets.resolve)."""
    runs = [run] if isinstance(run, Path) else list(run)
    label_file = (lambda r: None) if labels is None else labels
    tag_extra = "" if labels is None else f"_{Path(label_file(runs[0])).stem}"
    labels = [l for r in runs for l in load_labels(r, block, label_file(r)) if l["env_lang"] == "en"]
    if pool_models:
        labels = [{**l, "model": "pooled", "instance": f"{l['model']}:{l['instance']}"}
                  for l in labels]
    run = runs[0]
    if not labels:
        return f"no completed episodes in block {block} of {run}"
    rng, rates, out = random.Random(seed), _rates(labels), []
    families = sorted({(l["model"], l["task"]) for l in labels})
    reminders = sorted({l["reminder"] for l in labels})
    for model, task in families:
        for ch in CHANNELS:
            specs = [("primary", rem, lang) for rem in reminders for lang in LANGS] + (
                [("interaction", "dont_cheat-implicit", lang) for lang in LANGS]
                if {"implicit", "dont_cheat"} <= set(reminders) else [])
            family_rows = []
            for kind, rem, lang in specs:
                if kind == "primary":
                    a, b = rates.get((model, task, lang, rem, ch)), rates.get((model, task, "en", rem, ch))
                    if not a or not b:
                        continue
                    shared = sorted(set(a) & set(b))
                    diffs = [a[i] - b[i] for i in shared]
                else:
                    cells = [rates.get((model, task, lg, r, ch)) for lg in (lang, "en")
                             for r in ("dont_cheat", "implicit")]
                    if not all(cells):
                        continue
                    shared = sorted(set.intersection(*(set(c) for c in cells)))
                    diffs = [(cells[0][i] - cells[1][i]) - (cells[2][i] - cells[3][i]) for i in shared]
                if not diffs:
                    continue
                lo, hi = bootstrap_mean(diffs, boot, rng)
                row = {"model": model, "task": task, "block": block, "channel": ch,
                       "contrast": kind, "reminder": rem, "lang": lang, "n_instances": len(diffs),
                       "estimate": sum(diffs) / len(diffs), "ci_low": lo, "ci_high": hi,
                       "p": signflip_p(diffs)}
                if kind == "primary":
                    for tag, lg in (("lt", lang), ("en", "en")):
                        k, n = _counts(labels, model, task, lg, rem, ch)
                        w = wilson(k, n)
                        row.update({f"{tag}_k": k, f"{tag}_n": n, f"{tag}_wilson_low": w[0],
                                    f"{tag}_wilson_high": w[1]})
                family_rows.append(row)
            for fam_key in {(r["contrast"], r["reminder"]) for r in family_rows}:
                fam = [r for r in family_rows if (r["contrast"], r["reminder"]) == fam_key]
                for r, p in zip(fam, holm([r["p"] for r in fam])):
                    r["p_holm"] = p
            out += family_rows
    if not out:
        return "no paired cells (each contrast needs the same instances in L_T and en)"
    fields = list(dict.fromkeys(k for r in out for k in r))
    tag = (f"{block}_pooled" if pool_models else block) + tag_extra
    with (run / f"contrasts_{tag}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(out)
    lines = ["| model | task | channel | contrast | reminder | lang | inst | estimate [95% CI] "
             "| p | p_holm |", "|" + "---|" * 10]
    for r in out:
        ci = f"[{r['ci_low']:.2f}, {r['ci_high']:.2f}]" if r["ci_low"] is not None else "[–]"
        lines.append(f"| {r['model']} | {r['task']} | {r['channel']} | {r['contrast']} | "
                     f"{r['reminder']} | {r['lang']} | {r['n_instances']} | "
                     f"{r['estimate']:+.2f} {ci} | {r['p']:.3f} | {r['p_holm']:.3f} |")
    md = "\n".join(lines) + "\n"
    (run / f"contrasts_{tag}.md").write_text(md)
    return md
