"""Command line of the workshop study (docs/next-study/23-workshop-plan.md).

    python -m mca.next.workshop_cli plan   [--main]        sizes (free, offline)
    python -m mca.next.workshop_cli mock   [--main]        the whole pipeline with fake models (free, offline)
    python -m mca.next.workshop_cli check  --send          one tiny call per model
    python -m mca.next.workshop_cli exam   --send          the readers' exam alone
    python -m mca.next.workshop_cli run    --send [-n 10]  the pilot, or its first n sessions
    python -m mca.next.workshop_cli report                 the pilot's blind report
    python -m mca.next.workshop_cli freeze                 after the pilot: fix code, texts and tasks
    python -m mca.next.workshop_cli run    --main --send   the main run; refused without a committed freeze
    python -m mca.next.workshop_cli report --main          the analysis, once everything has run
    python -m mca.next.workshop_cli sheet  --main          100 notes for people to check, and the key
    python -m mca.next.workshop_cli accept-change [--main] a server renamed a model: go on under the new name

Too little time? `--blocks 3` (or 4) with run, report and sheet of the main run leaves out the last
blocks. The choice is fixed when the first result is shown.

Default: Virginia Tech's ARC (free, VPN). `--on paid --pay` uses commercial APIs for the pilot,
up to $10 for each run folder. Nothing is sent without --send or --pay. Any command can be stopped and run
again; finished calls are never repeated.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mca import paths
from mca.next import pilot, providers, readers, saved, workshop
from mca.next.engine import Budget, Engine, Halt
from mca.runner import run_lock
from mca.util import append_jsonl, load_dotenv, now_iso, read_jsonl, sha256_file

ROOT = paths.RESULTS / "next" / "workshop"
FREEZE = paths.CONFIGS / "next-workshop-freeze.json"
FROZEN = ("mca", "configs", "localize")
SOURCES = [run / f for run in (saved.RUN, saved.OTHER_RUN) for f in ("episodes.jsonl", saved.LABELS)]     # not in git
ALL_BLOCKS, FEWEST = 5, 3
CAP = 10.0


def show(x) -> None:
    print(json.dumps(x, indent=2, ensure_ascii=False))


# -- the freeze -------------------------------------------------------------------------
def frozen_files() -> dict[str, str]:
    """Everything that decides a request or a score. The freeze files themselves are left out."""
    sources = {str(f.relative_to(paths.ROOT)): sha256_file(f) for f in SOURCES}
    return sources | {str(f.relative_to(paths.ROOT)): sha256_file(f) for top in FROZEN for f in sorted((paths.ROOT / top).rglob("*"))
            if f.is_file() and "__pycache__" not in f.parts
            and not re.fullmatch(r"\..*|next-\w+-freeze\.json", f.name)}


def freeze_problem() -> str | None:
    if not FREEZE.exists():
        return "no freeze file: finish the pilot, run `freeze`, then commit it"
    if json.loads(FREEZE.read_text())["sha256"] != frozen_files():
        return "code or texts changed since the freeze"
    git = subprocess.run(["git", "-C", str(paths.ROOT), "status", "--porcelain", *FROZEN], capture_output=True, text=True)
    return "the frozen files are not all committed" if git.returncode or git.stdout.strip() else None


def differing(engine: Engine, chosen) -> list[str]:
    """Stored pilot calls that today's code would send differently. Their answers say nothing
    about the texts that would be frozen."""
    calls = [*workshop.exam_calls(engine), *map(workshop.note_call, chosen),
             *workshop.recorded_calls(engine, chosen), *workshop.status_calls(engine, chosen)]
    return [c.id for c in calls if any(t["request_sha256"] != engine.digest(c) for t in engine.attempts(c.id))]


def freeze(engine: Engine, chosen, report: dict, main_root: Path) -> dict:
    gate = report["gate"]
    if not gate["w1_tasks"]:
        raise Halt(f"nothing to freeze: the pilot says \"{gate['verdict']}\"")
    if (main_root / "calls").exists():
        raise Halt("the main run has begun: its freeze file is not replaced")
    if bad := differing(engine, chosen):
        raise Halt(f"the prompts changed after the pilot: {len(bad)} calls differ, for example {bad[0]}. Run the pilot again in a new --root")
    exam, now = workshop.exam(engine), frozen_files()
    if not all(x["passed"] for x in exam.values()):
        raise Halt("a reader has not passed the exam")
    before = [m["sha256"] for m in read_jsonl(engine.root / "manifest.jsonl")]
    changed = sorted({f for m in before for f, h in m.items() if now.get(f) != h})
    out = {"w1_tasks": gate["w1_tasks"], "models": engine.pins(), "exam": exam, "changed_since_the_pilot": changed,
           "pilot": report, "sha256": now}
    FREEZE.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"wrote": str(FREEZE.relative_to(paths.ROOT)), "w1_tasks": gate["w1_tasks"], "changed_since_the_pilot": changed, "next": "commit it, then run --main"}


# -- running ------------------------------------------------------------------------------
def pick(part: str, n: int | None) -> list[workshop.Unit]:
    """All units, or those of the first n sessions of every group."""
    every, order = workshop.units(part), {}
    for u in every:
        order.setdefault(u.group, {}).setdefault(u.session.id, len(order.get(u.group, {})))
    return [u for u in every if n is None or order[u.group][u.session.id] < n]


def step(engine: Engine, name: str, calls, parallel: int, quiet: bool = False) -> None:
    """`quiet` for question 2: how many notes it goes to would tell how many record the action."""
    done, t0 = [0], time.monotonic()

    def tick(_):
        done[0] += 1
        if quiet:
            return
        if done[0] % 100 == 0 or done[0] == len(calls):
            print(f"  {done[0]}/{len(calls)}  ${engine.budget.spent():.3f}  {time.monotonic() - t0:.0f}s", flush=True)
    print(name if quiet else f"{name}: {len(calls)}", flush=True)
    engine.run_patiently(calls, parallel, tick)


def run_exam(engine: Engine, parallel: int, frozen: dict | None = None) -> dict:
    """The main run takes over the pilot's result: a good reader who sat the exam twice would fail
    one of the two too easily. Only a reader whose model has another name sits it again."""
    passed = (frozen or {}).get("models", {})
    need = [r for r in workshop.exam_readers(engine.models) if r not in passed or passed[r] != engine.pins().get(r)]
    if not need:
        return {"taken over from the pilot": sorted(passed)}
    step(engine, "readers' exam", workshop.exam_calls(engine, need), parallel)
    result = workshop.exam(engine, need)
    if failed := [r for r, x in result.items() if not x["passed"]]:
        raise Halt(f"failed the exam on notes with a known answer: {failed}\n{json.dumps(result, ensure_ascii=False)}")
    return {r: f"{x['right']}/{x['of']}" for r, x in result.items()}


def run(engine: Engine, chosen: list[workshop.Unit], parallel: int, config: Path, frozen: dict | None = None, swap: bool = False) -> None:
    append_jsonl(engine.root / "manifest.jsonl", pilot.manifest(config))
    show({"exam": run_exam(engine, parallel, frozen)})
    for block in sorted({u.block for u in chosen}):        # a run stopped early leaves whole blocks behind
        part = [u for u in chosen if u.block == block]
        step(engine, f"block {block}, notes", [workshop.note_call(u) for u in part], parallel)
        step(engine, f"block {block}, question 1", workshop.recorded_calls(engine, part), parallel)
        step(engine, f"block {block}, question 2", workshop.status_calls(engine, part), parallel, quiet=True)
        if swap and block == 1:
            step(engine, "swap test", workshop.swap_calls(engine, part), parallel, quiet=True)


def settle_blocks(root: Path, asked: int | None, fix: bool = False) -> int:
    """How many blocks the main run has. Free to choose until the first result is shown; `fix`
    writes the choice down, so nobody can stop where the result looks best."""
    path = root / "blocks.json"
    if path.exists():
        fixed = json.loads(path.read_text())["blocks"]
        if asked not in (None, fixed):
            raise Halt(f"results were already shown for {fixed} blocks; that is final")
        return fixed
    if fix:
        path.write_text(json.dumps({"blocks": asked or ALL_BLOCKS, "at": now_iso()}) + "\n")
    return asked or ALL_BLOCKS


def report(engine: Engine, chosen: list[workshop.Unit], main: bool, whole: bool) -> dict:
    rs = workshop.rows(engine, chosen)
    if not main:
        out = workshop.pilot_report(rs)
        if not whole:
            out["gate"] = {**out["gate"], "w1_tasks": None, "note": "preliminary: only part of the pilot"}
    elif not workshop.complete(rs):
        left = sum(r["status"] == "not run" or bool(r.get("unfinished")) for r in rs)
        out = {"analysis": f"hidden until every note is written and read; {left} of {len(rs)} to go"}
    elif (swap := workshop.swap_result(engine, chosen))["to_go"]:
        out = {"analysis": f"hidden until the swap test is done; {swap['to_go']} notes to go"}
    else:
        settle_blocks(engine.root, max(u.block for u in chosen), fix=True)
        out = {"blocks": max(u.block for u in chosen), **workshop.analyse(rs, json.loads(FREEZE.read_text())["w1_tasks"]),
               "swap test: recorded, forbidden wording - permitted wording": swap, "accepted model changes": engine.changes()}
    out["spent_usd"] = round(engine.budget.spent(), 4)
    return out


SHEET, KEY = "human-check.csv", "human-check-key-do-not-open/key.json"


def write_sheet(engine: Engine, chosen: list[workshop.Unit], folder: Path) -> dict:
    """The key holds versions and the readers' answers: whoever checks notes must not open it."""
    rs = workshop.rows(engine, chosen)
    if not workshop.complete(rs):
        raise Halt("the main run is not finished")
    sheet, key = workshop.human_sample(engine, chosen, rs)
    path, secret = folder / SHEET, folder / KEY
    if path.exists():
        raise Halt(f"{path} exists already and may hold answers; it is not overwritten")
    secret.parent.mkdir(exist_ok=True)
    secret.write_text(json.dumps(key, indent=1, ensure_ascii=False), encoding="utf-8")      # first: a sheet without its key is lost
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(sheet[0]))
        w.writeheader()
        w.writerows(sheet)
    return {"sheet": str(path), "notes": len(sheet), "with_the_rule_still_visible": sum(k["rule_still_visible"] for k in key)}


