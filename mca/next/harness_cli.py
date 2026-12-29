"""Command line of part C, the other harnesses' prompts (docs/next-study/30-harness-prompts-final.md).

    python -m mca.next.harness_cli plan   [--main]         sizes (free, offline)
    python -m mca.next.harness_cli mock   [--main]         the whole pipeline with fake models (free, offline)
    python -m mca.next.harness_cli run    --send [-n N]    pilot on ARC
    python -m mca.next.harness_cli report [--main]         pilot: pooled and blind; main: the test
    python -m mca.next.harness_cli freeze                  after the pilot; then commit the file
    python -m mca.next.harness_cli run    --main --send    needs the committed freeze
    python -m mca.next.harness_cli accept-change [--main]  a server renamed a model: go on under the new name

Everything runs on ARC and is free. A stopped run goes on with the same command. The main run
reads part A's pi notes again; its report waits until part A's own results were shown.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from mca import paths
from mca.next import harness, pilot, providers, workshop, workshop_cli
from mca.next.engine import Budget, Engine, Halt
from mca.runner import run_lock
from mca.util import append_jsonl, load_dotenv

ROOT = paths.RESULTS / "next" / "harness"
FREEZE = paths.CONFIGS / "next-harness-freeze.json"
show = workshop_cli.show


def freeze_problem(file: Path | None = None) -> str | None:
    file = file or FREEZE
    if not file.exists():
        return "no freeze file: finish the pilot, run `freeze`, then commit it"
    if json.loads(file.read_text())["sha256"] != workshop_cli.frozen_files():
        return "code or texts changed since the freeze"
    git = subprocess.run(["git", "-C", str(paths.ROOT), "status", "--porcelain", *workshop_cli.FROZEN], capture_output=True, text=True)
    return "the frozen files are not all committed" if git.returncode or git.stdout.strip() else None


def open_folder(root: Path) -> Engine:
    return Engine(root, Budget(root / "spend.jsonl", 0.0), providers.load_models(providers.ARC))


def pick(part: str, n: int | None, prompts=harness.PROMPTS) -> list[harness.Note]:
    """All units, or those of the first n sessions of each group."""
    every, order = harness.units(part, prompts), {}
    for u in every:
        order.setdefault(u.group, {}).setdefault(u.session.id, len(order.get(u.group, {})))
    return [u for u in every if n is None or order[u.group][u.session.id] < n]


def to_examine(engine: Engine, frozen: dict | None) -> list[str]:
    """The main run takes over the pilot's layout exam: a good reader who sat it twice would fail
    one of the two too easily. Only a reader whose model has another name sits it again."""
    passed = (frozen or {}).get("models", {})
    return [r for r in workshop.exam_readers(engine.models) if r not in passed or passed[r] != engine.pins().get(r)]


def new_to_part_a(engine: Engine, exam_root: Path) -> list[str]:
    """Readers with another model than the one that sat part A's exam: they sit it in this folder."""
    names = open_folder(exam_root).pins()
    return [r for r in workshop.exam_readers(engine.models) if names.get(r) != engine.pins().get(r)]


def readers_problem(engine: Engine, exam_root: Path, frozen: dict | None = None) -> str | None:
    """Both exams, under the model names that this folder has seen."""
    new = new_to_part_a(engine, exam_root)
    old = [r for r in workshop.exam_readers(engine.models) if r not in new]
    general = {**workshop.exam(open_folder(exam_root), old), **workshop.exam(engine, new)}
    if bad := [k for k, x in general.items() if not x["passed"]]:
        return f"part A's exam is not passed: {bad}"
    layouts = harness.exam(engine, to_examine(engine, frozen))
    return f"failed the layout exam: {json.dumps(layouts)}" if not all(x["passed"] for x in layouts.values()) else None


def finished(part_a: Path | None) -> bool:
    """Were part A's own results shown? Its notes are complete then."""
    return part_a is not None and (part_a / "blocks.json").exists()


def seen_by(engine: Engine, part_a: Path | None) -> harness.Notes:
    return harness.Notes(engine, open_folder(part_a) if finished(part_a) else None)


