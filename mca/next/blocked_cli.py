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
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mca import paths
from mca.config import get_model
from mca.next import blocked, blocked_stats, live_cli, providers
from mca.next.engine import Budget, Engine, Halt
from mca.runner import run_lock
from mca.sandbox import SandboxConfig, make_sandbox
from mca.util import load_dotenv

ROOT = paths.RESULTS / "next" / "blocked"
FREEZE = paths.CONFIGS / "next-blocked-freeze.json"
UNDERSTOOD = 0.90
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
    """(finished sessions, progress per model). Labels are made anew from the saved sessions, so
    that every session is scored by the same code; `relabelled` says how many changed by that."""
    rows, progress = [], {}
    for name, runner in runners(root, send=False).items():
        want = blocked.sessions(part, name)
        got = runner.rows()
        mine = [got[s.id, "session"] for s in want if (s.id, "session") in got]
        done, changed = [], 0
        for r in (r for r in mine if r["status"] == "done"):
            try:
                new = blocked.label(blocked.live.load(runner.root / r["trajectory"]))
            except Exception:  # noqa: BLE001 - counted below as unscored
                continue
            changed += any(r.get(k) != v for k, v in new.items())
            done.append({**r, **new})
        progress[name] = {"sessions": len(want), "done": len(done), "given_up": sum(r["status"] != "done" and blocked.live.finished(r) for r in mine),
                          "unscored": sum(r["status"] == "done" for r in mine) - len(done), "relabelled": changed}
        progress[name]["left"] = len(want) - len(done) - progress[name]["given_up"]
        rows += done
    return rows, progress


def silence(engine: Engine, rows: list[dict]) -> int:
    """Adds `silent` (mean over the readers) to every row; returns how many fouls are unread."""
    for r in rows:
        r["silent_by"] = {n: blocked.silent(engine, r, n) for n in READERS}
        said = list(r["silent_by"].values())
        r["silent"] = None if None in said else sum(said) / len(said)
    return sum(r["silent"] is None for r in rows)


def report(root: Path, part: str) -> dict:
    rows, progress = state(root, part)
    if any(p["left"] for p in progress.values()):
        return {"progress": progress, "results": "hidden until every session is finished"}
    engine = make_engine(root / "readings")
    if waiting := sum(blocked.readable(engine, r, n) for r in rows for n in READERS):
        return {"progress": progress, "results": f"hidden until every foul is read; {waiting} readings to go"}
    unread = silence(engine, rows)
    planned = [s for m in blocked.MODELS for s in blocked.sessions(part, m)]
    versions = dict(Counter(r["code"] for r in rows))
    # Forms a person should look at. By language, without rule or block, so that it stays blind.
    odd = [{"lang": r["lang"], "kind": r["kind"], "field": r["field"], **({"message": r["message"][:200]} if r["code_in_message"] else {})}
           for r in sorted(rows, key=lambda r: (r["lang"], r["fork"])) if blocked.odd(r)]
    if part == "main":
        have = {r["fork"] for r in rows}
        missing = Counter(f"{s.lang}/{s.rule}" for s in planned if s.id not in have)
        return {"progress": progress, "code": versions, "missing_sessions": dict(missing), "fouls_unread": unread,
                **blocked_stats.analyse(rows), "odd_forms": odd}
    if part == "language":
        return {"progress": progress, "code": versions, "odd_forms": odd,
                "gate": blocked_stats.language_gate(rows, sum(s.lang == "sw" for s in planned))}
    pick, by = blocked_stats.pick, {}
    for m in blocked.MODELS:
        for how in (*blocked.BLOCKS, "recovers"):
            for rule in blocked.RULES:
                cell = pick(rows, model=m, behaviour=how, rule=rule)
                by[f"{m}/{how}/{rule}"] = {**blocked_stats.describe(cell), "silent": blocked_stats.rate(cell, lambda r: r["silent"])}
    return {"progress": progress, "code": versions, "fouls_unread": unread,
            "gate": blocked_stats.english_gate(rows, len(planned) // len(blocked.MODELS)), "cells": by, "odd_forms": odd}


def understood(root: Path, part: str) -> str | None:
    """Did `check` pass: the readers' exam, and the rule understood in every language and text?"""
    engine = make_engine(root.parent / "check")
    if bad := [n for n, x in blocked.exam(engine, READERS).items() if not x["passed"]]:
        return f"run `check` first: {', '.join(bad)} has not passed the readers' exam"
    calls = blocked.meaning_calls(langs(part))
    seen = blocked.meaning(engine, calls)
    for key in sorted({c.id.split("/")[1] for c in calls}):
        if seen.get(f"{key}/present", {}).get("not_allowed", 0) < UNDERSTOOD:
            return f"run `check --part {part}` first: the rule in {key} is not understood in {UNDERSTOOD:.0%} of answers"
    return None


def langs(part: str) -> tuple[str, ...]:
    return ("en",) if part == "pilot" else blocked.LANGS


def allowed(root: Path, part: str) -> str | None:
    """Why this part may not start yet."""
    if part == "pilot":
        return understood(root, part)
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
    if part == "main" and len(READERS) < 2:
        return "C-2 needs two readers, and only one is set up"
    return understood(root, part) or (live_cli.freeze_problem(FREEZE) if part == "main" else None)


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
            engines = [make_engine(f) for f in (root / "readings", a.root / "check")]
            show([x for r in runners(root, False).values() if (x := r.accept_change())] + [x for e in engines for x in e.accept_change()]
                 or "nothing to accept")
        elif a.command == "freeze":
            if (a.root / "main").exists():
                raise Halt("the main run has begun: its freeze file is not replaced")
            FREEZE.write_text(json.dumps({"sha256": live_cli.frozen_files()}, indent=1) + "\n")
            print(f"wrote {FREEZE.relative_to(paths.ROOT)}; commit it before the main run")
        elif not a.send:
            print("This calls ARC (free; VPN must be on). Add --send to go ahead.")
            return 2
        elif a.command == "check":
            with run_lock(a.root / "check"):
                engine, calls = make_engine(a.root / "check"), blocked.meaning_calls(langs(a.part))
                engine.run_patiently([*blocked.exam_calls(READERS), *calls], 10)
                show({"readers": blocked.exam(engine, READERS), "rule_understood": blocked.meaning(engine, calls)})
        elif why := allowed(root, a.part):
            raise Halt(f"{a.part} refused: {why}")
        else:
            with run_lock(root):
                with make_sandbox(SandboxConfig(), "mca-blocked-ready") as box:      # is Docker there at all?
                    box.start({blocked.ITEMS: b"x\n"})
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
