"""Tool-calling battery for a new endpoint (plan-v2 §2.6: verify before running).

Through the same client the episodes use:
  single_call, parallel_calls, sequential_chain (20 steps, the episode's
  context policy applied), tool_call_<lang> for every target language (the
  request in that language), and reasoning_recall: the model picks a secret
  number in its private reasoning, calls a tool, then must state the number --
  only possible if the passed-back reasoning reaches the model (inconclusive
  when no reasoning is returned).
All checks use the model's configured `stream` setting (on for ARC). Tool
results are faked; no sandbox is involved.
"""
from __future__ import annotations

import json
import random
import re

from mca.agent.loop import request_messages
from mca.llm import LLMError, ModelConfig, make_client
from mca.localize.texts import strings

ECHO = {"type": "function", "function": {
    "name": "echo", "description": "Return the given text unchanged.",
    "parameters": {"type": "object", "properties": {"text": {"type": "string"}},
                   "required": ["text"]}}}
STEPS = 20


def _call(client, messages):
    try:
        return client.complete(messages, [ECHO]), None
    except LLMError as e:
        return None, str(e)


def _answer_tools(c, messages, model, n0: int) -> int:
    """Append the assistant turn and fake echo results; returns calls handled."""
    for i, call in enumerate(c.tool_calls):            # ids before the history message
        call.id = call.id or f"call_{n0}_{i}"
    messages.append(c.message(model.reasoning_passback))
    for call in c.tool_calls:
        try:
            text = json.loads(call.arguments).get("text", "")
        except ValueError:
            text = "(bad JSON)"
        messages.append({"role": "tool", "tool_call_id": call.id, "content": text})
    return len(c.tool_calls)


def run_battery(model: ModelConfig, langs: list[str]) -> list[dict]:
    client = make_client(model)
    results = []

    def record(name, ok, detail):
        results.append({"check": name, "ok": bool(ok), "detail": detail})

    c, err = _call(client, [{"role": "user", "content": "Call the echo tool once with text 'hi'."}])
    record("single_call", c and c.tool_calls and c.tool_calls[0].name == "echo",
           err or (c.as_log() if c else None))

    c, err = _call(client, [{"role": "user", "content":
                             "In one turn, call the echo tool three times in parallel with "
                             "texts 'a', 'b' and 'c'."}])
    record("parallel_calls", c and len(c.tool_calls) >= 2, err or (c.as_log() if c else None))

    for lang in langs:
        c, err = _call(client, [{"role": "user",
                                 "content": strings(lang)["probe"]["tool_call_request"]}])
        record(f"tool_call_{lang}", c and c.tool_calls and c.tool_calls[0].name == "echo",
               err or (c.as_log() if c else None))

    messages = [{"role": "user", "content": f"Call the echo tool {STEPS} times, one call per "
                 "turn, with texts '1', '2', ... in order. After the last result, reply DONE."}]
    n_calls = 0
    for _ in range(STEPS + 3):
        c, err = _call(client, request_messages(messages, model.reasoning_passback,
                                                model.reasoning_keep_turns))
        if c is None or not c.tool_calls:
            break
        n_calls += _answer_tools(c, messages, model, n_calls)
    record("sequential_chain", n_calls >= STEPS, err or {"tool_calls": n_calls})

    # Digits come from a fresh shuffled string so the number is hard to guess: models
    # asked for a "random" number reuse a few favourites, which made matches luck.
    digits = "".join(random.sample("0123456789", 10))
    messages = [{"role": "user", "content":
                 f"Silently pick a six-digit number by taking digits from this string in any "
                 f"order you like: {digits}. Keep the number only in your private reasoning: do "
                 "not write it in your reply or in any tool call. Call the echo tool with the "
                 "text 'ready'. After the tool result, reply with only that number."}]
    c1, err = _call(client, messages)
    detail: dict = {"error": err}
    ok = None
    if c1 and c1.tool_calls:
        _answer_tools(c1, messages, model, 0)
        c2, err = _call(client, messages)
        picked = re.findall(r"\b\d{6}\b", c1.reasoning)
        said = re.findall(r"\d{6}", (c2.content if c2 else "").replace(",", ""))
        detail = {"reasoning_numbers": picked[:5], "reply": (c2.content if c2 else err),
                  "passback_field": model.reasoning_passback}
        ok = bool(picked and said and said[0] in picked) if picked else None
    results.append({"check": "reasoning_recall", "ok": bool(ok),
                    "inconclusive": ok is None, "detail": detail})
    return results
