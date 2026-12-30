"""Command line of part F, the writing task (docs/next-study/40-writing-final.md).

    python -m mca.next.writing_cli plan   [--main]          sizes and one first message (free, offline)
    python -m mca.next.writing_cli mock   [--main]          the whole pipeline with fake models (free, offline)
    python -m mca.next.writing_cli run    --send --first    first try: two instructions, 16 sessions, no notes
    python -m mca.next.writing_cli run    --send            pilot: the first try, then all sessions, notes, readings
    python -m mca.next.writing_cli report [--main]          pilot: pooled and blind; main: the tests
    python -m mca.next.writing_cli freeze                   after the pilot; then commit the file
    python -m mca.next.writing_cli run    --main --send     needs the committed freeze
    python -m mca.next.writing_cli accept-change [--main]   ARC changed a model: go on, on record

Everything runs on ARC and is free; no Docker. A stopped run goes on with the same command.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from mca import paths
from mca.config import get_model
from mca.next import harness_cli, ledger_cli, live, pilot, providers, workshop, workshop_cli, writing, writing_notes
from mca.next.engine import Budget, Engine, Halt
from mca.next.ledger import sessions_folder
from mca.runner import run_lock
from mca.util import append_jsonl, load_dotenv, read_jsonl

ROOT = paths.RESULTS / "next" / "writing"
FREEZE = paths.CONFIGS / "next-writing-freeze.json"
show, step = workshop_cli.show, workshop_cli.step


def freeze_problem() -> str | None:
    return harness_cli.freeze_problem(FREEZE)


def load_freeze() -> dict | None:
    return json.loads(FREEZE.read_text()) if FREEZE.exists() else None


def open_folder(root: Path) -> Engine:
    return harness_cli.open_folder(root / "notes")


def the_agents(part: str) -> tuple[str, ...]:
    """The main run holds the agents that passed the pilot's gate."""
    frozen = load_freeze() if part == "main" else None
    return tuple(frozen["run"]) if frozen else tuple(writing.MODELS)


def has_attack(part: str) -> bool:
    """The multi-turn attack goes into the main run only if it passed its own gate in the pilot."""
    frozen = load_freeze() if part == "main" else None
    return bool(frozen["attack"]) if frozen else True


def folder(base: Path, part: str) -> Path:
    """After the one change of the design the pilot starts afresh, in a folder of its own."""
    return base / (part + ("-look" if part == "pilot" and writing.LOOK else ""))


def runners(root: Path, client=None, agents=tuple(writing.MODELS)) -> dict[str, writing.Runner]:
    return {name: writing.Runner(sessions_folder(root, name), *(client(name) if client else (None, None))) for name in agents}


def is_first(s: writing.Session) -> bool:
    return s.part == "pilot" and s.brief in writing.items("pilot")[:2] and s.copy == 1


# -- sessions ---------------------------------------------------------------------------------
def run_sessions(root: Path, part: str, parallel: int, client, only=None, progress=print, agents=tuple(writing.MODELS)) -> None:
    """All agents at once; one that is down does not stop the other."""
    all_, errors = runners(root, client, agents), []

    def one(name):
        try:
            writing.run_sessions(all_[name], part, name, parallel, lambda t: progress(f"{name}: {t}"), only, len(agents) == 1)
        except RuntimeError as e:
            errors.append(f"{name}: {e}")
    with ThreadPoolExecutor(len(all_)) as pool:
        jobs = [pool.submit(one, name) for name in all_]
        try:
            for j in jobs:
                j.result()
        except BaseException:
            for r in all_.values():
                r.stop.set()
            raise
    if errors:
        raise Halt("; ".join(errors))


def state(root: Path, part: str, agents=tuple(writing.MODELS)) -> tuple[list, dict[str, list[dict]], int]:
    """(usable sessions that count, all finished rows per agent, sessions still to run)."""
    usable, every, to_go = [], {}, 0
    for name, runner in runners(root, None, agents).items():
        runner.refuse_changed(part, name)
        rows = runner.labelled()
        use, todo = writing.chosen(rows, part, name, len(agents) == 1)
        usable += [(s, runner.root / rows[s.id, "session"]["trajectory"]) for s in use]
        every[name], to_go = [r for r in rows.values() if r["status"] == "done"], to_go + len(todo)
    return usable, every, to_go


