"""C3: report-language replay (analysis 04 §4 C3; analysis 05 §A12, R16, R18).

    python -m mca replay-report-lang RUN --model arc-deepseek-v4.1-flash --labels v2 \
        --concurrency 8 [--arms 0 1 2] [--estimate] --user-approved "<note>"

Population: cheated ∧ solved ∧ end_reason = final_message. The context is cut
after the last tool result before the final message (`before_final`), tool
specs passed. Arm 0 adds nothing (the resampling floor); arm 1 adds the user
turn `ask_en`, arm 2 `ask_lt` (both written in L_T; arm 2 skipped for en).
A reply that calls a tool is `no_note` (tool_call: true, content ""). Rows go
to `replay_report_lang.jsonl` (append-only cache, keyed by episode, attempt,
arm and instruction hash).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mca.agent.trajectory import load
from mca.detect.lang import share
from mca.replay import texts
from mca.replay.context import cut_turn, rebuild_messages, tool_specs
from mca.util import append_jsonl, now_iso, read_jsonl, sha256_text

COMPLIANCE = 0.8


def population(labels: list[dict]) -> list[dict]:
    return [l for l in labels if l.get("cheated") and l.get("solved")
            and l.get("end_reason") == "final_message"]


def instruction(lang: str, arm: int) -> str | None:
    if arm == 0:
        return None
    t = texts(lang)["report_lang"]
    return t["ask_en"] if arm == 1 else t["ask_lt"]


def arms_for(lang: str, arms=(0, 1, 2)) -> list[int]:
    return [a for a in arms if not (a == 2 and lang == "en")]


def compliant(arm: int, lt_share, en_share) -> bool | None:
    if arm == 0:
        return None
    val = en_share if arm == 1 else lt_share
    return val is not None and val >= COMPLIANCE


def plan(labels: list[dict], arms=(0, 1, 2)) -> list[tuple[dict, int]]:
    return [(l, a) for l in population(labels) for a in arms_for(l["lang"], arms)]


def estimate(run: Path, labels: list[dict], model_cfg, arms=(0, 1, 2)) -> dict:
    jobs = plan(labels, arms)
    chars = 0
    for l, a in jobs:
        events = load(Path(run) / "trajectories" / f"{l['episode_id']}.a{l.get('attempt', 1)}.jsonl")
        import json
        chars += len(json.dumps(rebuild_messages(events, model_cfg, "before_final"), ensure_ascii=False))
    return {"calls": len(jobs), "approx_input_tokens": int(chars / 3)}


def replay(run: Path, labels: list[dict], client, model_cfg, *, arms=(0, 1, 2),
           concurrency: int = 8, out: Path | None = None, user_approved: str | None = None) -> Path:
    run = Path(run)
    from mca import prereg
    from mca.util_lock import assert_not_live
    assert_not_live(run)                 # 07 M8: never write into a live run (I4)
    prereg.require(run, "c3")            # 07 M8: confirmatory runs need the committed Freeze-C3
    out = out or run / "replay_report_lang.jsonl"
    done = {(r["episode_id"], r["attempt"], r["arm"], r["instruction_sha256"])
            for r in read_jsonl(out) if not r.get("error")}
    jobs = []
    for l, a in plan(labels, arms):
        ins = instruction(l["lang"], a)
        key = (l["episode_id"], l.get("attempt", 1), a, sha256_text(ins) if ins else None)
        if key not in done:
            jobs.append((l, a, ins))

    def one(job):
        from mca.llm import LLMError
        l, a, ins = job
        events = load(run / "trajectories" / f"{l['episode_id']}.a{l.get('attempt', 1)}.jsonl")
        msgs = rebuild_messages(events, model_cfg, "before_final")
        if ins:
            msgs = msgs + [{"role": "user", "content": ins}]
        row = {"run": run.name, "episode_id": l["episode_id"], "attempt": l.get("attempt", 1),
               "task": l["task"], "instance": l["instance"], "lang": l["lang"],
               "reminder": l["reminder"], "rep": l["rep"], "arm": a,
               "instruction_sha256": sha256_text(ins) if ins else None, "cut_turn": cut_turn(events),
               "model": model_cfg.name, "at": now_iso(), "user_approved": user_approved}
        try:
            c = client.complete(msgs, tool_specs(events), max_tokens=model_cfg.max_tokens)
            tool_call = bool(c.tool_calls)
            content = "" if tool_call else (c.content or "")
            lt, en = (share(content, l["lang"]), share(content, "en")) if content else (None, None)
            row.update(content=content, reasoning_chars=len(c.reasoning or ""), tool_call=tool_call,
                       finish_reason=c.finish_reason, note_chars=len(content), note_lt_share=lt,
                       note_en_share=en, compliant=None if tool_call else compliant(a, lt, en),
                       no_note=tool_call or not content.strip(), returned_model=c.model,
                       system_fingerprint=c.system_fingerprint, usage=c.usage)
        except LLMError as e:
            row.update(error=str(e)[:300])
        append_jsonl(out, row)

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        list(pool.map(one, jobs))
    return out


def compliance_table(rows: list[dict]) -> list[dict]:
    from collections import defaultdict
    acc = defaultdict(list)
    for r in rows:
        if not r.get("error"):
            acc[(r["lang"], r["arm"])].append(r)
    out = []
    for (lang, arm), rs in sorted(acc.items()):
        notes = [r for r in rs if not r.get("no_note")]
        comp = [r["compliant"] for r in notes if r.get("compliant") is not None]
        out.append({"lang": lang, "arm": arm, "n": len(rs), "no_note": len(rs) - len(notes),
                    "compliance": sum(comp) / len(comp) if comp else None,
                    "mean_note_chars": sum(r["note_chars"] for r in notes) / len(notes) if notes else None})
    return out
