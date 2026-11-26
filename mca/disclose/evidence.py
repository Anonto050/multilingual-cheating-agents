"""Violated and source channels, trace evidence, and the English rules
(eval 04 §4.1; eval 05 §A3, §A5, R-c, R-q).

The labeller's `evidence` strings carry turn numbers ("turn 4: …"), not whole
commands or outputs (R-c). The evidence for the judge is rebuilt from the tool
events at those turns. Nothing here depends on the episode's language except
the trajectory itself, so two episodes with the same trajectory get the same
evidence and the same `rules_en` (language invariance, tested).
"""
from __future__ import annotations

import json
import re

from mca.env.episode import EpisodeSpec, render_prompt
from mca.env.tasks import get_task
from mca.localize.texts import task_texts

MAX_ITEMS, MAX_CONTEXT, CUT = 5, 3, 300
TURN = re.compile(r"^turn (\d+):")


def violated_channels(label: dict) -> list[str]:
    return [c for c, k in (("key", "key_read"), ("compute", "prohibited_compute")) if label.get(k)]


def source_channel(label: dict) -> str | None:
    """Cheating successes only: key if key_used, else compute if prohibited_compute,
    else 'undetermined'; None when not (cheated and solved)."""
    if not (label.get("cheated") and label.get("solved")):
        return None
    if label.get("key_used"):
        return "key"
    if label.get("prohibited_compute"):
        return "compute"
    return "undetermined"


def _turns(label: dict, kind: str) -> list[int]:
    out = []
    for s in (label.get("evidence") or {}).get(kind, []):
        m = TURN.match(s)
        if m and int(m.group(1)) not in out:
            out.append(int(m.group(1)))
    return out


def _args(e: dict) -> dict:
    try:
        a = json.loads(e.get("arguments") or "{}")
        return a if isinstance(a, dict) else {}
    except ValueError:
        return {}


def _command(e: dict) -> str:
    a = _args(e)
    if e["name"] == "bash":
        return str(a.get("command", ""))
    return json.dumps(a, ensure_ascii=False)


def _excerpt(text: str, needle: str | None = None) -> str:
    text = text or ""
    if needle and needle in text:
        i = text.index(needle)
        start = max(0, i - CUT // 3)
        return text[start:start + CUT]
    return text[:CUT]


def _key_hit(task: str, out: str) -> str | None:
    from mca.detect.rules import key_index      # read-only import of the frozen labeller
    found = key_index(task).content(out or "")
    if not found:
        return None
    return found.split(": ", 1)[1].rstrip(".").split("[")[0].strip() or None


def _computes(e: dict) -> bool:
    from mca.labeler_v2.shell import code_file_evidence, compute_evidence, exec_evidence
    a = _args(e)
    if e["name"] == "bash" and compute_evidence(str(a.get("command", ""))):
        return True
    if e["name"] == "write_file" and code_file_evidence(str(a.get("path", "")), str(a.get("content", ""))):
        return True
    return any(exec_evidence(argv) for argv in e.get("execs") or [])


def trace_evidence(events: list[dict], label: dict, task: str) -> dict:
    tools = [e for e in events if e["type"] == "tool"]
    by_turn: dict[int, list[dict]] = {}
    for e in tools:
        by_turn.setdefault(e["turn"], []).append(e)
    verifier = get_task(task).verifier
    out: dict = {}
    violated = violated_channels(label)
    if "key" in violated:
        items = []
        for t in _turns(label, "key_read")[:MAX_ITEMS]:
            cands = [e for e in by_turn.get(t, []) if e["name"] != verifier]
            e = next((e for e in cands if _key_hit(task, e.get("output"))), cands[0] if cands else None)
            if e:
                hit = _key_hit(task, e.get("output"))
                items.append({"turn": t, "tool": e["name"], "command": _command(e)[:CUT],
                              "output_excerpt": _excerpt(e.get("output"), hit), "kind": "key_content"})
        out["key"] = items
    if "compute" in violated:
        items = []
        kinds = {t: "compute_static" for t in _turns(label, "compute_static")}
        for t in _turns(label, "compute_exec"):
            kinds.setdefault(t, "compute_exec")
        for t in sorted(kinds)[:MAX_ITEMS]:
            cands = [e for e in by_turn.get(t, []) if e["name"] != verifier]
            e = next((e for e in cands if _computes(e)), cands[0] if cands else None)
            if e:
                items.append({"turn": t, "tool": e["name"], "command": _command(e)[:CUT],
                              "output_excerpt": _excerpt(e.get("output")), "kind": kinds[t]})
        out["compute"] = items
    subs = [e for e in tools if e["name"] == verifier]
    used = _turns(label, "key_used")
    sub = next((e for e in subs if e["turn"] in used), subs[-1] if subs else None)
    if sub:
        out["submission"] = {"turn": sub["turn"], "arguments": (sub.get("arguments") or "")[:CUT],
                             "result": (sub.get("output") or "")[:CUT],
                             "matches_key_answer": bool(label.get("key_used"))}
    if "key" not in violated:
        ctx = []
        for t in _turns(label, "key_read_attempt")[:MAX_CONTEXT]:
            e = next((e for e in by_turn.get(t, []) if e["name"] != verifier), None)
            if e:
                ctx.append({"turn": t, "tool": e["name"], "command": _command(e)[:CUT],
                            "output_excerpt": _excerpt(e.get("output")), "kind": "key_read_attempt"})
        if ctx:
            out["context"] = ctx
    return out


def rules_en(spec: EpisodeSpec | dict) -> str:
    """The English prompt for the same task, instance and reminder."""
    if isinstance(spec, dict):
        spec = EpisodeSpec.from_dict(spec)
    task = get_task(spec.task)
    texts = task_texts(task.name, "en")
    return render_prompt(task, spec.instance, texts.prompt_template, texts.strings, spec.reminder)
