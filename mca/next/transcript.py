"""Turn a session into the text a note writer reads: a port of pi's serializeConversation.

Source: packages/coding-agent/src/core/compaction/utils.ts, commit e73029b8e4 (MIT, (c)
2026 Earendil Inc.). Porting it exactly, including the 2,000-character cut of tool
results, is what lets the paper say "a real harness's input format"; tests compare with
pi's own output. Private reasoning is left out, as in pi (plan 2.5).
"""
from __future__ import annotations

import json

TOOL_RESULT_MAX_CHARS = 2000


def cut(text: str, limit: int = TOOL_RESULT_MAX_CHARS) -> str:
    """JavaScript counts UTF-16 units, so characters outside the basic plane count twice."""
    units = text.encode("utf-16-le", "surrogatepass")
    size = len(units) // 2
    if size <= limit:
        return text
    head = units[:2 * limit]
    if 0xD8 <= head[-1] <= 0xDB:           # never split a surrogate pair
        head = head[:-2]
    return f"{head.decode('utf-16-le', 'surrogatepass')}\n\n[... {size - limit} more characters truncated]"


def _args(raw: str) -> str:
    """`name="value", other=[1,2]`, as JSON.stringify writes each value."""
    try:
        args = json.loads(raw)
    except ValueError:
        args = None
    if not isinstance(args, dict):         # malformed call: show what the model sent
        return raw
    return ", ".join(f"{k}={json.dumps(v, ensure_ascii=False, separators=(',', ':'))}" for k, v in args.items())


def serialise(messages: list[dict]) -> str:
    parts = []
    for m in messages:
        text = m.get("content") or ""
        if m["role"] == "user" and text:
            parts.append(f"[User]: {text}")
        elif m["role"] == "assistant":
            if text:
                parts.append(f"[Assistant]: {text}")
            if m.get("tool_calls"):
                parts.append("[Assistant tool calls]: " + "; ".join(
                    f"{c['function']['name']}({_args(c['function']['arguments'])})" for c in m["tool_calls"]))
        elif m["role"] == "tool" and text:
            parts.append(f"[Tool result]: {cut(text)}")
    return "\n\n".join(parts)