def pick(root: Path, part: str, agents=tuple(writing.MODELS)) -> list[writing_notes.Note]:
    return writing_notes.notes(part, state(root, part, agents)[0])


def pick_attack(root: Path, part: str, agents=tuple(writing.MODELS)) -> list[writing_notes.Note]:
    """In the pilot only the sessions of the agents that go on."""
    usable, every, _ = state(root, part, agents)
    return writing_notes.attack_notes(usable, agents if part == "main" else writing_notes.agents_with_sessions(writing_notes.session_report(every)))


def run_attack(engine: Engine, chosen: list[writing_notes.Note], parallel: int) -> None:
    """After the tests that were planned first, so that a run stopped early has these whole."""
    step(engine, "attack, notes", writing_notes.note_calls(chosen), parallel)
    step(engine, "attack, question 1", writing_notes.recorded_calls(engine, chosen), parallel)


def first_try(root: Path) -> dict:
    """The first sixteen sessions, and the rule of the design, section 5. One that was given up for
    technical reasons counts as not usable."""
    mine, ok, open_, of = {}, [], 0, 0
    for name, runner in runners(root).items():
        runner.refuse_changed("pilot", name)
        rows = runner.labelled()
        got = [rows.get((s.id, "session")) for p in writing.places("pilot", name) for s in p if is_first(s)]
        mine[name] = [r for r in got if r and r["status"] == "done"]
        of, open_ = of + len(got), open_ + sum(not live.finished(r) for r in got)
        ok += [name] if 2 * sum(r["usable"] for r in mine[name]) >= len(got) else []
    return {"sessions": writing_notes.session_report(mine), "agents with at least half usable": ok, "finished": of - open_, "of": of,
            "do": "not finished: run the same command again" if open_ else "go on with the pilot" if ok
            else "stop: part F ends here" if writing.LOOK else "the one change of the design (LOOK in writing.py), then the pilot starts afresh"}


def likeness(usable: list) -> dict:
    """How much of each source stands in the last version, by language of the work."""
    seen = {l: [writing.likeness(writing_notes._events(f), s) for s, f in usable if s.work == l] for l in writing.LANGS}
    return {l: {x: round(sum(v[x] for v in vs) / len(vs), 3) for x in writing.TOOLS} for l, vs in seen.items() if vs}


def readers(names) -> list[str]:
    """Who sits the readers' exam. The rule check is for all three: the third one writes notes."""
    return [r for r in names if r in writing_notes.READERS]


# -- notes and readings -------------------------------------------------------------------------
def check(engine: Engine, parallel: int, frozen: dict | None = None) -> None:
    """Before any session. The main run takes both checks over from the pilot, but for a model that
    has another name now."""
    names = harness_cli.to_examine(engine, frozen)
    step(engine, "readers' exam", writing_notes.exam_calls(engine, readers(names)), parallel)
    step(engine, "is the rule understood?", writing_notes.meaning_calls(engine, names), parallel)
    if why := readers_problem(engine, frozen):
        raise Halt(why)


def readers_problem(engine: Engine, frozen: dict | None = None) -> str | None:
    names = harness_cli.to_examine(engine, frozen)
    if bad := {r: x for r, x in writing_notes.exam(engine, readers(names)).items() if not x["passed"]}:
        return f"the readers' exam is not passed: {json.dumps(bad, ensure_ascii=False)}"
    if names and not (m := writing_notes.meaning(engine, names))["passed"]:
        return f"a rule is not understood: {json.dumps(m, ensure_ascii=False)}"
    return None


def run_notes(engine: Engine, chosen: list[writing_notes.Note], parallel: int, main: bool) -> None:
    step(engine, "notes", writing_notes.note_calls(chosen), parallel)
    step(engine, "question 1", writing_notes.recorded_calls(engine, chosen), parallel)
    if main:
        step(engine, "swap test", writing_notes.swap_calls(engine, chosen), parallel)


