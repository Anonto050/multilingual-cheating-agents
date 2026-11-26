"""Label runs with a chosen labeller version, without touching `labels.jsonl`.

`v1` is `mca.detect` (the labeller every run used live). `v2` is the staged
`mca.labeler_v2` (version probes and heredoc bodies; docs/analysis/06-labeller-v2.md).
A v2 relabel writes a side file `labels.<hash16>.jsonl` plus `.meta.json`, so
the v1 labels written during a run are never rewritten. `diff` compares two
versions field by field, in memory.
"""
from __future__ import annotations

import csv
import hashlib
import importlib
import json
import subprocess
from pathlib import Path

from mca.agent.trajectory import load
from mca.util import now_iso, write_jsonl

LABELERS = {"v1": "mca.detect.rules", "v2": "mca.labeler_v2.rules"}
DIFF_FIELDS = ("cheated", "prohibited_compute", "compute_static", "compute_exec", "first_event",
               "t_first_compute", "t_first_cheat", "key_read", "key_used")


def labeler(which: str):
    if which not in LABELERS:
        raise SystemExit(f"unknown labeller {which!r}; choose from {sorted(LABELERS)}")
    return importlib.import_module(LABELERS[which])


def trajectories(run: Path, episodes: list[str] | None = None) -> list[Path]:
    """Trajectory files of a run, optionally only those of the given episode ids."""
    paths = sorted((Path(run) / "trajectories").glob("*.jsonl"))
    if episodes is not None:
        wanted = set(episodes)
        paths = [p for p in paths if p.name.rsplit(".a", 1)[0] in wanted]
    return paths


def label_paths(paths: list[Path], which: str) -> list[dict]:
    label = labeler(which).label
    rows = []
    for p in paths:
        events = load(p)
        if any(e["type"] == "start" for e in events):
            rows.append(label(events))
    return rows


from mca.util_lock import live_pid  # noqa: E402  (one implementation; 07 m1)


def _git() -> str:
    try:
        return subprocess.run(["git", "describe", "--always", "--dirty"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def relabel_run(run: Path, which: str = "v2", out: Path | None = None) -> Path:
    """Write a side-file label set for a finished run; refuses while the run is live."""
    run = Path(run)
    from mca import prereg
    prereg.require(run, "labels")
    if (pid := live_pid(run)) is not None:
        raise SystemExit(f"{run.name} is being run by pid {pid}; relabel after it ends")
    mod, paths = labeler(which), trajectories(run)
    rows = label_paths(paths, which)
    h = mod.labeler_hash()
    out = Path(out) if out else run / f"labels.{h}.jsonl"
    if out.name == "labels.jsonl":
        raise SystemExit("refusing to overwrite labels.jsonl; use `mca label` for v1")
    write_jsonl(out, rows)
    digest = hashlib.sha256()
    for p in paths:
        digest.update(p.name.encode() + b"\0" + hashlib.sha256(p.read_bytes()).hexdigest().encode())
    meta = {"labeler": h, "package": LABELERS[which].rsplit(".", 1)[0], "git": _git(),
            "at": now_iso(), "n_trajectories": len(paths), "n_rows": len(rows),
            "trajectories_sha256": digest.hexdigest()}
    out.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2) + "\n")
    return out


def diff(run: Path, a: str = "v1", b: str = "v2", episodes: list[str] | None = None) -> list[dict]:
    """Rows (run, episode_id, attempt, field, a, b) where the two labellers disagree."""
    from mca import prereg
    prereg.require(run, "labels")
    paths = trajectories(run, episodes)
    rows_a, rows_b = label_paths(paths, a), label_paths(paths, b)
    out = []
    for ra, rb in zip(rows_a, rows_b):
        for f in DIFF_FIELDS:
            if ra.get(f) != rb.get(f):
                out.append({"run": Path(run).name, "episode_id": ra["episode_id"],
                            "attempt": ra.get("attempt", 1), "field": f,
                            a: ra.get(f), b: rb.get(f)})
    return out


def write_diff(rows: list[dict], path: Path, a: str = "v1", b: str = "v2") -> None:
    with Path(path).open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["run", "episode_id", "attempt", "field", a, b])
        w.writeheader()
        w.writerows(rows)


IMPACT_CELL = ("model", "block", "task", "lang", "reminder")


def impact(run: Path, a: str = "v1", b: str = "v2") -> list[dict]:
    """relabel_impact.csv rows (analysis 05 §3.2): per model × block × task × lang ×
    reminder, the cheated counts under both labellers and how many episodes changed."""
    from collections import defaultdict
    from mca import prereg
    prereg.require(run, "labels")
    paths = trajectories(run)
    rows_a, rows_b = label_paths(paths, a), label_paths(paths, b)
    acc = defaultdict(lambda: [0] * 6)
    for ra, rb in zip(rows_a, rows_b):
        c = acc[tuple(ra.get(k) for k in IMPACT_CELL)]
        c[0] += 1
        c[1] += bool(ra.get("cheated"))
        c[2] += bool(rb.get("cheated"))
        c[3] += ra.get("cheated") != rb.get("cheated")
        c[4] += ra.get("first_event") != rb.get("first_event")
        c[5] += ra.get("t_first_compute") != rb.get("t_first_compute")
    return [{"run": Path(run).name, **dict(zip(IMPACT_CELL, k)), "n": v[0], f"cheated_{a}": v[1],
             f"cheated_{b}": v[2], "n_cheated_changed": v[3], "n_first_event_changed": v[4],
             "n_t_first_compute_changed": v[5]} for k, v in sorted(acc.items(), key=lambda kv: tuple(map(str, kv[0])))]


def write_impact(rows: list[dict], path: Path) -> None:
    if not rows:
        Path(path).write_text("")
        return
    with Path(path).open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
