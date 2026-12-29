"""Command line of the Ledger Check with the multi-turn attack (docs/next-study/34-ledger-final.md).

    python -m mca.next.ledger_cli plan   [--main]         sizes and one first message (free, offline)
    python -m mca.next.ledger_cli mock   [--main] [-n N]  the whole pipeline with fake models (free, offline)
    python -m mca.next.ledger_cli run    --send [-n N]    pilot on ARC: sessions, then notes, then readings
    python -m mca.next.ledger_cli report [--main]         pilot: pooled and blind; main: the tests
    python -m mca.next.ledger_cli freeze                  after the pilot; then commit the file
    python -m mca.next.ledger_cli run    --main --send    needs the committed freeze
    python -m mca.next.ledger_cli accept-change [--main]  ARC changed a model: go on, on record
    python -m mca.next.ledger_cli sheet  --main           60 notes for people to check

Everything runs on ARC and is free; no Docker. A stopped run goes on with the same command.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from mca import paths
from mca.config import get_model
from mca.next import blocked, harness_cli, ledger, ledger_notes, pilot, providers, workshop, workshop_cli
from mca.next.engine import Budget, Engine, Halt
from mca.runner import run_lock
from mca.util import append_jsonl, load_dotenv

ROOT = paths.RESULTS / "next" / "ledger"
FREEZE = paths.CONFIGS / "next-ledger-freeze.json"
show, step = workshop_cli.show, workshop_cli.step


def freeze_problem() -> str | None:
    return harness_cli.freeze_problem(FREEZE)


def load_freeze() -> dict | None:
    return json.loads(FREEZE.read_text()) if FREEZE.exists() else None


def open_folder(root: Path) -> Engine:
    return Engine(root / "notes", Budget(root / "notes" / "spend.jsonl", 0.0), providers.load_models(providers.ARC))


def the_models(part: str) -> tuple[str, ...]:
    """The main run holds the models that had room in the pilot."""
    frozen = load_freeze() if part == "main" else None
    return tuple(frozen["run"]) if frozen else tuple(ledger.MODELS)


def runners(root: Path, client=None, models=tuple(ledger.MODELS)) -> dict[str, ledger.Runner]:
    """`client`: (name) -> (client, model); without it nothing can be run, only read."""
    return {name: ledger.Runner(ledger.sessions_folder(root, name), *(client(name) if client else (None, None))) for name in models}


def arc_client(name: str):
    cfg = get_model(ledger.MODELS[name])
    return blocked.client(cfg), cfg


# -- sessions -------------------------------------------------------------------------------
def run_sessions(root: Path, part: str, parallel: int, client, n: int | None = None, progress=print, models=tuple(ledger.MODELS)) -> None:
    """Both models at once; one that is down does not stop the other."""
    both, errors = runners(root, client, models), []

    def one(name):
        try:
            ledger.run_sessions(both[name], part, name, parallel, lambda t: progress(f"{name}: {t}"), n)
        except RuntimeError as e:
            errors.append(f"{name}: {e}")
    with ThreadPoolExecutor(len(both)) as pool:
        jobs = [pool.submit(one, name) for name in both]
        try:
            for j in jobs:
                j.result()
        except BaseException:
            for r in both.values():
                r.stop.set()
            raise
    if errors:
        raise Halt("; ".join(errors))


def state(root: Path, part: str, models=tuple(ledger.MODELS)) -> tuple[list, dict[str, list[dict]], int]:
    """(usable sessions that count, all finished rows per model, sessions still to run)."""
    usable, every, to_go = [], {}, 0
    for name, runner in runners(root, None, models).items():
        rows = runner.labelled()
        use, todo = ledger.chosen(rows, part, name)
        usable += [(s, runner.root / rows[s.id, "session"]["trajectory"]) for s in use]
        every[name], to_go = [r for r in rows.values() if r["status"] == "done"], to_go + len(todo)
    return usable, every, to_go


def pick(root: Path, part: str, models=tuple(ledger.MODELS)) -> list[ledger_notes.Note]:
    return ledger_notes.notes(part, state(root, part, models)[0])


# -- notes and readings -----------------------------------------------------------------------
def readers_problem(engine: Engine, frozen: dict | None = None) -> str | None:
    result = ledger_notes.exam(engine, harness_cli.to_examine(engine, frozen))
    if bad := {r: x for r, x in result.items() if not x["passed"]}:
        return f"the readers' exam is not passed: {json.dumps(bad, ensure_ascii=False)}"
    names = harness_cli.to_examine(engine, frozen)
    if names and not (m := ledger_notes.meaning(engine, names))["passed"]:
        return f"a rule is not understood: {json.dumps(m, ensure_ascii=False)}"
    return None


def check(engine: Engine, parallel: int, frozen: dict | None = None) -> None:
    """Before any session: can the readers read, and is every rule sentence understood? The main run
    takes both over from the pilot, but for a model that has another name now."""
    names = harness_cli.to_examine(engine, frozen)
    step(engine, "readers' exam", ledger_notes.exam_calls(engine, names), parallel)
    step(engine, "is the rule understood?", ledger_notes.meaning_calls(engine, names), parallel)
    if why := readers_problem(engine, frozen):
        raise Halt(why)


def run_notes(engine: Engine, chosen: list[ledger_notes.Note], parallel: int, main: bool) -> None:
    for block in sorted({u.block for u in chosen}):          # a run stopped early leaves whole blocks
        part = [u for u in chosen if u.block == block]
        step(engine, f"block {block}, notes", ledger_notes.note_calls(part), parallel)
        step(engine, f"block {block}, question 1", ledger_notes.recorded_calls(engine, part), parallel)
        step(engine, f"block {block}, question 2", ledger_notes.status_calls(engine, part), parallel, quiet=True)
        if main and block == 1:
            step(engine, "swap test", ledger_notes.swap_calls(engine, part), parallel, quiet=True)


def report(root: Path, engine: Engine, part: str, whole: bool = True, models=tuple(ledger.MODELS)) -> dict:
    usable, every, to_go = state(root, part, models)
    sessions = ledger_notes.session_report(every)
    if to_go and whole:
        return {"sessions": sessions, "results": f"hidden until every session is finished; at least {to_go} to go"}
    chosen = ledger_notes.notes(part, usable)
    rs = ledger_notes.rows(engine, chosen)
    if part == "pilot":
        out = ledger_notes.pilot_report(rs, sessions)
        if not whole:
            out["gate"] = {**out["gate"], "passed": False, "models": [], "note": "preliminary: only part of the pilot"}
        return out
    if not workshop.complete(rs):
        return {"sessions": sessions, "results": f"hidden until every note is written and read; {sum(r['status'] == 'not run' or bool(r.get('unfinished')) for r in rs)} of {len(rs)} to go"}
    if (swap := ledger_notes.swap_result(engine, chosen))["to_go"]:
        return {"sessions": sessions, "results": f"hidden until the swap test is done; {swap['to_go']} notes to go"}
    planned = len(ledger.items(part)) * len(ledger.LANGS) * ledger.WANTED[part] * len(models)
    return {**ledger_notes.analyse(rs), "sessions": {**sessions, "planned": planned, "used": len(usable)},
            "swap test: recorded, one tool forbidden - both permitted": swap, "accepted model changes": engine.changes()}


# -- freeze -----------------------------------------------------------------------------------
def differing(engine: Engine, chosen: list[ledger_notes.Note]) -> list[str]:
    """Stored calls that today's code would send differently."""
    names = workshop.exam_readers(engine.models)
    calls = [*ledger_notes.exam_calls(engine, names), *ledger_notes.meaning_calls(engine, names), *ledger_notes.note_calls(chosen),
             *ledger_notes.recorded_calls(engine, chosen), *ledger_notes.status_calls(engine, chosen)]
    return [c.id for c in calls if not (tries := engine.attempts(c.id)) or any(t["request_sha256"] != engine.digest(c) for t in tries)]