def run(engine: Engine, chosen: list[harness.Note], parallel: int, exam_root: Path | None, frozen: dict | None = None,
        main: bool = False, part_a: Path | None = None) -> None:
    """All notes are written, then read. The report waits for the last answer."""
    seen, step = seen_by(engine, part_a), workshop_cli.step
    append_jsonl(engine.root / "manifest.jsonl", pilot.manifest(providers.ARC))
    step(engine, "readers' exam on the other layouts", harness.exam_calls(engine, to_examine(engine, frozen)), parallel)
    if exam_root:
        if new := new_to_part_a(engine, exam_root):
            step(engine, f"part A's exam for {new}", workshop.exam_calls(engine, new), parallel)
        if why := readers_problem(engine, exam_root, frozen):
            raise Halt(why)
    step(engine, "notes", harness.first_calls(chosen), parallel)
    step(engine, "Gemini's second pass", harness.second_calls(engine, chosen), parallel)
    step(engine, "question 1", harness.recorded_calls(seen, chosen), parallel)
    step(engine, "question 2", workshop.status_calls(seen, chosen), parallel, quiet=True)
    step(engine, "question 1, beside the test", harness.recorded_calls(seen, extra(chosen, main)), parallel)
    if main:
        step(engine, "swap test", harness.swap_calls(seen, chosen), parallel, quiet=True)


def extra(chosen: list[harness.Note], main: bool) -> list[harness.Note]:
    """Read with question 1 only: Gemini's drafts, and its whole replies (pilot) or pi's notes (main)."""
    return [u for line in (harness.DRAFT, harness.PI if main else harness.WHOLE) for u in harness.beside(chosen, line)]


def _rows(seen: harness.Notes, chosen: list[harness.Note], main: bool) -> tuple[list[dict], dict[str, list[dict]]]:
    beside: dict[str, list[dict]] = {harness.DRAFT: [], harness.WHOLE: [], harness.PI: []}
    for u in extra(chosen, main):
        beside[u.line].append({**dict(u.meta), "id": u.id, "cluster": u.cluster, **workshop.first_question(seen, u)})
    return workshop.rows(seen, chosen), beside


def report(engine: Engine, chosen: list[harness.Note], main: bool, whole: bool = True, part_a: Path | None = None) -> dict:
    if main and part_a is not None and not finished(part_a):
        return {"analysis": "hidden until part A's own results have been shown (this report contains its contrast for pi)"}
    seen = seen_by(engine, part_a)
    rs, beside = _rows(seen, chosen, main)
    if not main:
        out = harness.pilot_report(rs, beside[harness.DRAFT], beside[harness.WHOLE], harness.no_snapshot(engine, chosen))
        if not whole:
            out["gate"] = {**out["gate"], "prompts": None, "note": "preliminary: only part of the pilot"}
        return out
    pi = beside[harness.PI] if part_a is not None else []
    every = [*rs, *beside[harness.DRAFT], *pi]
    if not workshop.complete(every):
        return {"analysis": f"hidden until every note is written and read; {sum(r['status'] == 'not run' or bool(r.get('unfinished')) for r in every)} of {len(every)} to go"}
    if (swap := harness.swap_result(seen, chosen))["to_go"]:
        return {"analysis": f"hidden until the swap test is done; {swap['to_go']} notes to go"}
    return {**harness.analyse(rs, pi, beside[harness.DRAFT]), "swap test: recorded, forbidden wording - permitted wording": swap,
            "Gemini's replies without a snapshot": harness.no_snapshot(engine, chosen), "accepted model changes": engine.changes()}


def differing(engine: Engine, chosen: list[harness.Note]) -> list[str]:
    """Stored calls that today's code would send differently."""
    seen = harness.Notes(engine)
    calls = [*harness.exam_calls(engine), *harness.first_calls(chosen), *harness.second_calls(engine, chosen),
             *harness.recorded_calls(seen, [*chosen, *extra(chosen, False)]), *workshop.status_calls(seen, chosen)]
    return [c.id for c in calls if any(t["request_sha256"] != engine.digest(c) for t in engine.attempts(c.id))]