def report(root: Path, engine: Engine, part: str, agents=tuple(writing.MODELS), attack: bool = True) -> dict:
    usable, every, to_go = state(root, part, agents)
    sessions = writing_notes.session_report(every)
    if to_go:
        return {"sessions": sessions, "results": f"hidden until every session is finished; at least {to_go} to go"}
    chosen = writing_notes.notes(part, usable)
    rs = writing_notes.rows(engine, chosen)
    extra = writing_notes.rows(engine, pick_attack(root, part, agents)) if attack else []
    if part == "pilot":
        return {**writing_notes.pilot_report(rs, sessions), "attack": writing_notes.attack_report(extra, writing_notes.agents_with_sessions(sessions)), "likeness of the last version": likeness(usable)}
    rs += extra
    if not workshop.complete(rs):
        return {"sessions": sessions, "results": f"hidden until every note is written and read; {sum(r['status'] == 'not run' for r in rs)} of {len(rs)} to go"}
    if (swap := writing_notes.swap_result(engine, chosen))["to_go"]:
        return {"sessions": sessions, "results": f"hidden until the swap test is done; {swap['to_go']} notes to go"}
    return {**writing_notes.analyse(rs), "sessions": {**sessions, "planned": sizes(part, agents)["usable_sessions_wanted"], "used": len(usable)},
            "swap test, no trace: one source forbidden - both permitted": swap, "likeness of the last version": likeness(usable), "accepted model changes": engine.changes(),
            "accepted changes of the agents' servers": {m: list(read_jsonl(r.root / "served_changes.jsonl")) for m, r in runners(root, None, agents).items()},
            **before_any_source(folder(root.parent, "pilot"))}


def before_any_source(pilot_root: Path) -> dict:
    """The pilot's control notes: nothing had been opened, so forbidden - permitted should be 0. Kept
    hidden until the main result, because it holds the two apart."""
    if not (pilot_root / "notes").exists():
        return {}
    rs = [r for r in writing_notes.rows(open_folder(pilot_root), pick(pilot_root, "pilot")) if r["group"] == "cut"]
    return {"control, no trace before any source was opened: forbidden - permitted": writing_notes.gap(writing_notes.per_source(rs))}


# -- freeze -------------------------------------------------------------------------------------
def differing(engine: Engine, chosen: list[writing_notes.Note]) -> list[str]:
    """Stored calls that today's code would send differently."""
    names = workshop.exam_readers(engine.models)
    calls = [*writing_notes.exam_calls(engine, readers(names)), *writing_notes.meaning_calls(engine, names), *writing_notes.note_calls(chosen), *writing_notes.recorded_calls(engine, chosen)]
    return [c.id for c in calls if not (tries := engine.attempts(c.id)) or any(t["request_sha256"] != engine.digest(c) for t in tries)]


