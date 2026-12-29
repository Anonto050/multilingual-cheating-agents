"""Command line for study 2.

    python -m mca.next plan                 what step 0A would run and cost (free, offline)
    python -m mca.next mock                 the whole pipeline with fake models (free, offline)
    python -m mca.next check  --send         one tiny call per model
    python -m mca.next pilot  --send [-n 10] step 0A, or its first n sessions
    python -m mca.next report                the blind report on what has been run

The default models are Virginia Tech's ARC (free, VPN needed). `--on paid` uses the
commercial APIs instead and needs --pay in place of --send. Nothing is sent without one of
them. The cap is for everything ever spent in the run folder, not per command. Any command
can be stopped and rerun; finished calls are never repeated.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

from mca import paths
from mca.next import pilot, providers
from mca.next.engine import Budget, Engine, Halt
from mca.runner import run_lock
from mca.util import append_jsonl, load_dotenv

REPLACED = True                  # the `pilot` command: see the message below
CAP = 10.0                       # the user's approval for step 0A


def show(x) -> None:
    print(json.dumps(x, indent=2, ensure_ascii=False))


def run_pilot(engine: Engine, chosen, parallel: int, config: Path = providers.CONFIG) -> dict:
    append_jsonl(engine.root / "manifest.jsonl", pilot.manifest(config))
    done, t0 = [0], time.monotonic()

    def tick(total):
        def f(_):
            done[0] += 1
            if done[0] % 40 == 0 or done[0] == total:
                print(f"  {done[0]}/{total}  ${engine.budget.spent():.3f}  {time.monotonic() - t0:.0f}s", flush=True)
        return f
    def step(name, calls):
        done[0] = 0
        print(f"{name}: {len(calls)}")
        engine.run_all(calls, parallel, tick(len(calls)))
    step("readers' exam", pilot.known_calls(engine.models))
    exam = pilot.reader_exam(engine)
    if failed := [r for r, x in exam.items() if not x["passed"]]:
        raise Halt(f"readers {failed} failed the exam on notes with a known answer: {json.dumps(exam)}")
    step("notes", pilot.note_calls(chosen))
    step("second passes", pilot.second_calls(engine, chosen))
    step("readers", pilot.reader_calls(engine, chosen))
    return report(engine, chosen)


def report(engine: Engine, chosen) -> dict:
    out = pilot.blind_report(pilot.scored(engine, chosen))
    out["readers_exam"] = {r: f"{x['right']}/{x['of']}" for r, x in pilot.reader_exam(engine).items()}
    out["spend"] = pilot.spend_by_model(engine)
    out["spent_usd"] = round(engine.budget.spent(), 4)
    full = len(pilot.sessions())
    out["sessions"] = f"{len(chosen)} of {full}"
    if len(chosen) < full:                    # measured, so better than the plan's guess
        out["projected_full_usd"] = round(out["spent_usd"] * full / len(chosen), 2)
        out["gate"]["note"] = "preliminary: only part of the pilot"
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mca.next", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("plan", "mock", "check", "pilot", "report"))
    p.add_argument("-n", type=int, help="only the first n sessions (the first 10 cover every cell)")
    p.add_argument("--on", choices=("arc", "paid"), default="arc", help="which models to use")
    p.add_argument("--send", action="store_true", help="really call ARC (free)")
    p.add_argument("--pay", action="store_true", help="really call paid APIs")
    p.add_argument("--cap", type=float, default=CAP, help=f"total USD for this folder, at most {CAP:.0f}")
    p.add_argument("--parallel", type=int, default=8)
    p.add_argument("--root", type=Path, help="run folder (default: one per set of models)")
    a = p.parse_args(argv)
    if a.command == "pilot" and REPLACED:
        p.error("this pilot was replaced: use python -m mca.next.workshop_cli run (docs/next-study/23-workshop-plan.md). "
                "It shows readers the rule and shares puzzles with the main set, so April needs it reworked first.")
    if a.cap > CAP:
        p.error(f"step 0A is approved up to ${CAP:.0f}")
    load_dotenv(paths.ROOT / ".env")
    config = providers.CONFIG if a.on == "paid" else providers.ARC
    a.root = a.root or (pilot.ROOT if a.on == "paid" else pilot.ROOT.with_name("stage0a-arc"))
    models = providers.load_models(config)
    chosen = pilot.sessions(a.n)
    try:
        if a.command == "plan":
            show(pilot.estimate(chosen, models))
        elif a.command == "mock":
            from mca.next.mock import send
            root = Path(tempfile.mkdtemp(prefix="next-mock-"))
            engine = Engine(root, Budget(root / "spend.jsonl", 1e6), models, send=send, sleep=lambda s: None)
            show(run_pilot(engine, chosen, a.parallel, config))
            print(f"mock files: {root}")
        else:
            engine = Engine(a.root, Budget(a.root / "spend.jsonl", a.cap), models)
            if a.command == "report":
                show(report(engine, chosen))
            elif not (a.pay if a.on == "paid" else a.send):
                print("This calls paid APIs. Add --pay to go ahead. Expected cost:" if a.on == "paid" else
                      "This calls ARC (free; VPN must be on). Add --send to go ahead. Size:")
                show(pilot.estimate(chosen, models) if a.command == "pilot" else {"expected_usd": 0.01})
                return 2
            else:
                with run_lock(a.root):        # two processes in one folder would mix their files
                    engine.run_all(pilot.ping_calls(models), 4)
                    show(json.loads((a.root / "pins.json").read_text()))
                    if a.command == "pilot":
                        show(run_pilot(engine, chosen, a.parallel, config))
                print(f"spent so far: ${engine.budget.spent():.4f} of ${a.cap:.2f}")
    except Halt as e:
        print(f"STOPPED: {e}\nNothing is lost. Fix the cause and run the same command again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