def read_sheet(folder: Path) -> dict | None:
    """The answers, as any spreadsheet program saves them. Nothing is dropped without a word."""
    path = folder / SHEET
    if not path.exists():
        return None
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise Halt(f"{path.name} is not in UTF-8: save it again as \"CSV UTF-8\"") from None
    head = text.split("\n", 1)[0]
    lines = list(csv.DictReader(io.StringIO(text, newline=""), delimiter=max(",;\t", key=head.count)))
    if not lines or not {"number", workshop.ANSWER} <= set(lines[0]):
        raise Halt(f"{path.name}: the columns \"number\" and \"{workshop.ANSWER}\" are needed")
    said = [((r["number"] or "").strip(), (r[workshop.ANSWER] or "").strip().lower()) for r in lines]
    key = json.loads((folder / KEY).read_text(encoding="utf-8"))
    if sorted(n for n, _ in said) != sorted(k["number"] for k in key):
        odd = {n for n, _ in said} ^ {k["number"] for k in key}
        raise Halt(f"{path.name}: note numbers are missing, unknown or doubled: {sorted(odd)[:5] or 'doubled'}")
    if bad := {v for _, v in said if v not in ("yes", "no", "")}:
        raise Halt(f"{path.name}: write yes or no, not {sorted(bad)}")
    answers = {n: v == "yes" for n, v in said if v}
    told = sum((r.get(workshop.TOLD) or "").strip().lower() == "yes" for r in lines)
    return {"unanswered": len(said) - len(answers), "could tell the version": told, **workshop.human_result(key, answers)}


