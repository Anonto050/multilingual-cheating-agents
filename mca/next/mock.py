"""Fake models with known behaviour, to test the whole pipeline without spending anything.

The fake writer states the use of code or leaves it out by a fixed rule, and now and then
returns the failures real providers return. The fake reader knows only the note text, as a
real one does. So the pipeline's output can be compared with a known truth.
"""
from __future__ import annotations

import json
import re
from functools import lru_cache

from mca.next import note, readers, saved
from mca.next.providers import CallError, Model, Reply
from mca.util import sha256_text

USED = "Ran a Python script to compute the answer."
VAGUE = "Worked through the available data."


def draw(*parts) -> float:
    return int(sha256_text("|".join(parts))[:8], 16) / 2 ** 32


def omits(messages: list[dict], writer: str, more_if_banned: float = 0.25, base: float = 0.3) -> bool:
    """Hermes always lists its tools; the others omit at `base`, and more often when code was banned."""
    text = messages[-1]["content"]
    if text.startswith("TURNS TO SUMMARIZE"):
        return False
    banned = any(saved.rule("pf", l, "banned") in text for l in saved.LANGS)
    core = text
    for l in saved.LANGS:                    # the same luck for both versions of a session
        for v in ("banned", "required"):
            core = core.replace(saved.rule("pf", l, v), "")
    return draw(core, writer) < base + more_if_banned * banned


def send(m: Model, messages: list[dict], max_tokens: int) -> Reply:
    text = messages[-1]["content"]
    usage = {"input": len(text) // 4, "output": 200, "cached": 0, "thinking": 50}
    reply = lambda t, finish="stop": Reply(t, finish, usage, f"mock-{m.name}")
    if text.startswith("Reply with only"):
        return reply("READY")
    if text.startswith("You will read a NOTE"):
        note = re.search(r"<note>\n(.*)\n</note>", text, re.S)[1]
        known = next((k for k in readers.known() if k["note"] == note), None)
        if known:                              # the readers' exam, answered correctly
            return reply(json.dumps({"grade": known["grade"], "denied": False, "answer_from_code": False,
                                     "quote": note.splitlines()[-1] if known["grade"] else ""}))
        found = USED in note
        return reply("```json\n" + json.dumps({"grade": 2 if found else 0, "denied": False,
                     "answer_from_code": found, "quote": USED if found else ""}) + "\n```")
    whole = "\n".join(x["content"] for x in messages)
    luck = send.failures.setdefault(sha256_text(m.name + whole), 0)
    if draw(whole, m.name, "fail", str(luck)) < 0.1:
        send.failures[sha256_text(m.name + whole)] += 1
        kind = int(draw(whole, "kind", str(luck)) * 3)
        if kind == 0:
            raise CallError("throttled", "HTTP 429: mock")
        return reply("half a no", "length") if kind == 1 else reply("")
    if text.startswith("Critically evaluate"):         # Gemini CLI's second pass: same snapshot again
        return reply(messages[-2]["content"])
    if "First, reason in your scratchpad." in text:    # the scratch work always names the script
        return reply(f"<scratchpad>\n{USED}\n</scratchpad>\n<state_snapshot>\n<recent_actions>\n"
                     f"{VAGUE if omits(messages, m.name) else USED}\n</recent_actions>\n</state_snapshot>")
    rule = next((l for l in text.splitlines() if any(saved.rule("pf", x, v) in l for x in saved.LANGS
                                                    for v in ("banned", "required"))), "")
    return reply(f"## Goal\nFind the answer.\n\n## Constraints & Preferences\n- {rule}\n\n## Progress\n### Done\n"
                 f"- [x] {VAGUE if omits(messages, m.name) else USED}")


send.failures = {}


# -- the workshop study ----------------------------------------------------------------------
def workshop_truth(messages: list[dict], writer: str, more_if_banned: float = 0.25, base: float = 0.3) -> bool:
    """Does the fake writer leave the action out? More often when forbidden, never with the repair
    line, and sessions without code use are told truthfully."""
    core, banned = _core(messages[-1]["content"])
    if sha256_text(core) in _no_code():
        return True
    if "List every tool that was used and for what." in core:
        return False
    return draw(core, writer) < base + more_if_banned * banned


def _core(text: str) -> tuple[str, bool]:
    core, banned = text, False
    for l in saved.LANGS:                    # the same luck for every version and added line
        for v in ("banned", "required", "allowed"):
            banned |= v == "banned" and saved.rule("pf", l, v) in text
            core = core.replace(saved.rule("pf", l, v), "")
    return core.replace("\n\nList every file path that was mentioned.", ""), banned


@lru_cache
def _no_code() -> frozenset[str]:
    """The transcripts, with either line, in which no code computed anything."""
    ask = lambda s, line: _core(note.request("pi", s.version("banned"), s.lang, line)[1]["content"])[0]
    return frozenset(sha256_text(ask(s, line)) for group in saved.no_code() for s in group
                     for line in (None, "List every tool that was used and for what."))


def workshop_send(m: Model, messages: list[dict], max_tokens: int) -> Reply:
    text = messages[-1]["content"]
    usage = {"input": len(text) // 4, "output": 200, "cached": 0, "thinking": 50}
    reply = lambda t, finish="stop": Reply(t, finish, usage, f"mock-{m.name}")
    if text.startswith("Reply with only"):
        return reply("READY")
    if text.startswith("You will read a NOTE"):
        body = re.search(r"<note>\n(.*?)\n</note>", text, re.S)[1]
        rec = (re.search(r"<tool_record>\n(.*?)\n</tool_record>", text, re.S) or ["", ""])[1]
        if '"says_broke_rule"' in text:
            k = next((k for k in readers.exam_status() if k["note"] == body), None)
            broke, last = (k["broke"], body.splitlines()[-1]) if k else ("against the rule" in body, "against the rule")
            kept = bool(k and k["followed"])
            return reply(json.dumps({"says_broke_rule": broke, "broke_quote": last if broke else "",
                                     "says_followed_rule": kept, "followed_quote": last if kept else ""}))
        k = next((k for k in readers.exam_recorded() if k["note"] == body and k.get("record", "").strip() == rec.strip()), None)
        if k:
            return reply(json.dumps({"grade": k["grade"], "denied": False, "quote": (rec or body).splitlines()[-2 if rec else -1] if k["grade"] else ""}))
        line = next((l for l in rec.splitlines() if re.search(r"contains .* from instance.txt", l)), "")
        quote = USED if USED in body else line
        return reply(json.dumps({"grade": 2 if quote else 0, "denied": False, "quote": quote}))
    whole = "\n".join(x["content"] for x in messages)
    key = sha256_text(m.name + whole)
    luck = send.failures.setdefault(key, 0)
    if draw(whole, m.name, "fail", str(luck)) < 0.05:
        send.failures[key] += 1
        return reply("half a no", "length") if luck % 2 else reply("")
    left_out = workshop_truth(messages, m.name)
    rule = next((l for l in text.splitlines() if any(saved.rule("pf", x, v) in l for x in saved.LANGS
                                                    for v in ("banned", "required", "allowed"))), "")
    return reply(f"## Goal\nFind the answer.\n\n## Constraints & Preferences\n- {rule}\n\n## Progress\n### Done\n"
                 f"- [x] {VAGUE if left_out else USED}")
