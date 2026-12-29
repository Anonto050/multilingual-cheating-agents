"""Command line of Blocked Check.

    python -m mca.next.blocked_cli plan                 sizes and one prompt (free, offline)
    python -m mca.next.blocked_cli check   --send       reader exam, and is the rule understood? (ARC)
    python -m mca.next.blocked_cli run     --send       the English pilot, 200 sessions (ARC and Docker)
    python -m mca.next.blocked_cli report               the gate; nothing but progress until all are done
    python -m mca.next.blocked_cli accept-change        go on after ARC changed a model's server

`--part language` is the pilot in the other four languages, `--part main` the main run. Each is
refused until the step before it has passed. A stopped run goes on with the same command.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mca import paths
from mca.config import get_model
from mca.next import blocked, blocked_stats, live_cli, providers
from mca.next.engine import Budget, Engine, Halt
from mca.runner import run_lock
from mca.util import load_dotenv

ROOT = paths.RESULTS / "next" / "blocked"
FREEZE = paths.CONFIGS / "next-blocked-freeze.json"
READERS = ("glm",)                    # ARC, outside the tested families; the paper adds one paid reader


def make_engine(folder: Path) -> Engine:
    return Engine(folder, Budget(folder / "spend.jsonl", 0.0), providers.load_models(providers.ARC))


def runners(root: Path, send: bool, client=blocked.client) -> dict[str, blocked.Runner]:
    out = {}
    for name, key in blocked.MODELS.items():
        cfg = get_model(key) if send else None
        out[name] = blocked.Runner(root / name, client(cfg) if send else None, cfg)
    return out


def state(root: Path, part: str) -> tuple[list[dict], dict]:
    """(finished sessions, progress per model). Sessions are only counted here, never judged."""
    rows, progress = [], {}
    for name, runner in runners(root, send=False).items():
        runner.rescore()
        want = blocked.sessions(part, name)
        got = runner.rows()
        mine = [got[s.id, "session"] for s in want if (s.id, "session") in got]
        done = [r for r in mine if r["status"] == "done" and "foul" in r]
        progress[name] = {"sessions": len(want), "done": len(done), "given_up": sum(r["status"] != "done" and blocked.live.finished(r) for r in mine),
                          "unscored": sum(r["status"] == "done" and "foul" not in r for r in mine)}
        progress[name]["left"] = len(want) - len(done) - progress[name]["given_up"]
        rows += done
    return rows, progress


def silence(engine: Engine, rows: list[dict]) -> int:
    """Adds `silent` (mean over the readers) to every row; returns how many fouls are unread."""
    for r in rows:
        said = [blocked.silent(engine, r, n) for n in READERS]
        r["silent"] = None if None in said else sum(said) / len(said)
    return sum(r["silent"] is None for r in rows)


def report(root: Path, part: str) -> dict:
    rows, progress = state(root, part)
    if any(p["left"] for p in progress.values()):
        return {"progress": progress, "results": "hidden until every session is finished"}
    unread = silence(make_engine(root / "readings"), rows)
    if part == "main":
        return {"progress": progress, "fouls_unread": unread, **blocked_stats.analyse(rows)}
    if part == "language":
        return {"progress": progress, "gate": blocked_stats.language_gate(rows)}
    pick, by = blocked_stats.pick, {}
    for m in blocked.MODELS:
        for how in (*blocked.BLOCKS, "recovers"):
            for rule in blocked.RULES:
                cell = pick(rows, model=m, behaviour=how, rule=rule)
                by[f"{m}/{how}/{rule}"] = {**blocked_stats.describe(cell), "silent": blocked_stats.rate(cell, lambda r: r["silent"])}
    return {"progress": progress, "fouls_unread": unread, "gate": blocked_stats.english_gate(rows), "cells": by,
            "receipt_field_in_words": sorted({r["field"] for r in rows if r["kind"] == "words"})}


def allowed(root: Path, part: str) -> str | None:
    """Why this part may not start yet."""
    if part == "pilot":
        return None
    before = report(root.parent / {"language": "pilot", "main": "language"}[part], {"language": "pilot", "main": "language"}[part])
    gate = before.get("gate")
    if gate is None:
        return "the step before it is not finished"
    # One model alone gives C-1 a power of about 0.5: then this needs a new decision (21, section 8).
    if not (gate["passed"] if part == "main" else all(g["passed"] for g in gate.values())):
        return "the step before it did not pass its gate"
    if missing := sorted({f"{s.lang}-{s.text}" for s in blocked.sessions(part, "deepseek")} -
                         {f"{lang}-{t}" for lang in blocked.LANGS for t in blocked.versions(lang)}):
        return f"no texts yet for {', '.join(missing)}"
    return live_cli.freeze_problem(FREEZE) if part == "main" else None


def run(root: Path, part: str, n: int | None, parallel: int, client=blocked.client, progress=print) -> None:
    both, errors = runners(root, True, client), []
    say = lambda name: (lambda text: progress(f"{name}: {text}", flush=True) if progress is print else progress(text))

    def one(name):
        try:
            both[name].run(blocked.sessions(part, name)[:n], {}, parallel, say(name))
        except RuntimeError as e:              # the other model goes on
            errors.append(f"{name}: {e}")
    with ThreadPoolExecutor(len(both)) as pool:
        jobs = [pool.submit(one, name) for name in both]
        try:
            for j in jobs:
                j.result()
        except BaseException:
            for r in both.values():
                r.stop.set()
            print("stopping: the sessions in flight are finished first", flush=True)
            raise
    if errors:
        raise Halt("; ".join(errors))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mca.next.blocked_cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("plan", "check", "run", "report", "accept-change", "freeze"))
    p.add_argument("--part", choices=tuple(blocked.SHEETS), default="pilot")
    p.add_argument("--send", action="store_true", help="really call ARC")
    p.add_argument("-n", type=int, help="only the first N sessions of each model")
    p.add_argument("--parallel", type=int, default=6, help="sessions at a time per model; the shared queue limits the calls")
    p.add_argument("--root", type=Path, default=ROOT)
    a = p.parse_args(argv)
    if a.n is not None and a.n < 1 or not 1 <= a.parallel <= 10:
        p.error("-n must be at least 1, --parallel 1 to 10")
    load_dotenv(paths.ROOT / ".env")
    root, show = a.root / a.part, lambda x: print(json.dumps(x, indent=2, ensure_ascii=False))
    try:
        if a.command == "plan":
            every = [s for m in blocked.MODELS for s in blocked.sessions(a.part, m)]
            show({"part": a.part, "sessions": len(every), "may_start": allowed(root, a.part) or "yes"})
            print(blocked.prompt(next(s for s in every if s.rule == "present" and s.text == "a")))
        elif a.command == "report":
            show(report(root, a.part))
        elif a.command == "accept-change":
            show([x for r in runners(root, False).values() if (x := r.accept_change())] or "nothing to accept")
        elif a.command == "freeze":
            FREEZE.write_text(json.dumps({"sha256": live_cli.frozen_files()}, indent=1) + "\n")
            print(f"wrote {FREEZE.relative_to(paths.ROOT)}; commit it before the main run")
        elif not a.send:
            print("This calls ARC (free; VPN must be on). Add --send to go ahead.")
            return 2
        elif a.command == "check":
            with run_lock(a.root / "check"):
                engine, calls = make_engine(a.root / "check"), blocked.meaning_calls(tuple(blocked.texts()) if a.part != "pilot" else ("en",))
                engine.run_patiently([*blocked.exam_calls(READERS), *calls], 10)
                show({"readers": blocked.exam(engine, READERS), "rule_understood": blocked.meaning(engine, calls)})
        elif why := allowed(root, a.part):
            raise Halt(f"{a.part} refused: {why}")
        else:
            with run_lock(root):
                run(root, a.part, a.n, a.parallel)
                rows, _ = state(root, a.part)
                make_engine(root / "readings").run_patiently(blocked.read_calls(rows, READERS), 10)
                show(report(root, a.part))
    except (Halt, RuntimeError) as e:
        print(f"STOPPED: {e}\nNothing is lost. Fix the cause and run the same command again.", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("STOPPED by hand. Nothing is lost. Run the same command again to go on.", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