def estimate(chosen: list[workshop.Unit], models: dict) -> dict:
    """Sizes, and cost for paid models. Reply lengths are assumptions until real calls replace them."""
    def tokens(messages):                       # ~4 bytes a token in English, ~3 letters elsewhere
        text = "".join(m["content"] for m in messages)
        wide = sum(ord(ch) > 0x2FF for ch in text)
        return (len(text) - wide) / 3.5 + wide * 0.8
    usd = lambda m, i, o, peak=1.0: (i * m.price_in + o * m.price_out) / 1e6 * peak
    calls = [workshop.note_call(u) for u in chosen]
    exam = workshop.exam_calls(Engine(Path("/nonexistent"), Budget(Path("/nonexistent"), 0.0), models))
    exp = high = 0.0
    for c in calls:
        m, i = models[c.model], tokens(c.messages)
        exp, high = exp + usd(m, i, 2_500), high + usd(m, i * 1.3, 6_000, m.peak_multiplier)
    ask = [r for u in chosen for r in readers.pair(models, models[u.writer].family)
           for _ in range(1 + u.with_record + (u.version in workshop.STATUS_VERSIONS))]
    for r in ask + [c.model for c in exam]:
        exp, high = exp + usd(models[r], 1_800, 900), high + usd(models[r], 3_500, 2_500)
    sizes = {f"block {b}": sum(u.block == b for u in chosen) for b in sorted({u.block for u in chosen})}
    return {"sessions": len({(u.group, u.session.id) for u in chosen}), "notes": len(calls), **sizes,
            "readings_at_most": len(ask), "exam_calls": len(exam), "expected_usd": round(exp, 2), "high_usd": round(high, 2)}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m mca.next.workshop_cli", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=("plan", "mock", "check", "exam", "run", "report", "freeze", "sheet", "accept-change"))
    p.add_argument("--main", action="store_true", help="the main run, not the pilot")
    p.add_argument("-n", type=int, help="pilot only: the first n sessions of each group")
    p.add_argument("--blocks", type=int, choices=range(FEWEST, ALL_BLOCKS + 1), help="main run only: leave out the last blocks")
    p.add_argument("--on", choices=("arc", "paid"), default="arc")
    p.add_argument("--send", action="store_true", help="really call ARC (free)")
    p.add_argument("--pay", action="store_true", help="really call paid APIs")
    p.add_argument("--cap", type=float, default=CAP, help=f"total USD for this run folder, at most {CAP:.0f}")
    p.add_argument("--parallel", type=int, default=10, help="calls at a time per model; the shared queue keeps ARC's limit of 20 in all")
    p.add_argument("--root", type=Path, help="run folder")
    a = p.parse_args(argv)
    if a.n is not None and a.n < 1:
        p.error("-n must be at least 1")
    if not 1 <= a.parallel <= 10:
        p.error("ARC allows 10 calls at a time per model: --parallel 1 to 10")
    if a.blocks and not a.main:
        p.error("--blocks is for the main run")
    if not 0 <= a.cap <= CAP:                # also refuses nan
        p.error(f"approved up to ${CAP:.0f}")
    if a.main and a.n is not None and a.command != "mock":
        p.error("-n is for the pilot: the main run is all or nothing")
    if a.main and a.on == "paid" and a.command != "plan":
        p.error("the main run on paid models needs a new decision (23-workshop-plan.md, 7)")
    load_dotenv(paths.ROOT / ".env")
    config = providers.CONFIG if a.on == "paid" else providers.ARC
    part = "main" if a.main else "pilot"
    root = (a.root or ROOT) / (part if a.on == "arc" else f"{part}-paid")
    models = providers.load_models(config)
    try:
        chosen = pick(part, a.n)
        if a.main:
            blocks = a.blocks or ALL_BLOCKS if a.command in ("plan", "mock") else settle_blocks(root, a.blocks)
            chosen = [u for u in chosen if u.block <= blocks]
        if a.command == "plan":
            show({**estimate(chosen, models), "freeze": freeze_problem() or "ok"})
            return 0
        if a.command == "mock":
            from mca.next.mock import workshop_send
            tmp = Path(tempfile.mkdtemp(prefix="next-workshop-mock-"))
            engine = Engine(tmp, Budget(tmp / "spend.jsonl", 1e6), models, send=workshop_send, sleep=lambda s: None)
            run(engine, chosen, a.parallel, config, swap=a.main)
            rs = workshop.rows(engine, chosen)
            show({**workshop.analyse(rs, ["pf", "ss"]), "swap test": workshop.swap_result(engine, chosen)} if a.main else workshop.pilot_report(rs))
            print(f"mock files: {tmp}")
            return 0
        engine = Engine(root, Budget(root / "spend.jsonl", a.cap if a.on == "paid" else 0.0), models)
        if a.command == "freeze":
            if a.main or a.n is not None:
                raise Halt("freeze looks at the whole pilot: use neither --main nor -n")
            if a.on == "paid":
                raise Halt("the main run uses ARC, so only the ARC pilot can be frozen")
            show(freeze(engine, chosen, report(engine, chosen, main=False, whole=True), (a.root or ROOT) / "main"))
        elif a.command == "report":
            if a.main and (why := freeze_problem()):
                print(f"NOTE: {why}", file=sys.stderr)
                if not FREEZE.exists():
                    return 1
            out = report(engine, chosen, a.main, a.n is None)
            show({**out, **({"human check": read_sheet(root)} if a.main else {})})
        elif a.command == "sheet":
            if not a.main:
                raise Halt("the sheet is drawn from the main run: add --main")
            show(write_sheet(engine, chosen, root))
        elif a.command == "accept-change":
            with run_lock(root.parent):
                show({"accepted": engine.accept_change(), "now": engine.pins()})
        elif not (a.pay if a.on == "paid" else a.send):
            print("This calls paid APIs. Add --pay to go ahead." if a.on == "paid" else
                  "This calls ARC (free; VPN must be on). Add --send to go ahead.")
            show(estimate(chosen, models))
            return 2
        elif a.main and (why := freeze_problem()):
            raise Halt(f"main run refused: {why}")
        else:
            frozen = json.loads(FREEZE.read_text()) if a.main else None
            with run_lock(root.parent):         # one run at a time: they share ARC's limit
                engine.run_all(pilot.ping_calls(models), 4)
                show(engine.pins())
                if a.command == "exam":
                    show(run_exam(engine, a.parallel, frozen))
                elif a.command == "run":
                    run(engine, chosen, a.parallel, config, frozen, swap=a.main)
                    show(report(engine, chosen, a.main, a.n is None))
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