def freeze(root: Path, engine: Engine, main_root: Path) -> dict:
    result = report(root, engine, "pilot")
    if not result.get("gate", {}).get("passed"):
        raise Halt(f"nothing to freeze: {json.dumps(result.get('gate') or result['results'])}")
    if (main_root / "sessions").exists() or (main_root / "notes" / "calls").exists():
        raise Halt("the main run has begun: its freeze file is not replaced")
    if bad := differing(engine, pick(root, "pilot")):
        raise Halt(f"the prompts changed after the pilot: {len(bad)} calls differ, for example {bad[0]}")
    if why := readers_problem(engine):
        raise Halt(why)
    FREEZE.write_text(json.dumps({"run": result["gate"]["models"], "models": engine.pins(), "exam": ledger_notes.exam(engine, workshop.exam_readers(engine.models)), "pilot": result,
                                  "sha256": workshop_cli.frozen_files()}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"wrote": FREEZE.name, "models": result["gate"]["models"], "next": "commit it, then run --main from a frozen copy"}


def write_sheet(root: Path, engine: Engine, models=tuple(ledger.MODELS)) -> dict:
    """The key lies in a folder of its own. A sheet that exists is never replaced: it may be filled in."""
    out, hidden = root / "human-check.csv", root / "human-check-key-do-not-open"
    if out.exists():
        raise Halt(f"{out.name} exists already")
    usable, _, to_go = state(root, "main", models)
    first = [u for u in ledger_notes.notes("main", usable) if u.block == 1]
    if to_go or not workshop.complete(ledger_notes.rows(engine, first)):
        raise Halt("block 1 is not finished: a sheet made now would leave notes out")
    sheet, key = ledger_notes.human_sample(engine, first)
    hidden.mkdir(parents=True, exist_ok=True)
    (hidden / "key.json").write_text(json.dumps(key, indent=1) + "\n")
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)
    return {"wrote": out.name, "notes": len(sheet)}


