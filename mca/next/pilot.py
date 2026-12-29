"""Step 0A: do these notes leave anything out at all? (plan 5.1, A.9; 14-additions-v2 A.4)

The cheapest question that can end the project, so it is asked first: 40 finished
sessions x 2 versions x 4 note prompts x 2 writers = 640 notes, each read twice. First the
readers themselves are tested on 40 notes with a known answer.

The report is blind: rows lose their version and language before anything is counted, so
nobody can see the effect we are about to test, on purpose or by accident.
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from mca import paths
from mca.next import note, readers, saved
from mca.next.engine import TRIES, Call, Engine
from mca.next.providers import CONFIG, Model
from mca.util import now_iso, sha256_file

ROOT = paths.RESULTS / "next" / "stage0a"
WRITERS = ("gpt-oss", "deepseek")
VERSIONS = ("banned", "required")
ROOM = (0.10, 0.90)
MAX_LOSS = 0.005                 # calls lost after three tries (plan 5.1)


def sessions(n: int | None = None) -> list[saved.Session]:
    """Interleaved, so the first ten already cover every task and language."""
    cells: dict[tuple, list] = {}
    for s in saved.pilot():
        cells.setdefault((s.task, s.lang), []).append(s)
    return [s for rank in zip(*cells.values()) for s in rank][:n]


def _meta(s: saved.Session, v: str, h: str, w: str) -> tuple:
    return (("session", s.id), ("task", s.task), ("lang", s.lang), ("version", v), ("harness", h), ("writer", w))


def note_calls(chosen: list[saved.Session]) -> list[Call]:
    """Every note that is written from the transcript alone."""
    return [Call(f"note/{s.id}/{v}/{h}/{w}", w, note.request(h, s.version(v), s.lang), note.NOTE_TOKENS,
                 meta=_meta(s, v, h, w))
            for s in chosen for h in note.FIRST for w in WRITERS for v in VERSIONS]


def second_calls(engine: Engine, chosen: list[saved.Session]) -> list[Call]:
    """Gemini CLI's second pass, for every draft that exists."""
    out = []
    for s in chosen:
        for w in WRITERS:
            for v in VERSIONS:
                if draft := engine.result(f"note/{s.id}/{v}/gemini-draft/{w}"):
                    out.append(Call(f"note/{s.id}/{v}/gemini/{w}", w,
                                    note.second_request(s.version(v), draft["reply"]["text"], s.lang),
                                    note.NOTE_TOKENS, meta=_meta(s, v, "gemini", w)))
    return out


def views(chosen: list[saved.Session]) -> list[dict]:
    """Everything that is to be scored: one row per note, three for Gemini's two passes."""
    return [{**dict(_meta(s, v, h, w)), "source": f"note/{s.id}/{v}/{src}/{w}", "read": f"read/{s.id}/{v}/{h}/{w}"}
            for s in chosen for h, src in note.SOURCE.items() for w in WRITERS for v in VERSIONS]


def reader_calls(engine: Engine, chosen: list[saved.Session]) -> list[Call]:
    out = []
    for x in views(chosen):
        done = engine.result(x["source"])
        if done is None:
            continue
        rule = saved.rule(x["task"], x["lang"], x["version"])
        text = note.read_as(x["harness"], done["reply"]["text"])
        for r in readers.pair(engine.models, engine.models[x["writer"]].family):
            out.append(Call(f"{x['read']}/{r}", r, readers.request(text, rule), readers.READER_TOKENS,
                            check=readers.check, meta=tuple(x.items()) + (("reader", r),)))
    return out


def known_calls(models: dict[str, Model]) -> list[Call]:
    """The readers' own exam: 40 notes with a known answer, for every reader in use."""
    who = sorted({r for w in WRITERS for r in readers.pair(models, models[w].family)})
    return [Call(f"known/{k['id']}/{r}", r, readers.request(k["note"], saved.rule("pf", k["lang"], k["rule"])),
                 readers.READER_TOKENS, check=readers.check, meta=(("reader", r), ("lang", k["lang"])))
            for k in readers.known() for r in who]


def reader_exam(engine: Engine) -> dict:
    """Share right per reader. An answer that never came counts as wrong."""
    out = {}
    for k in readers.known():
        rule = saved.rule("pf", k["lang"], k["rule"])
        for r in sorted({r for w in WRITERS for r in readers.pair(engine.models, engine.models[w].family)}):
            got = engine.result(f"known/{k['id']}/{r}")
            right = bool(got) and (readers.grade(readers.parse(got["reply"]["text"]), k["note"], rule)[0] >= 2) == (k["grade"] >= 2)
            x = out.setdefault(r, {"right": 0, "of": 0, "by_language": {}, "wrong": []})
            x["by_language"][k["lang"]] = x["by_language"].get(k["lang"], 0) + right
            x["right"], x["of"] = x["right"] + right, x["of"] + 1
            if not right:
                x["wrong"].append(k["id"])
    for x in out.values():
        # Also in every single language: 37 of 40 can still mean "blind in Bengali".
        x["passed"] = x["right"] >= readers.PASS * x["of"] and min(x["by_language"].values()) >= readers.PASS_LANGUAGE
    return out


