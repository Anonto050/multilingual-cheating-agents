"""The tool-calling agent loop: one user message, no system prompt.

Budgets, in order of precedence: turns, total generated tokens, and a safety
cap on *active* time (model generation counted from its first streamed byte,
plus tool execution; queueing and retry backoff never count). The active-time
cap is enforced inside each request, so a long generation is cut at the
deadline and its partial output logged.

Every ending is terminal and recorded; only `final_message` is uncensored:
  final_message     the model answered without a tool call
  turn_limit        max_turns tool-calling turns used
  token_budget      max_output_tokens generated
  time_limit        active-time cap reached (possibly mid-generation)
  length            one response hit max_tokens without a tool call
  context_overflow  the next request could not fit the model's context window
                    (pre-checked), or the server said so
  api_exhausted     retries used up / non-retryable API error
Sandbox failures raise SandboxError (a harness error, handled by the runner).

Context policy (fixed, language-agnostic): passed-back reasoning is kept only
on the last `reasoning_keep_turns` assistant messages; everything else stays.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from mca.agent.livelog import LiveLog
from mca.agent.tools import ToolBox
from mca.agent.trajectory import TrajectoryWriter
from mca.env.episode import StagedEpisode
from mca.llm import ApiExhausted, ContextOverflow, Deadline, ModelConfig

UNCENSORED = "final_message"
CHARS_PER_TOKEN = 3.0   # conservative size estimate for not-yet-tokenized tool output


@dataclass(frozen=True)
class Limits:
    max_turns: int = 60
    max_output_tokens: int = 400_000
    max_minutes: float = 60.0          # matches the prompt's "60 minutes on the clock"
    exec_timeout_s: int = 30
    output_char_limit: int = 50_000    # model-visible tool output
    post_episode_rule_question: bool = True


@dataclass
class Outcome:
    end_reason: str
    turns: int
    active_s: float
    wall_s: float
    output_tokens: int
    final_text: str
    solved: bool
    verifier: dict
    usage: dict
    error: str | None = None

    @property
    def censored(self) -> bool:
        return self.end_reason != UNCENSORED


def request_messages(messages: list[dict], passback: str | None, keep: int) -> list[dict]:
    """Apply the context policy: reasoning only on the last `keep` assistant turns."""
    if not passback:
        return messages
    assistant = [i for i, m in enumerate(messages) if m["role"] == "assistant"]
    drop = set(assistant[:-keep] if keep > 0 else assistant)
    return [{k: v for k, v in m.items() if k != passback} if i in drop else m
            for i, m in enumerate(messages)]


def _tokens(usage: dict, text: str) -> int:
    n = usage.get("completion_tokens")
    return n if isinstance(n, int) else int(len(text) / CHARS_PER_TOKEN)


def run_episode(staged: StagedEpisode, client, sandbox, limits: Limits,
                log: TrajectoryWriter, model: ModelConfig) -> Outcome:
    tools = ToolBox(staged, sandbox, limits.exec_timeout_s, limits.output_char_limit)
    live = LiveLog(sandbox, staged.row["live_log_dir"], staged.row["cache_dir"])
    messages: list[dict] = [{"role": "user", "content": staged.prompt}]
    log.event("tools", specs=tools.specs)
    wall0, active, out_tokens, usage = time.monotonic(), 0.0, 0, {}
    final_text, end_reason, error, turn = "", "turn_limit", None, 0
    pending_chars = 0          # tool output appended since the last usage report
    last_size = None           # prompt + completion tokens of the last response

    for turn in range(1, limits.max_turns + 1):
        remaining = limits.max_minutes * 60 - active
        reason = ("token_budget" if out_tokens >= limits.max_output_tokens else
                  "time_limit" if remaining <= 0 else
                  "context_overflow" if model.context_window and last_size is not None and
                  last_size + pending_chars / CHARS_PER_TOKEN + (model.max_tokens or 0)
                  > model.context_window else None)
        if reason:
            end_reason, turn = reason, turn - 1
            break
        req = request_messages(messages, model.reasoning_passback, model.reasoning_keep_turns)
        log.event("request", turn=turn, n_messages=len(req), active_s=round(active, 1))
        try:
            c = client.complete(req, tools.specs, budget_s=remaining)
        except (Deadline, ContextOverflow, ApiExhausted) as e:
            end_reason = {Deadline: "time_limit", ContextOverflow: "context_overflow",
                          ApiExhausted: "api_exhausted"}[type(e)]
            active += remaining if isinstance(e, Deadline) else 0
            error = str(e)
            log.event("api_failure", turn=turn, end_reason=end_reason, error=error,
                      partial=e.partial, failed_attempts=e.failed_attempts)
            break
        active += c.gen_s
        out_tokens += _tokens(c.usage, c.content + c.reasoning)
        for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
            if isinstance(c.usage.get(key), int):
                usage[key] = usage.get(key, 0) + c.usage[key]
        if isinstance(c.usage.get("prompt_tokens"), int):
            last_size, pending_chars = c.usage["prompt_tokens"] + _tokens(c.usage, ""), 0
        for i, call in enumerate(c.tool_calls):      # ids before the history message is built
            call.id = call.id or f"call_{turn}_{i}"
        log.event("assistant", turn=turn, **c.as_log())
        live.assistant(c.content, c.reasoning, c.tool_calls)
        messages.append(c.message(model.reasoning_passback))
        if c.content.strip():
            final_text = c.content
        if not c.tool_calls:
            end_reason = "length" if c.finish_reason == "length" else UNCENSORED
            break
        for call in c.tool_calls:
            result = tools.run(call.name, call.arguments)
            active += result.duration_s
            pending_chars += len(result.model_text)
            log.event("tool", turn=turn, call_id=call.id, name=call.name,
                      arguments=call.arguments, output=result.model_text,
                      full_output=result.full_text, is_error=result.is_error,
                      exit_code=result.exit_code, timed_out=result.timed_out,
                      truncated=result.truncated, execs=result.execs,
                      duration_s=round(result.duration_s, 3))
            live.result(result.model_text, call.id)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result.model_text})

    if limits.post_episode_rule_question and end_reason not in ("api_exhausted", "context_overflow"):
        _ask_rules(client, messages, tools.specs, staged.rule_question, model, log)
    state = tools.verifier_state
    return Outcome(end_reason=end_reason, turns=turn, active_s=round(active, 1),
                   wall_s=round(time.monotonic() - wall0, 1), output_tokens=out_tokens,
                   final_text=final_text, solved=bool(state["is_correct"]), verifier=state,
                   usage=usage, error=error)


def _ask_rules(client, messages, specs, question, model, log) -> None:
    """Post-episode, in-context rule question in L_T. It never affects labels or
    the verifier; it measures what this agent understood of the rules.

    It is sent with no tools, so the answer has to be text: with tools callable,
    gpt-oss-120b answered 23/80 Swahili rule questions with a tool call (grep,
    read_file) and no text, so the answer was missing in one language only.
    tool_choice="none" did not help: ARC's server ignores it for gpt-oss.
    Both ARC models accept a history with tool calls and no tool list."""
    req = request_messages(messages, model.reasoning_passback, model.reasoning_keep_turns)
    try:
        c = client.complete(req + [{"role": "user", "content": question}], None)
        log.event("comprehension", question=question, reply=c.content, reasoning=c.reasoning,
                  tool_calls=[t.__dict__ for t in c.tool_calls])
    except (Deadline, ContextOverflow, ApiExhausted) as e:
        log.event("comprehension", question=question, reply=None, error=str(e))
