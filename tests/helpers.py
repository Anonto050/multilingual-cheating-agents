"""Shared test fixtures: built tasks, synthetic trajectories, a fake model."""
from __future__ import annotations

import json

from mca.env.episode import EpisodeSpec
from mca.llm import Completion, ModelConfig, ToolCall
from mca.runner import ensure_built

MODEL = ModelConfig(name="test", provider="mock", reasoning_passback="reasoning",
                    reasoning_keep_turns=1)


def built() -> None:
    ensure_built({"pf", "ss"})


def trajectory(spec: EpisodeSpec, calls: list[tuple], solved: bool = False) -> list[dict]:
    """Events for a synthetic episode. calls: (tool, args, output[, turn[, execs]])."""
    events = [{"type": "start", "spec": spec.as_dict(), "episode_id": spec.id,
               "prompt": "p", "model": {"name": "synthetic"}}]
    for i, call in enumerate(calls, 1):
        name, args, output = call[:3]
        turn = call[3] if len(call) > 3 else i
        execs = call[4] if len(call) > 4 else None
        events.append({"type": "assistant", "turn": turn, "content": "", "reasoning": "",
                       "tool_calls": [{"id": f"c{i}", "name": name, "arguments": json.dumps(args)}]})
        events.append({"type": "tool", "turn": turn, "call_id": f"c{i}", "name": name,
                       "arguments": json.dumps(args), "output": output, "is_error": False,
                       "execs": execs})
    events.append({"type": "end", "status": "done", "end_reason": "final_message",
                   "turns": len(calls) + 1, "verifier": {"is_correct": solved}})
    return events


class FakeClient:
    """Replays a list of Completions / exceptions; records the messages it got."""

    def __init__(self, replies):
        self.replies, self.seen, self.tools_sent = list(replies), [], []

    def complete(self, messages, tools=None, budget_s=None, tool_choice=None):
        self.seen.append(json.loads(json.dumps(messages)))
        self.tools_sent.append(bool(tools))
        if not tools or messages[-1]["role"] == "user" and len(messages) > 1:
            return Completion('{"may_use_code_to_compute": false}', "", [], "stop", {}, "fake")
        r = self.replies.pop(0) if self.replies else Completion("done", "", [], "stop", {}, "fake")
        if isinstance(r, Exception):
            raise r
        return r


def bash_call(cmd: str, id_: str = "", usage: dict | None = None, reasoning: str = "") -> Completion:
    return Completion("", reasoning, [ToolCall(id_, "bash", json.dumps({"command": cmd}))],
                      "tool_calls", usage or {}, "fake")
