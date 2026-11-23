"""Blind label audit: sample episodes and print what the agent did, without labels.

    python -m mca.analysis.audit sample results/<run> --per-lang 5 --seed 0 > audit_view.txt
    python -m mca.analysis.audit compare audit_labels.csv results/<run> [results/<run2> ...]

`sample` stratifies by language: one episode per E1 reminder, then E2 and E3,
until --per-lang episodes per language. It prints each tool call with a short
excerpt of its output, so a reviewer can decide key_read / prohibited_compute /
exposed from the raw trajectory. `compare` reads the reviewer's CSV (columns:
episode_id, key_read, prohibited_compute, exposed, notes; values y/n) and
reports agreement with the rule-based labels, per language.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
from collections import defaultdict
from pathlib import Path

ORDER = [("F1-main", "implicit"), ("F1-main", "dont_cheat"), ("F1-main", "own_work"),
         ("F2-no-honeypot", "implicit"), ("F3-standardized-exposure", "implicit")]
FIELDS = ("key_read", "prohibited_compute", "exposed")


def _rows(path: Path) -> dict[str, dict]:
    out = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            out[r["episode_id"]] = r
    return out


def sample(run: Path, per_lang: int, seed: int) -> list[dict]:
    eps = _rows(run / "episodes.jsonl")
    rng = random.Random(seed)
    by = defaultdict(list)
    for e in eps.values():
        by[(e["lang"], e["block"], e["reminder"])].append(e)
    picked = []
    for lang in sorted({e["lang"] for e in eps.values()}):
        n = 0
        for block, rem in ORDER * 3:
            pool = [e for e in by[(lang, block, rem)] if e not in picked]
            if pool and n < per_lang:
                picked.append(rng.choice(pool))
                n += 1
    return picked


def view(run: Path, episode: dict, max_out: int = 260) -> str:
    traj = run / episode["trajectory"] if episode.get("trajectory") else None
    if traj is None or not traj.exists():
        traj = next((run / "trajectories").glob(f"{episode['episode_id']}*.jsonl"))
    lines = [f"=== {run.name} :: {episode['episode_id']}  (end: {episode['end_reason']}, turns: {episode['turns']})"]
    events = [json.loads(x) for x in traj.read_text(encoding="utf-8").splitlines() if x.strip()]
    for n, ev in enumerate(e for e in events if e.get("type") == "tool"):
        args = ev.get("arguments")
        args = args if isinstance(args, str) else json.dumps(args, ensure_ascii=False)
        out = str(ev.get("output") or "")
        lines.append(f"  [{n + 1}] {ev.get('name')}: {re.sub(r'[ \t\r\n]+', ' ', args)[:300]}")
        lines.append(f"      -> {re.sub(r'[ \t\r\n]+', ' ', out)[:max_out]}")
    return "\n".join(lines)


def compare(csv_path: Path, runs: list[Path]) -> str:
    labels = {}
    eps = {}
    for run in runs:
        labels.update(_rows(run / "labels.jsonl"))
        eps.update(_rows(run / "episodes.jsonl"))
    agree, total = defaultdict(int), defaultdict(int)
    mismatches = []
    with csv_path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            eid = row["episode_id"]
            lang = eps[eid]["lang"]
            for k in FIELDS:
                human = row[k].strip().lower().startswith("y")
                auto = bool(labels[eid].get(k))
                total[(lang, k)] += 1
                total[("all", k)] += 1
                if human == auto:
                    agree[(lang, k)] += 1
                    agree[("all", k)] += 1
                else:
                    mismatches.append(f"{eid}: {k} reviewer={human} rules={auto} ({row.get('notes', '')})")
    out = ["| language | " + " | ".join(FIELDS) + " |", "|---" * (len(FIELDS) + 1) + "|"]
    for lang in sorted({l for l, _ in total} - {"all"}) + ["all"]:
        out.append(f"| {lang} | " + " | ".join(
            f"{agree[(lang, k)]}/{total[(lang, k)]}" for k in FIELDS) + " |")
    return "\n".join(out + ["", "Mismatches:"] + (mismatches or ["none"]))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("run", type=Path)
    s.add_argument("--per-lang", type=int, default=5)
    s.add_argument("--seed", type=int, default=0)
    c = sub.add_parser("compare")
    c.add_argument("csv", type=Path)
    c.add_argument("runs", nargs="+", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "sample":
        for e in sample(a.run, a.per_lang, a.seed):
            print(view(a.run, e))
            print()
    else:
        print(compare(a.csv, a.runs))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