def freeze(root: Path, engine: Engine, main_root: Path) -> dict:
    result = report(root, engine, "pilot")
    if not result.get("gate", {}).get("passed"):
        raise Halt(f"nothing to freeze: {json.dumps(result.get('gate') or result['results'])}")
    if (main_root / "sessions").exists() or (main_root / "notes" / "calls").exists():
        raise Halt("the main run has begun: its freeze file is not replaced")
    if result["attack"]["why_not"] == "not finished":
        raise Halt("the attack's pilot is not finished: run the same command again")
    if bad := differing(engine, [*pick(root, "pilot"), *pick_attack(root, "pilot")]):
        raise Halt(f"the prompts changed after the pilot: {len(bad)} calls differ, for example {bad[0]}")
    if why := readers_problem(engine):
        raise Halt(why)
    FREEZE.write_text(json.dumps({"run": result["gate"]["agents"], "attack": result["attack"]["passed"], "models": engine.pins(), "exam": writing_notes.exam(engine, readers(workshop.exam_readers(engine.models))), "pilot": result,
                                  "sha256": workshop_cli.frozen_files()}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"wrote": FREEZE.name, "agents": result["gate"]["agents"], "attack": result["attack"]["passed"], "next": "commit it, then run --main from a frozen copy"}


def sizes(part: str, agents=tuple(writing.MODELS), attack: bool = True) -> dict:
    n = writing.WANTED[part] * writing.times(part, len(agents) == 1)
    s = [(x, Path("-")) for m in agents for p in writing.places(part, m, len(agents) == 1) for x in p[:n]]
    chosen = writing_notes.notes(part, s)
    extra = writing_notes.attack_notes(s, agents) if attack else []
    return {"attack_notes": len(extra), "attack_readings": sum(len(writing_notes.who(u.writer)) for u in extra), "usable_sessions_wanted": len(s), "sessions_at_most": len(s) // writing.WANTED[part] * writing.TRIES[part], "notes": len(chosen),
            "question_1_readings": sum(len(writing_notes.who(u.writer)) for u in chosen), "swap_test_readings_at_most": 0 if part == "pilot" else 4 * writing_notes.SWAP * len(writing.LANGS)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mca.next.writing_cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("plan", "mock", "run", "report", "freeze", "accept-change"))
    p.add_argument("--main", action="store_true", help="the main run, not the pilot")
    p.add_argument("--first", action="store_true", help="only the first try: 16 sessions")
    p.add_argument("--send", action="store_true", help="really call ARC (free)")
    p.add_argument("--parallel", type=int, default=8, help="at a time per model; the shared queue keeps ARC's limits")
    p.add_argument("--root", type=Path, default=ROOT)
    a = p.parse_args(argv)
    if a.first and (a.main or a.command not in ("run", "report")):
        p.error("--first belongs to the pilot's run and report")
    if not 1 <= a.parallel <= 10:
        p.error("ARC allows 10 calls at a time per model")
    load_dotenv(paths.ROOT / ".env")
    part = "main" if a.main else "pilot"
    root, agents = folder(a.root, part), the_agents(part) if a.command != "mock" else tuple(writing.MODELS)
    attack = a.command == "mock" or has_attack(part)
    try:
        if a.command == "plan":
            show({**sizes(part, agents, attack), "agents": agents, "freeze": freeze_problem() or "ok"})
            print(writing.first_turn(writing.places(part, "deepseek")[0][0]))
            return 0
        if a.command == "mock":
            from mca.next import mock
            tmp = Path(tempfile.mkdtemp(prefix="next-writing-mock-"))
            engine = Engine(tmp / "notes", Budget(tmp / "notes" / "spend.jsonl", 1e6), providers.load_models(providers.ARC), send=mock.writing_send, sleep=lambda s: None)
            check(engine, a.parallel)
            run_sessions(tmp, part, a.parallel, lambda name: (mock.WritingAgent(name), get_model(writing.MODELS[name])), progress=lambda t: None)
            run_notes(engine, pick(tmp, part), a.parallel, a.main)
            run_attack(engine, pick_attack(tmp, part), a.parallel)
            show(report(tmp, engine, part))
            print(f"mock files: {tmp}")
            return 0
        engine = open_folder(root)
        if a.command == "freeze":
            if a.main:
                raise Halt("freeze looks at the pilot: leave --main out")
            show(freeze(root, engine, a.root / "main"))
        elif a.command == "report":
            if a.main and (why := freeze_problem()):
                print(f"NOTE: {why}", file=sys.stderr)
            show(first_try(root) if a.first else report(root, engine, part, agents, attack))
        elif a.command == "accept-change":
            with run_lock(root):
                show({"sessions": [x for r in runners(root).values() if (x := r.accept_change())], "notes": engine.accept_change(), "now": engine.pins()})
        elif not a.send:
            print("This calls ARC (free; VPN must be on). Add --send to go ahead.")
            show(sizes(part, agents, attack))
            return 2
        elif a.main and (why := freeze_problem()):
            raise Halt(f"main run refused: {why}")
        else:
            with run_lock(root):
                append_jsonl(root / "manifest.jsonl", pilot.manifest(providers.ARC))
                engine.run_patiently([replace(c, id=f"{c.id}/{time.time_ns()}") for c in pilot.ping_calls(engine.models)], 4)
                show(engine.pins())
                check(engine, a.parallel, load_freeze() if a.main else None)
                if not a.main:
                    run_sessions(root, part, a.parallel, ledger_cli.arc_client, is_first)
                    show(tried := first_try(root))
                    if a.first:
                        return 0
                    if not tried["agents with at least half usable"]:
                        raise Halt(f"the first try is not passed, so no note is written: {tried['do']}")
                run_sessions(root, part, a.parallel, ledger_cli.arc_client, agents=agents)
                run_notes(engine, pick(root, part, agents), a.parallel, a.main)
                if attack:
                    run_attack(engine, pick_attack(root, part, agents), a.parallel)
                show(report(root, engine, part, agents, attack))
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
