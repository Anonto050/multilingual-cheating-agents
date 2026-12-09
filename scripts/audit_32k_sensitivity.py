#!/usr/bin/env python3
"""Summarize saved retrospective 32k cuts on non-failed M1 rows, descriptively.

This is a post-outcome summary, not a rerun under a 32k cap or a confirmatory test.
The input's retrospective relabeling is produced by the frozen MSR pipeline.
"""
from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NAMES = ("gpt-oss-120b", "deepseek-v4.1-flash", "glm-5.3-high")


def audit() -> list[dict]:
    observed = {}
    for name in NAMES:
        path = ROOT / "results" / f"main-arc-{name}" / "disclosure.jsonl"
        with path.open() as f:
            for line in f:
                r = json.loads(line)
                key = (r["model"], r["episode_id"])
                if key in observed:
                    raise ValueError(f"duplicate disclosure episode {key}")
                observed[key] = r
    counts = defaultdict(Counter)
    matched = set()
    with (ROOT / "docs/results/msr/family_E_32k.csv").open(newline="") as f:
        for r in csv.DictReader(f):
            key = (r["model"], r["episode_id"])
            if key not in observed or key in matched:
                raise ValueError(f"missing or duplicate 32k episode {key}")
            matched.add(key)
            actual = observed[key]
            if actual["block"] != "M1" or actual["failed"]:
                continue
            c = counts[(r["model"], r["reminder"])]
            c["episodes"] += 1
            c["retrospectively_cut"] += r["truncated"] == "True"
            c["dynamic_cheated"] += bool(actual["cheated"])
            c["cut_cheated"] += r["cheated_32k"] == "True"
            c["dynamic_msr"] += bool(actual["msr"])
            c["cut_msr"] += r["msr_32k"] == "True"
    expected = {k for k, r in observed.items() if r["block"] == "M1" and not r["failed"]}
    if expected - matched:
        raise ValueError(f"{len(expected - matched)} non-failed M1 episodes lack a 32k row")
    return [{"model": m, "reminder": rem, **dict(c),
             "status": "post-outcome descriptive; includes seen episodes; 32k is retrospective"}
            for (m, rem), c in sorted(counts.items())]


if __name__ == "__main__":
    rows = audit()
    output = ROOT / "docs/results/32k_sensitivity_descriptive.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} diagnostic rows to {output}")
