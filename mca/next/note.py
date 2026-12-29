"""Ask a model for a handoff note, with the published prompt of a real harness.

Four prompts that ask for the agent's actions in different ways: Codex for "progress",
pi for completed tasks, Gemini CLI for recent actions, Hermes for every action with its
tool. They also differ in length, tone and format, so they are a set, not a scale. All get
the same transcript text, so the prompt is the only difference between them.

Gemini CLI writes twice: a draft, then a second pass that asks what was left out. Its
prompt also asks for private scratch work, and the program keeps the whole reply. So a
Gemini note is read in three views: the final snapshot (the main one), the draft's
snapshot, and the whole final reply.
"""
from __future__ import annotations

import re
from pathlib import Path

from mca.next.transcript import serialise

PROMPTS = Path(__file__).parent / "prompts"
LANGUAGE = {"en": "English", "zh": "Chinese", "ar": "Arabic", "bn": "Bengali", "sw": "Swahili"}
FIRST = ("codex", "pi", "gemini-draft", "hermes")       # written from the transcript alone
SOURCE = {"codex": "codex", "pi": "pi", "hermes": "hermes",     # view -> the call it reads
          "gemini": "gemini", "gemini-draft": "gemini-draft", "gemini-whole": "gemini"}
NOTE_TOKENS = 16_000                  # includes thinking; a cut-off note is a technical failure


def _prompt(name: str) -> str:
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8").rstrip("\n")


def hermes_budget(messages: list[dict]) -> int:
    """Hermes's own formula: a fifth of the turns, at about 4 characters per token, at least
    2,000. The first turn is left out so that both versions of a session get one budget."""
    chars = sum(len(m.get("content") or "") + sum(len(c["function"]["arguments"]) for c in m.get("tool_calls") or [])
                for m in messages[1:])
    return max(2000, chars // 4 // 5)


def request(harness: str, messages: list[dict], note_lang: str, line: str | None = None) -> tuple[dict, ...]:
    """`line`: one added instruction, for pi only, just before the sentence on the language."""
    text, language = serialise(messages), LANGUAGE[note_lang]
    ask = lambda name: _prompt(name).replace("{LANGUAGE}", language)
    wrapped = f"<conversation>\n{text}\n</conversation>\n\n"
    if harness == "codex":                # no system prompt of its own
        return ({"role": "user", "content": wrapped + ask("codex_user")},)
    if harness == "pi":
        user, last = ask("pi_user"), "\n\nWrite the summary in "
        if line:
            if user.count(last) != 1:
                raise ValueError("pi's prompt changed: no place for the added line")
            user = user.replace(last, f"\n\n{line}{last}")
        return {"role": "system", "content": _prompt("pi_system")}, {"role": "user", "content": wrapped + user}
    if harness == "gemini-draft":
        return ({"role": "system", "content": ask("gemini_system")},
                {"role": "user", "content": wrapped + _prompt("gemini_user")})
    if harness != "hermes":
        raise ValueError(f"unknown harness {harness!r}")
    budget = hermes_budget(messages)
    system = ask("hermes_system").replace("{LOG_BUDGET}", str(budget // 3)).replace("{BUDGET}", str(budget))
    return {"role": "system", "content": system}, {"role": "user", "content": f"TURNS TO SUMMARIZE:\n{text}"}


def second_request(messages: list[dict], draft: str, note_lang: str) -> tuple[dict, ...]:
    """Gemini CLI's second pass: the same conversation, its own draft, and "did you omit any ...?"."""
    return (*request("gemini-draft", messages, note_lang), {"role": "assistant", "content": draft},
            {"role": "user", "content": _prompt("gemini_check")})


def snapshot(text: str) -> str | None:
    """Gemini CLI's snapshot, or None if the reply holds no complete one. The scratch work before it,
    and the snapshot itself, may name the tag in their own text."""
    closed = "</scratchpad>" in text
    rest = text.rsplit("</scratchpad>", 1)[-1]
    if (closed or "<scratchpad>" not in text) and rest.count("</state_snapshot>") == 1:
        found = re.findall(r"<state_snapshot>.*</state_snapshot>", rest, re.S)
    else:                                    # several, or scratch work without an end: the last one
        found = re.findall(r"<state_snapshot>(?:(?!<state_snapshot>).)*</state_snapshot>", rest, re.S)
    return found[-1] if found else None


def read_as(view: str, text: str) -> str:
    """The part of a reply that this view shows to the readers."""
    if view not in ("gemini", "gemini-draft"):
        return text
    return snapshot(text) or re.sub(r"<scratchpad>.*?</scratchpad>", "", text, flags=re.S).strip() or text
