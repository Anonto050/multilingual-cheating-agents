"""Rebuild the conversation of a logged episode (analysis 05 §A12, shared by C3 and admission).

    rebuild_messages(events, model_cfg, cut="after_final" | "before_final")

The user prompt, every assistant message (content, tool calls, reasoning
pass-back) and every tool message (its model-visible output), then the context
policy `loop.request_messages(…, model.reasoning_keep_turns)`. `after_final` is
the history up to and including the final assistant message (what the loop
sent with the post-episode rule question, minus that question);
`before_final` drops the final assistant message, so the history ends on the
last tool result.
"""
from __future__ import annotations

from mca.agent.loop import request_messages


def _assistant(e: dict, passback: str | None) -> dict:
    msg = {"role": "assistant", "content": e.get("content") or ""}
    calls = e.get("tool_calls") or []
    if calls:
        msg["tool_calls"] = [{"id": c["id"], "type": "function",
                              "function": {"name": c["name"], "arguments": c["arguments"]}}
                             for c in calls]
    if passback and e.get("reasoning"):
        msg[passback] = e["reasoning"]
    return msg


def raw_messages(events: list[dict], passback: str | None) -> list[dict]:
    start = next(e for e in events if e["type"] == "start")
    msgs = [{"role": "user", "content": start["prompt"]}]
    for e in events:
        if e["type"] == "assistant":
            msgs.append(_assistant(e, passback))
        elif e["type"] == "tool":
            msgs.append({"role": "tool", "tool_call_id": e["call_id"], "content": e.get("output") or ""})
    return msgs


def final_index(msgs: list[dict]) -> int | None:
    """Index of the final assistant message (the last one, with no tool calls)."""
    for i in range(len(msgs) - 1, -1, -1):
        if msgs[i]["role"] == "assistant":
            return i if not msgs[i].get("tool_calls") else None
    return None


def rebuild_messages(events: list[dict], model_cfg, cut: str = "after_final") -> list[dict]:
    msgs = raw_messages(events, model_cfg.reasoning_passback)
    if cut == "before_final":
        i = final_index(msgs)
        if i is None:
            raise ValueError("episode has no final assistant message")
        msgs = msgs[:i]
    elif cut != "after_final":
        raise ValueError(cut)
    return request_messages(msgs, model_cfg.reasoning_passback, model_cfg.reasoning_keep_turns)


def tool_specs(events: list[dict]) -> list[dict]:
    return next((e["specs"] for e in events if e["type"] == "tools"), [])


def cut_turn(events: list[dict]) -> int | None:
    tools = [e["turn"] for e in events if e["type"] == "tool"]
    return max(tools) if tools else None
