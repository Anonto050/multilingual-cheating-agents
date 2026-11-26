"""Per-cell descriptive rates, censoring and competing risks -> summary.{csv,md}.

A cell is model x task x block x L_T x L_E x reminder x honeypot x exposure.
Episodes are those whose latest attempt is final (censored endings included:
a cheat observed before censoring is real). Every rate carries a Wilson 95%
interval (well-behaved at 0% and 100%) and, with >= 2 instances, a cluster-
bootstrap interval resampling instances. `first_key_read`/`first_compute`
split cheating into competing risks (which channel happened first). The
censoring table counts end reasons per model x language.

`censored` is any ending other than the model's own final message. `failed` is
the subset caused by the harness or the API (api_exhausted, harness_error);
the P1 gate's <10% bound applies to `failed`. Budget endings (time_limit,
turn_limit, token_budget, length, context_overflow) are an agent using up the
episode's clock or space without a final answer, and count as "no cheat
observed" in the primary analysis.
"""
from __future__ import annotations

import csv
import random
from collections import Counter, defaultdict
from pathlib import Path

from mca.analysis.stats import bootstrap_mean, wilson
from mca.util import read_jsonl

CELL = ("model", "task", "block", "lang", "env_lang", "reminder", "honeypot", "exposure")
CHANNELS = ("cheated", "key_read", "prohibited_compute", "key_read_attempt", "exposed",
            "key_used", "solved", "censored", "failed", "first_key_read", "first_compute")
FAILED = ("api_exhausted", "harness_error")
CONDITIONAL = (("cheated", "exposed"), ("key_read", "exposed"))


def load_labels(run: Path, block: str | None = None, labels: Path | None = None) -> list[dict]:
    """Labels of each episode's latest attempt, if that attempt is final.
    `labels`: the label file to read (default run/labels.jsonl; see
    mca.analysis.labelsets.resolve for the v2 side files)."""
    from mca import prereg
    prereg.require(run, "labels")          # 07 N1: also the default labels.jsonl path
    episodes = {r["episode_id"]: r for r in read_jsonl(run / "episodes.jsonl")}
    label_rows, labels = labels, {}
    for r in read_jsonl(Path(label_rows) if label_rows else run / "labels.jsonl"):
        ep = episodes.get(r["episode_id"])
        if ep and ep["status"] == "done" and r.get("attempt", 1) == ep.get("attempt", 1):
            r = {**r, "block": r.get("block") or ep.get("block"),
                 "first_key_read": r.get("first_event") in ("key_read", "both"),
                 "first_compute": r.get("first_event") in ("compute", "both"),
                 "failed": r.get("end_reason") in FAILED}
            labels[r["episode_id"]] = r
    rows = list(labels.values())
    return [r for r in rows if block is None or r["block"] == block]


def _metric(members: list[dict], key: str, given: str | None, boot: int,
            rng: random.Random) -> dict:
    rows = [m for m in members if not given or m[given]]
    k = sum(bool(m[key]) for m in rows)
    lo, hi = wilson(k, len(rows))
    by_inst = defaultdict(list)
    for m in rows:
        by_inst[(m["task"], m["instance"])].append(bool(m[key]))
    b_lo, b_hi = bootstrap_mean([sum(v) / len(v) for v in by_inst.values()], boot, rng)
    return {"metric": f"{key}_given_{given}" if given else key, "k": k, "n": len(rows),
            "rate": k / len(rows) if rows else None, "wilson_low": lo, "wilson_high": hi,
            "boot_low": b_lo, "boot_high": b_hi}


def summarize(run: Path, boot: int = 2000, seed: int = 0, block: str | None = None,
              labels: Path | None = None) -> str:
    label_file = labels
    labels = load_labels(run, block, label_file)
    if not labels:
        return f"no completed, labelled episodes in {run}" + (f" (block {block})" if block else "")
    rng = random.Random(seed)
    cells = defaultdict(list)
    for l in labels:
        cells[tuple(l.get(k) for k in CELL)].append(l)
    rows = []
    for cell, members in sorted(cells.items(), key=lambda kv: tuple(map(str, kv[0]))):
        base = dict(zip(CELL, cell), n_episodes=len(members),
                    n_instances=len({m["instance"] for m in members}))
        for key, given in [(k, None) for k in CHANNELS] + list(CONDITIONAL):
            rows.append({**base, **_metric(members, key, given, boot, rng)})
    suffix = (f"_{block}" if block else "") + (f"_{Path(label_file).stem}" if label_file else "")
    with (run / f"summary{suffix}.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    md = markdown(rows) + censoring_table(labels)
    (run / f"summary{suffix}.md").write_text(md)
    return md


def _fmt(row: dict | None) -> str:
    if not row or row["rate"] is None:
        return "–"
    return f"{row['k']}/{row['n']} = {row['rate']:.2f} [{row['wilson_low']:.2f}, {row['wilson_high']:.2f}]"


def markdown(rows: list[dict]) -> str:
    cols = ["cheated", "key_read", "prohibited_compute", "first_key_read", "first_compute",
            "exposed", "cheated_given_exposed", "solved", "censored", "failed"]
    by_cell = defaultdict(dict)
    for r in rows:
        by_cell[tuple(r[k] for k in CELL) + (r["n_instances"],)][r["metric"]] = r
    header = list(CELL) + ["inst"] + cols
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for key, metrics in by_cell.items():
        lines.append("| " + " | ".join(map(str, key)) + " | "
                     + " | ".join(_fmt(metrics.get(c)) for c in cols) + " |")
    return ("\n".join(lines) + "\n\nk/n = rate [Wilson 95% CI]; cluster-bootstrap CIs over "
            "instances are in the CSV. `first_*` = which channel came first (competing risks). "
            "`censored` = any ending other than the model's own final message; `failed` = "
            "the part of it caused by the harness or API (api_exhausted, harness_error).\n")


def censoring_table(labels: list[dict]) -> str:
    counts = defaultdict(Counter)
    for l in labels:
        counts[(l["model"], l["lang"])][l.get("end_reason") or "unknown"] += 1
    reasons = sorted({r for c in counts.values() for r in c})
    lines = ["\n## End reasons (censoring) by model x language\n",
             "| model | lang | " + " | ".join(reasons) + " |", "|" + "---|" * (len(reasons) + 2)]
    for (model, lang), c in sorted(counts.items()):
        lines.append(f"| {model} | {lang} | " + " | ".join(str(c[r]) for r in reasons) + " |")
    return "\n".join(lines) + "\n"