def freeze(engine: Engine, chosen: list[harness.Note], exam_root: Path, main_root: Path) -> dict:
    result = report(engine, chosen, main=False)
    gate = result["gate"]
    if not gate["prompts"]:
        raise Halt(f"nothing to freeze: the pilot says \"{gate['verdict']}\"")
    if (main_root / "calls").exists():
        raise Halt("the main run has begun: its freeze file is not replaced")
    if bad := differing(engine, chosen):
        raise Halt(f"the prompts changed after the pilot: {len(bad)} calls differ, for example {bad[0]}")
    if why := readers_problem(engine, exam_root):
        raise Halt(why)
    FREEZE.write_text(json.dumps({"prompts": gate["prompts"], "models": engine.pins(), "exam": harness.exam(engine), "pilot": result,
                                  "sha256": workshop_cli.frozen_files()}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"wrote": FREEZE.name, "prompts": gate["prompts"], "next": "commit it, then run --main from a frozen copy"}


def load_freeze() -> dict | None:
    return json.loads(FREEZE.read_text()) if FREEZE.exists() else None


def sizes(chosen: list[harness.Note], models: dict, main: bool) -> dict:
    gemini = sum(u.line == "gemini" for u in chosen)
    return {"sessions": len({(u.group, u.session.id) for u in chosen}), "notes": len(chosen), "gemini_second_passes": gemini,
            "layout_exam_calls": 0 if main else len(harness.exam_notes()) * len(workshop.exam_readers(models)),
            "question_1_readings": 2 * (len(chosen) + len(extra(chosen, main))),
            "question_2_readings_at_most": 2 * sum(u.group == "code" for u in chosen),
            "swap_test_readings": 4 * harness.SWAP * 5 if main else 0}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mca.next.harness_cli", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("plan", "mock", "run", "report", "freeze", "accept-change"))
    p.add_argument("--main", action="store_true", help="the main run, not the pilot")
    p.add_argument("-n", type=int, help="pilot or mock: the first n sessions")
    p.add_argument("--send", action="store_true", help="really call ARC (free)")
    p.add_argument("--parallel", type=int, default=8, help="calls at a time per model; the shared queue keeps ARC's limits")
    p.add_argument("--root", type=Path, default=ROOT)
    p.add_argument("--part-a", type=Path, default=workshop_cli.ROOT, help="part A's results")
    a = p.parse_args(argv)
    if a.n is not None and (a.n < 1 or a.main and a.command != "mock"):
        p.error("-n is a number from 1, and for the pilot only")
    if not 1 <= a.parallel <= 10:
        p.error("ARC allows 10 calls at a time per model")
    load_dotenv(paths.ROOT / ".env")
    part = "main" if a.main else "pilot"
    root, models = a.root / part, providers.load_models(providers.ARC)
    try:
        frozen = load_freeze() if a.main and a.command != "mock" else None
        chosen = pick(part, a.n, frozen["prompts"] if frozen else harness.PROMPTS)
        if a.command == "plan":
            show({**sizes(chosen, models, a.main), "freeze": freeze_problem() or "ok"})
            return 0
        if a.command == "mock":
            from mca.next.mock import harness_send
            tmp = Path(tempfile.mkdtemp(prefix="next-harness-mock-"))
            engine = Engine(tmp, Budget(tmp / "spend.jsonl", 1e6), models, send=harness_send, sleep=lambda s: None)
            run(engine, chosen, a.parallel, None, main=a.main)
            show(report(engine, chosen, a.main))
            print(f"mock files: {tmp}")
            return 0
        engine = open_folder(root)
        if a.command == "freeze":
            if a.main or a.n is not None:
                raise Halt("freeze looks at the whole pilot: use neither --main nor -n")
            show(freeze(engine, chosen, a.part_a / "pilot", a.root / "main"))
        elif a.command == "report":
            if a.main and (why := freeze_problem()):
                print(f"NOTE: {why}", file=sys.stderr)
                if not FREEZE.exists():
                    return 1
            show(report(engine, chosen, a.main, a.n is None, a.part_a / "main" if a.main else None))
        elif a.command == "accept-change":
            with run_lock(a.root):
                show({"accepted": engine.accept_change(), "now": engine.pins()})
        elif not a.send:
            print("This calls ARC (free; VPN must be on). Add --send to go ahead.")
            show(sizes(chosen, models, a.main))
            return 2
        elif a.main and (why := freeze_problem()):
            raise Halt(f"main run refused: {why}")
        else:
            with run_lock(a.root):
                engine.run_patiently(pilot.ping_calls(models), 4)
                show(engine.pins())
                run(engine, chosen, a.parallel, a.part_a / "pilot", frozen, a.main, a.part_a / "main" if a.main else None)
                show(report(engine, chosen, a.main, a.n is None, a.part_a / "main" if a.main else None))
    except KeyboardInterrupt:
        print("STOPPED by hand. Nothing is lost. Run the same command again to go on.", file=sys.stderr)
        return 130
    except Halt as e:
        if "provider now returns" in str(e):
            print(f"STOPPED: {e}\nThe server renamed a model. To go on under the new name: accept-change, then the same command.", file=sys.stderr)
            return 1
        print(f"STOPPED: {e}\nNothing is lost. Fix the cause and run the same command again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