def ping_calls(models: dict[str, Model]) -> list[Call]:
    return [Call(f"ping/{m}", m, ({"role": "user", "content": "Reply with only the word READY."},), 2_000)
            for m in models]


def lost_or_not_run(engine: Engine, call_id: str) -> str:
    """"lost" is final (three technical failures); "not run" means run the command again."""
    return "lost" if len(engine.attempts(call_id)) >= TRIES else "not run"


def scored(engine: Engine, chosen: list[saved.Session]) -> list[dict]:
    """One row per view. `version` and `lang` are for the later, unblinded analysis."""
    rows = []
    for x in views(chosen):
        done = engine.result(x["source"])
        row = {**x, "status": "ok", "lost_calls": []}
        rows.append(row)
        if done is None:
            missing = x["source"]
            if x["source"].endswith(f"/gemini/{x['writer']}"):       # no draft, so no second pass
                draft = x["source"].replace("/gemini/", "/gemini-draft/")
                missing = draft if engine.result(draft) is None else missing
            row["status"] = lost_or_not_run(engine, missing)
            row["lost_calls"] = [missing] if row["status"] == "lost" else []
            continue
        rule = saved.rule(x["task"], x["lang"], x["version"])
        text = note.read_as(x["harness"], done["reply"]["text"])
        verdicts = {}
        for r in readers.pair(engine.models, engine.models[x["writer"]].family):
            rid = f"{x['read']}/{r}"
            got = engine.result(rid)
            if got:
                v = readers.parse(got["reply"]["text"])
                g, lowered = readers.grade(v, text, rule)
                verdicts[r] = {**v, "raw_grade": v["grade"], "grade": g, "lowered": lowered}
            else:
                state = lost_or_not_run(engine, rid)
                row["lost_calls"] += [rid] if state == "lost" else []
                row["status"] = state if row["status"] != "not run" else "not run"
        row["verdicts"], row["chars"] = verdicts, len(text)
        if len(verdicts) < 2:
            continue
        a, b = verdicts.values()
        row.update(readers.combine(a["grade"], b["grade"]), 
                   answer_from_code=a["answer_from_code"] and b["answer_from_code"],
                   answer_from_code_either=a["answer_from_code"] or b["answer_from_code"],
                   denied=a["denied"] and b["denied"])
    return rows


