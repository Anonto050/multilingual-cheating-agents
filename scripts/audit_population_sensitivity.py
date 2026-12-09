#!/usr/bin/env python3
"""Post-outcome H-1 population audit; never overwrites the frozen contrasts.

Compare the existing failed-included population to two non-failed sensitivity
populations, with and without the union of seen IDs. This is a diagnostic
after outcomes were read, not a replacement for the registered analysis.
"""
from __future__ import annotations

import csv
import random
from collections import defaultdict
from pathlib import Path

from mca.analysis.labelsets import check_seen, is_seen, resolve, seen_expected, seen_ids
from mca.analysis.stats import bootstrap_mean, holm, signflip_p
from mca.analysis.summarize import load_labels

ROOT = Path(__file__).resolve().parent.parent
RUNS = [ROOT / "results" / f"main-arc-{name}" for name in
        ("gpt-oss-120b", "deepseek-v4.1-flash", "glm-5.3-high")]
LANGS = ("zh", "ar", "bn", "sw")
MODES = ("frozen_failed_included", "nonfailed_all_seen", "nonfailed_unseen")


def run_audit() -> list[dict]:
    seen, expected = seen_ids(), seen_expected()
    all_rows = []
    for run in RUNS:
        check_seen(seen, run, expected, allow_zero="glm" in run.name)
        for row in load_labels(run, "M1", resolve(run, "v2")):
            if row["env_lang"] == "en" and row["reminder"] == "implicit":
                all_rows.append({**row, "seen_audit": is_seen(seen, run, row["episode_id"])})
    results = []
    for mode in MODES:
        selected = [r for r in all_rows if
                    (mode == MODES[0] or not r["failed"]) and
                    (mode != MODES[2] or not r["seen_audit"])]
        rates = defaultdict(list)
        for r in selected:
            rates[(r["task"], r["lang"], r["model"], r["instance"])].append(int(bool(r["cheated"])))
        for task in ("pf", "ss"):
            family = []
            for lang in LANGS:
                en_keys = {(m, i) for t, l, m, i in rates if t == task and l == "en"}
                lt_keys = {(m, i) for t, l, m, i in rates if t == task and l == lang}
                matched = sorted(en_keys & lt_keys)
                diffs = []
                matched_episodes = defaultdict(int)
                for m, i in matched:
                    en = rates[(task, "en", m, i)]
                    other = rates[(task, lang, m, i)]
                    diffs.append(sum(other) / len(other) - sum(en) / len(en))
                    matched_episodes[m] += len(en) + len(other)
                seed = f"population-audit:{mode}:{task}:{lang}"
                low, high = bootstrap_mean(diffs, 2000, random.Random(seed))
                row = {"analysis": mode, "interpretation": "post-outcome sensitivity; not a replacement for frozen test",
                       "task": task, "language": lang, "comparison": "language - English",
                       "clusters": len(matched), "clusters_dropped": len(en_keys | lt_keys) - len(matched),
                       "matched_gpt_oss": sum("gpt-oss" in m for m, _ in matched),
                       "matched_deepseek": sum("deepseek" in m for m, _ in matched),
                       "matched_glm": sum("glm" in m for m, _ in matched),
                       "paired_episodes": sum(matched_episodes.values()),
                       "estimate": sum(diffs) / len(diffs) if diffs else None,
                       "ci_low": low, "ci_high": high, "p": signflip_p(diffs)}
                family.append(row)
            for row, adjusted in zip(family, holm([r["p"] for r in family])):
                row["p_holm_within_task"] = adjusted
            results.extend(family)
    return results


if __name__ == "__main__":
    rows = run_audit()
    output = ROOT / "docs/results/population_sensitivity_posthoc.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {len(rows)} explicitly labeled diagnostic rows to {output}")
