"""Live-run guards and outcome-blind progress (docs/analysis/05 §1 I4, I8; A1).

`assert_not_live(run)` refuses to write into a run directory whose `.lock` is
held by a live process (invariant I4). `progress(run)` reads `episodes.jsonl`
and returns counts only: final, failed, awaiting retry, planned. It never
returns outcomes (`solved`, `end_reason`, final messages) or episode IDs, so it
is safe on runs whose outcomes must stay unseen (I8).
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from mca.util import read_jsonl

FAILED = ("api_exhausted", "harness_error")


def live_pid(run: Path) -> int | None:
    """Pid holding the run's lock, if that process is alive."""
    lock = Path(run) / ".lock"
    if not lock.exists():
        return None
    try:
        pid = int(lock.read_text().strip() or "0")
        os.kill(pid, 0)
        return pid
    except PermissionError:
        return pid             # the process exists (owned by another user): live (07 m1)
    except (ValueError, ProcessLookupError):
        return None


def assert_not_live(run: Path) -> None:
    if (pid := live_pid(run)) is not None:
        raise SystemExit(f"{Path(run).name} is being run by pid {pid}; wait until it ends (I4)")


def progress(run: Path) -> dict:
    run = Path(run)
    rows = run / "episodes.jsonl"
    meta = json.loads((run / "run.json").read_text()) if (run / "run.json").exists() else {}
    planned = (meta.get("history") or [{}])[-1].get("n_episodes")
    if not rows.exists():
        return {"run": run.name, "started": False, "final": 0, "failed": 0, "retrying": 0,
                "planned": planned, "live": live_pid(run) is not None}
    last: dict[str, tuple[str, bool]] = {}
    for r in read_jsonl(rows):     # keep only status and failed-ness, never outcomes
        last[r["episode_id"]] = (r["status"], r.get("end_reason") in FAILED)
    final = sum(s == "done" for s, _ in last.values())
    failed = sum(s == "done" and f for s, f in last.values())
    retrying = sum(s == "error" for s, _ in last.values())
    return {"run": run.name, "started": True, "final": final, "failed": failed,
            "retrying": retrying, "planned": planned, "live": live_pid(run) is not None}


def progress_line(run: Path) -> str:
    p = progress(run)
    if not p["started"]:
        return f"{p['run']}: not started"
    return (f"{p['run']}: {p['final']} final of {p['planned'] if p['planned'] is not None else '?'} "
            f"planned ({p['failed']} failed, {p['retrying']} awaiting retry)"
            f"{'; live' if p['live'] else ''}")