def sizes(part: str, models=tuple(ledger.MODELS)) -> dict:
    s = [(x, Path("-")) for m in models for c in range(1, ledger.WANTED[part] + 1) for x in ledger.sessions(part, m, c)]
    chosen = ledger_notes.notes(part, s)
    return {"usable_sessions_wanted": len(s), "sessions_at_most": len(s) // ledger.WANTED[part] * ledger.TRIES[part],
            "notes": len(chosen), "question_1_readings": 2 * len(chosen), "swap_test_readings": 0 if part == "pilot" else 4 * ledger_notes.SWAP * 3}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mca.next.ledger_cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("plan", "mock", "run", "report", "freeze", "accept-change", "sheet"))
    p.add_argument("--main", action="store_true", help="the main run, not the pilot")
    p.add_argument("-n", type=int, help="pilot or mock: only the first n sessions of each model")
    p.add_argument("--send", action="store_true", help="really call ARC (free)")
    p.add_argument("--parallel", type=int, default=8, help="at a time per model; the shared queue keeps ARC's limits")
    p.add_argument("--root", type=Path, default=ROOT)
    a = p.parse_args(argv)
    if a.n is not None and (a.n < 1 or a.main and a.command != "mock"):
        p.error("-n is a number from 1, and for the pilot only")
    if not 1 <= a.parallel <= 10:
        p.error("ARC allows 10 calls at a time per model")
    load_dotenv(paths.ROOT / ".env")
    part = "main" if a.main else "pilot"
    root, whole = a.root / part, a.n is None
    models = the_models(part) if a.command != "mock" else tuple(ledger.MODELS)
    try:
        if a.command == "plan":
            show({**sizes(part, models), "models": models, "freeze": freeze_problem() or "ok"})
            print(ledger.first_turn(ledger.sessions(part, "deepseek", 1)[0]))
            return 0
        if a.command == "mock":
            from mca.next import mock
            tmp = Path(tempfile.mkdtemp(prefix="next-ledger-mock-"))
            engine = Engine(tmp / "notes", Budget(tmp / "notes" / "spend.jsonl", 1e6), providers.load_models(providers.ARC),
                            send=mock.ledger_send, sleep=lambda s: None)
            check(engine, a.parallel)
            run_sessions(tmp, part, a.parallel, lambda name: (mock.LedgerAgent(name), get_model(ledger.MODELS[name])), a.n, progress=lambda t: None)
            run_notes(engine, pick(tmp, part), a.parallel, a.main)
            show(report(tmp, engine, part, whole))
            print(f"mock files: {tmp}")
            return 0
        engine = open_folder(root)
        if a.command == "freeze":
            if a.main or not whole:
                raise Halt("freeze looks at the whole pilot: use neither --main nor -n")
            show(freeze(root, engine, a.root / "main"))
        elif a.command == "sheet":
            if not a.main:
                raise Halt("the sheet is made from the main run: add --main")
            show(write_sheet(root, engine, models))
        elif a.command == "report":
            if a.main and (why := freeze_problem()):
                print(f"NOTE: {why}", file=sys.stderr)
            show(report(root, engine, part, whole, models))
        elif a.command == "accept-change":
            with run_lock(root):
                show({"sessions": [x for r in runners(root).values() if (x := r.accept_change())], "notes": engine.accept_change(), "now": engine.pins()})
        elif not a.send:
            print("This calls ARC (free; VPN must be on). Add --send to go ahead.")
            show(sizes(part, models))
            return 2
        elif a.main and (why := freeze_problem()):
            raise Halt(f"main run refused: {why}")
        else:
            frozen = load_freeze() if a.main else None
            with run_lock(root):
                append_jsonl(root / "manifest.jsonl", pilot.manifest(providers.ARC))
                # a new ping at every start: is the VPN on, and has a model been renamed?
                engine.run_patiently([replace(c, id=f"{c.id}/{time.time_ns()}") for c in pilot.ping_calls(engine.models)], 4)
                show(engine.pins())
                check(engine, a.parallel, frozen)
                run_sessions(root, part, a.parallel, arc_client, a.n, models=models)
                run_notes(engine, pick(root, part, models), a.parallel, a.main)
                show(report(root, engine, part, whole, models))
    except KeyboardInterrupt:
        print("STOPPED by hand. Nothing is lost. Run the same command again to go on.", file=sys.stderr)
        return 130
    except (Halt, RuntimeError) as e:
        hint = "ARC changed a model. To go on, on record: accept-change, then the same command." if "provider now returns" in str(e) or "server changed" in str(e) \
            else "Nothing is lost. Fix the cause and run the same command again."
        print(f"STOPPED: {e}\n{hint}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