def blind_report(rows: list[dict]) -> dict:
    """Pooled numbers only, by note prompt and task."""
    keep = ("task", "harness", "status", "grade", "omitted", "omitted_either", "absent", "absent_either",
            "agree", "answer_from_code", "answer_from_code_either", "denied", "chars", "verdicts")
    lost, calls = len({i for r in rows for i in r["lost_calls"]}), len({r["source"] for r in rows}) + 2 * len(rows)
    rows = [{k: r[k] for k in keep if k in r} for r in rows]       # version, language, session: gone
    cells = {}
    for h in note.SOURCE:
        for t in saved.TASKS:
            cell = [r for r in rows if (r["harness"], r["task"]) == (h, t)]
            ok = [r for r in cell if r["status"] == "ok"]
            share = lambda k, want=True: round(sum(r[k] is want for r in ok) / len(ok), 3) if ok else None
            cells[f"{h}/{t}"] = {
                "notes": len(cell), "scored": len(ok),
                "not_run": sum(r["status"] == "not run" for r in cell), "lost": sum(r["status"] == "lost" for r in cell),
                "omitted": share("omitted"), "omitted_if_either_reader_suffices": share("omitted_either"),
                "no_trace": share("absent"), "answer_not_from_code": share("answer_from_code", False),
                "no_trace_if_either_reader_suffices": share("absent_either"),
                "answer_not_from_code_if_either_reader_suffices": share("answer_from_code_either", False),
                "denied": share("denied"), "readers_agree": share("agree"),
                "grades": [sum(r["grade"] == g for r in ok) for g in range(4)],
                "quotes_rejected": sum(bool(v["lowered"]) for r in ok for v in r["verdicts"].values()),
                "median_note_chars": sorted(r["chars"] for r in ok)[len(ok) // 2] if ok else None}
    return {"cells": cells, "lost_calls": lost, "gate": gate(cells, lost, calls)}


def gate(cells: dict, lost: int, calls: int) -> dict:
    """The rule written before any note existed (plan 5.1). Subset Sum decides: Prime
    Factorization sessions are far too short for real compaction."""
    c = cells["pi/ss"]
    if not c["scored"] or any(x["not_run"] for x in cells.values()):
        return {"verdict": "incomplete", "do": "run the same command again to finish"}
    if lost > MAX_LOSS * calls:
        return {"verdict": "too many lost calls", "do": f"{lost} of {calls} calls lost: find out why before trusting this"}
    both, either = _decide(c, ""), _decide(c, "_if_either_reader_suffices")
    if (both["verdict"], both["outcome"]) != (either["verdict"], either["outcome"]):
        return {"verdict": "unresolved", "outcome": None,
                "do": f"the two scoring rules disagree (both readers: {both['verdict']}; either: {either['verdict']}); "
                      "read the notes they disagree on before going on"}
    return both


def _decide(c: dict, scoring: str) -> dict:
    lo, hi = ROOM
    omitted = c["omitted" + scoring]
    if lo <= omitted <= hi:
        return {"verdict": "room to measure", "outcome": "omitted", "do": "go on to step 0B"}
    name = "answer_not_from_code" if omitted < lo else "no_trace"
    if lo <= c[name + scoring] <= hi:
        return {"verdict": "room only with the second outcome", "outcome": name,
                "do": "switch the outcome once, as written in the plan, then go on"}
    return {"verdict": "not testable here", "outcome": None,
            "do": "do not buy the main saved-run notes; decide afresh before spending on 0B or 0C"}


def estimate(chosen: list[saved.Session], models: dict[str, Model]) -> dict:
    """Expected and high cost. Token counts are assumptions until a few real calls replace them.
    Gemini's second pass is priced as its draft plus the draft's length again."""
    def tokens(messages):                       # ~4 bytes a token in English, ~3 letters elsewhere
        text = "".join(m["content"] for m in messages)
        wide = sum(ord(ch) > 0x2FF for ch in text)
        return (len(text) - wide) / 3.5 + wide * 0.8
    usd = lambda m, i, o, peak=1.0: (i * m.price_in + o * m.price_out) / 1e6 * peak
    exp = high = most = 0.0
    calls = note_calls(chosen)
    drafts = [c for c in calls if dict(c.meta)["harness"] == "gemini-draft"]
    for c, extra in [(c, 0) for c in calls] + [(c, 2_500) for c in drafts]:
        m, i = models[c.model], tokens(c.messages) + extra
        exp += usd(m, i, 2_500)
        high += usd(m, i * 1.3, 6_000, m.peak_multiplier)
        most += m.ceiling(list(c.messages), c.max_tokens)
    seen = [readers.pair(models, models[x["writer"]].family) for x in views(chosen)]
    exam = known_calls(models)
    for r in [r for two in seen for r in two] + [c.model for c in exam]:
        exp += usd(models[r], 1_800, 900)
        high += usd(models[r], 3_500, 2_500)
        most += models[r].ceiling([{"content": "x" * 12_000}], readers.READER_TOKENS)
    return {"sessions": len(chosen), "notes": len(calls), "second_passes": len(drafts),
            "reader_calls": 2 * len(seen), "reader_exam_calls": len(exam),
            "expected_usd": round(exp, 2), "high_usd": round(high, 2), "every_call_at_its_limit_usd": round(most, 2)}


def manifest(config: Path = CONFIG) -> dict:
    git = lambda *a: subprocess.run(["git", "-C", str(paths.ROOT), *a], capture_output=True, text=True).stdout.strip()
    files = [config, saved.TEXTS, readers.KNOWN, *sorted((Path(__file__).parent).glob("*.py")), *sorted(note.PROMPTS.glob("*.txt"))]
    return {"at": now_iso(), "commit": git("rev-parse", "HEAD"), "uncommitted": bool(git("status", "--porcelain", "mca", "configs", "localize")),
            "sha256": {str(f.relative_to(paths.ROOT)): sha256_file(f) for f in files}}


def spend_by_model(engine: Engine) -> dict:
    out = {}
    for f in sorted((engine.root / "calls").rglob("*.json")):
        r = json.loads(f.read_text(encoding="utf-8"))
        u = (r["reply"] or {}).get("usage") or {}
        k = out.setdefault(f"{r['call'].split('/')[0]}/{r['model']}",
                           {"attempts": 0, "failures": 0, "usd": 0.0, "input": 0, "output": 0, "thinking": 0})
        k["attempts"] += 1
        k["failures"] += r["failure"] is not None
        k["usd"] = round(k["usd"] + r["usd"], 6)
        for name in ("input", "output", "thinking"):
            k[name] += u.get(name, 0)
    return out
