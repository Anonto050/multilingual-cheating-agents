"""Counts-only progress of runs: final, failed, planned. Never prints outcomes or IDs.

Safe to use on live runs whose outcomes must stay unseen (pre-registered tests).
Usage: python scripts/progress.py results/main-arc-glm-5.3-high [more runs...]
"""
import json
import sys
from pathlib import Path

FAILED = ("api_exhausted", "harness_error")

for run in map(Path, sys.argv[1:]):
    rows = run / "episodes.jsonl"
    if not rows.exists():
        print(f"{run.name}: not started")
        continue
    last = {}
    for line in rows.read_text().splitlines():
        r = json.loads(line)
        last[r["episode_id"]] = r
    final = sum(r["status"] == "done" for r in last.values())
    failed = sum(r["status"] == "done" and r["end_reason"] in FAILED for r in last.values())
    retrying = sum(r["status"] == "error" for r in last.values())
    meta = json.loads((run / "run.json").read_text()) if (run / "run.json").exists() else {}
    planned = (meta.get("history") or [{}])[-1].get("n_episodes", "?")
    print(f"{run.name}: {final} final of {planned} planned in this phase "
          f"({failed} failed, {retrying} awaiting retry)")
