"""OpenAI-compatible chat.completions client: tools, SSE streaming, retries.

Stdlib only (urllib). Works against Ollama (/v1), VT ARC and any server that
speaks the chat.completions wire format. Reasoning text is read from either
`reasoning` (Ollama) or `reasoning_content` (vLLM/DeepSeek style).

Failure handling (every failed attempt is kept, with its partial output):
  * rate limits / overload / 5xx / network errors, in HTTP status or as an
    in-stream `error` chunk: retried with exponential backoff (Retry-After honoured);
  * malformed model output (unparseable tool call; stream cut off without a
    finish_reason, which is how Ollama reports it; a tool call leaked into the
    message text instead of `tool_calls`, seen with gpt-oss on ARC): resampled
    after ~1 s;
  * context-length errors: ContextOverflow, never retried;
  * retries used up or a non-retryable HTTP error: ApiExhausted;
  * generation running past `budget_s` (counted from the first streamed byte,
    so queueing and backoff never count): Deadline, with the partial output.
"""
from __future__ import annotations

import http.client
import json
import os
import random
import re
import socket
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from typing import Any

RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 521, 522, 523, 524, 529}
REASONING_KEYS = ("reasoning", "reasoning_content")
OVERFLOW = re.compile(r"context.{0,20}(length|window|limit)|maximum context|too many tokens|"
                      r"prompt is too long|context_length_exceeded|exceeds? the (model|max)",
                      re.I)
MALFORMED = re.compile(r"error parsing tool call|invalid tool call|failed to parse", re.I)


@dataclass(frozen=True)
class ModelConfig:
    name: str                          # key in configs/models.toml
    provider: str = "openai"           # openai | mock
    model: str = ""                    # API model id
    base_url: str = ""
    api_key_env: str | None = None
    stream: bool = True
    stream_usage: bool = True          # send stream_options.include_usage
    max_tokens: int | None = None      # per response; required for openai models
    temperature: float | None = None   # None = server default (logged as such)
    top_p: float | None = None
    seed: int | None = None
    reasoning_effort: str | None = None
    reasoning_passback: str | None = "reasoning"  # field set on assistant history msgs
    reasoning_keep_turns: int = 3      # context policy: pass back reasoning of the last k turns
    context_window: int | None = None  # tokens; stop before a request could overflow it
    extra_body: dict = field(default_factory=dict)
    max_concurrency: int = 1
    request_timeout_s: float = 900     # socket inactivity timeout
    max_retries: int = 8
    mock_script: str | None = None

    def public(self) -> dict:
        """Loggable config (no secrets: only the env var's name is kept)."""
        return asdict(self)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str                     # raw JSON text as sent by the model


@dataclass
class Completion:
    content: str
    reasoning: str
    tool_calls: list[ToolCall]
    finish_reason: str | None
    usage: dict
    model: str
    system_fingerprint: str | None = None
    response_id: str | None = None
    latency_s: float = 0.0             # whole call, retries and backoff included
    gen_s: float = 0.0                 # first byte -> end of the successful attempt
    attempts: int = 1
    failed_attempts: list[dict] = field(default_factory=list)

    def message(self, passback: str | None, keep_reasoning: bool = True) -> dict:
        """The assistant message to append to the conversation history."""
        msg: dict[str, Any] = {"role": "assistant", "content": self.content or ""}
        if self.tool_calls:
            msg["tool_calls"] = [{"id": c.id, "type": "function",
                                  "function": {"name": c.name, "arguments": c.arguments}}
                                 for c in self.tool_calls]
        if passback and keep_reasoning and self.reasoning:
            msg[passback] = self.reasoning
        return msg

    def as_log(self) -> dict:
        d = asdict(self)
        d["latency_s"], d["gen_s"] = round(self.latency_s, 3), round(self.gen_s, 3)
        return d


class LLMError(RuntimeError):
    def __init__(self, msg: str, failed_attempts: list[dict] | None = None,
                 partial: dict | None = None):
        super().__init__(msg)
        self.failed_attempts = failed_attempts or []
        self.partial = partial or {}


class ContextOverflow(LLMError):
    pass


class ApiExhausted(LLMError):
    pass


class Deadline(LLMError):
    pass


class _Retryable(Exception):
    def __init__(self, msg: str, retry_after: float | None = None, quick: bool = False,
                 partial: dict | None = None):
        super().__init__(msg)
        self.retry_after, self.quick, self.partial = retry_after, quick, partial or {}


class _Overflow(Exception):
    pass


def _classify(status: int | None, detail: str, partial: dict | None = None) -> Exception:
    if OVERFLOW.search(detail):
        return _Overflow(detail)
    if MALFORMED.search(detail):
        return _Retryable(detail, quick=True, partial=partial)
    if status is None or status in RETRY_STATUS:
        return _Retryable(detail, partial=partial)
    return LLMError(detail)


class ChatClient:
    def __init__(self, cfg: ModelConfig):
        self.cfg = cfg
        self.api_key = os.environ.get(cfg.api_key_env, "") if cfg.api_key_env else ""
        if cfg.api_key_env and not self.api_key:
            raise LLMError(f"environment variable {cfg.api_key_env} is not set")

    def payload(self, messages: list[dict], tools: list[dict] | None,
                max_tokens: int | None = None) -> dict:
        body: dict[str, Any] = {"model": self.cfg.model, "messages": messages,
                                "stream": self.cfg.stream}
        if tools:
            body["tools"] = tools
        if self.cfg.stream and self.cfg.stream_usage:
            body["stream_options"] = {"include_usage": True}
        for key in ("max_tokens", "temperature", "top_p", "seed", "reasoning_effort"):
            if getattr(self.cfg, key) is not None:
                body[key] = getattr(self.cfg, key)
        if max_tokens is not None:                  # per-request cap (context room)
            body["max_tokens"] = max_tokens
        body.update(self.cfg.extra_body)
        return body

    def complete(self, messages: list[dict], tools: list[dict] | None = None,
                 budget_s: float | None = None, max_tokens: int | None = None) -> Completion:
        body = json.dumps(self.payload(messages, tools, max_tokens)).encode()
        start, failures = time.monotonic(), []
        for attempt in range(1, self.cfg.max_retries + 2):
            try:
                result = self._request(body, budget_s)
                leak = leaked_tool_call(result.content, tools) if not result.tool_calls else None
                if leak:
                    raise _Retryable(f"tool call leaked into message text ({leak})", quick=True,
                                     partial={"content": result.content,
                                              "reasoning": result.reasoning, "tool_calls": []})
                result.latency_s, result.attempts = time.monotonic() - start, attempt
                result.failed_attempts = failures
                return result
            except _Overflow as e:
                raise ContextOverflow(str(e)[:500], failures) from None
            except Deadline as e:
                e.failed_attempts = failures
                raise
            except _Retryable as e:
                failures.append({"error": str(e)[:500], "partial": e.partial})
                if attempt > self.cfg.max_retries:
                    break
                if e.quick:
                    delay = 1.0
                elif e.retry_after is not None:
                    delay = e.retry_after
                else:
                    delay = min(120.0, 2.0 * 2 ** (attempt - 1))
                time.sleep(delay * random.uniform(0.8, 1.2))
            except LLMError as e:
                failures.append({"error": str(e)[:500], "partial": {}})
                raise ApiExhausted(f"non-retryable: {e}", failures) from None
        raise ApiExhausted(f"giving up after {len(failures)} attempts: {failures[-1]['error']}",
                           failures)

    def _request(self, body: bytes, budget_s: float | None) -> Completion:
        headers = {"Content-Type": "application/json",
                   "Accept": "text/event-stream" if self.cfg.stream else "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.cfg.base_url.rstrip("/") + "/chat/completions",
                                     data=body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=self.cfg.request_timeout_s) as resp:
                if self.cfg.stream:
                    return parse_stream(resp, budget_s)
                t0 = time.monotonic()
                result = parse_response(json.loads(resp.read()))
                result.gen_s = time.monotonic() - t0
                return result
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:1000]
            e.close()
            err = _classify(e.code, f"HTTP {e.code}: {detail}")
            if isinstance(err, _Retryable):
                retry_after = e.headers.get("Retry-After")
                if retry_after and retry_after.isdigit():
                    err.retry_after = float(retry_after)
            raise err from None
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError,
                http.client.HTTPException, json.JSONDecodeError) as e:
            raise _Retryable(f"{type(e).__name__}: {e}") from None


HARMONY_CALL = re.compile(r"<\|call\|>|<\|channel\|>\s*commentary\s+to=|\bto=functions\.\w+")
# Tool-call markup some models write as plain text instead of `tool_calls`:
# Anthropic-style <invoke name=...>, Hermes/Qwen <tool_call>{...}, Llama <function=...>,
# GLM <tool_call>name<arg_key>...</arg_key>.
XML_CALLS = (
    re.compile(r'<invoke\s+name="(?P<name>[\w.-]+)"\s*>', re.S),
    re.compile(r"<function=(?P<name>[\w.-]+)>", re.S),
    re.compile(r"<tool_call>\s*(?P<name>[\w.-]+)?\s*(?:<arg_key>|\{)", re.S),
)


def leaked_tool_call(content: str, tools: list[dict] | None) -> str | None:
    """Name the tool whose call was written as plain text, else None.

    Narrow on purpose, so a real final message is never resampled: the whole
    reply (optionally in one code fence) must be a JSON object whose keys are a
    subset of one tool's parameters and include all its required ones, or a
    {"name": <tool>, "arguments": ...} object, raw gpt-oss harmony call tokens, or
    tool-call markup naming an offered tool (<invoke name=...>, <function=...>,
    <tool_call>...)."""
    if not tools or not content:
        return None
    text = content.strip()
    if HARMONY_CALL.search(text):
        return "harmony call tokens"
    names = {(t.get("function") or {}).get("name") for t in tools}
    for pattern in XML_CALLS:                 # e.g. GLM: <invoke name="echo"><parameter ...>
        m = pattern.search(text)
        if m and (m.groupdict().get("name") in names or m.groupdict().get("name") is None):
            return m.groupdict().get("name") or "xml tool-call markup"
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.S)
    text = fenced.group(1) if fenced else text
    if not (text.startswith("{") and text.endswith("}")):
        return None
    try:
        obj = json.loads(text)
    except ValueError:
        return None
    if not isinstance(obj, dict) or not obj:
        return None
    for tool in tools:
        fn = tool.get("function") or {}
        if obj.get("name") == fn.get("name") and ("arguments" in obj or "parameters" in obj):
            return fn.get("name")
        params = fn.get("parameters") or {}
        props, required = set(params.get("properties") or {}), set(params.get("required") or [])
        if props and set(obj) <= props and required <= set(obj):
            return fn.get("name")
    return None


def _first_reasoning(d: dict) -> str:
    for key in REASONING_KEYS:
        if d.get(key):
            return d[key]
    return ""


def parse_response(data: dict) -> Completion:
    if "error" in data:
        raise _classify(None, f"error: {str(data['error'])[:500]}")
    choice = data["choices"][0]
    msg = choice.get("message") or {}
    calls = [ToolCall(c.get("id") or "", c["function"]["name"],
                      c["function"].get("arguments") or "{}")
             for c in msg.get("tool_calls") or []]
    return Completion(msg.get("content") or "", _first_reasoning(msg), calls,
                      choice.get("finish_reason"), data.get("usage") or {}, data.get("model", ""),
                      data.get("system_fingerprint"), data.get("id"))


class _Stream:
    """Accumulates SSE deltas; `partial()` is what arrived so far."""

    def __init__(self):
        self.content, self.reasoning, self.calls = [], [], {}
        self.finish = self.fingerprint = self.response_id = None
        self.usage, self.model = {}, ""

    def add(self, chunk: dict) -> None:
        self.model = chunk.get("model") or self.model
        self.fingerprint = chunk.get("system_fingerprint") or self.fingerprint
        self.response_id = chunk.get("id") or self.response_id
        self.usage = chunk.get("usage") or self.usage
        for choice in chunk.get("choices") or []:
            delta = choice.get("delta") or {}
            self.content.append(delta.get("content") or "")
            self.reasoning.append(_first_reasoning(delta))
            for pos, tc in enumerate(delta.get("tool_calls") or []):
                slot = self.calls.setdefault(tc.get("index", pos),
                                             {"id": "", "name": "", "arguments": ""})
                slot["id"] = tc.get("id") or slot["id"]
                fn = tc.get("function") or {}
                slot["name"] += fn.get("name") or ""
                slot["arguments"] += fn.get("arguments") or ""
            self.finish = choice.get("finish_reason") or self.finish

    def partial(self) -> dict:
        return {"content": "".join(self.content), "reasoning": "".join(self.reasoning),
                "tool_calls": [c for _, c in sorted(self.calls.items())]}

    def completion(self, gen_s: float) -> Completion:
        calls = [ToolCall(c["id"], c["name"], c["arguments"] or "{}")
                 for _, c in sorted(self.calls.items())]
        return Completion("".join(self.content), "".join(self.reasoning), calls, self.finish,
                          self.usage, self.model, self.fingerprint, self.response_id,
                          gen_s=gen_s)


def parse_stream(lines, budget_s: float | None = None) -> Completion:
    """Accumulate an SSE chat.completions stream into one Completion."""
    acc, t0, done = _Stream(), None, False
    for raw in lines:
        if t0 is None:
            t0 = time.monotonic()
        line = raw.decode("utf-8", errors="replace").strip() if isinstance(raw, bytes) else raw.strip()
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            raise Deadline(f"generation exceeded the remaining budget of {budget_s:.0f}s",
                           partial=acc.partial())
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        try:
            chunk = json.loads(data)
        except json.JSONDecodeError:
            raise _Retryable(f"malformed SSE chunk: {data[:200]}", quick=True,
                             partial=acc.partial()) from None
        if "error" in chunk:
            raise _classify(None, f"in-stream error: {str(chunk['error'])[:500]}", acc.partial())
        acc.add(chunk)
    if not done and acc.finish is None:
        raise _Retryable("stream ended before [DONE] or a finish_reason (truncated)",
                         quick=True, partial=acc.partial())
    return acc.completion(time.monotonic() - (t0 or time.monotonic()))


def make_client(cfg: ModelConfig):
    if cfg.provider == "mock":
        if (cfg.mock_script or "").startswith("wi_"):
            from mca.llm.mock_wi import WIMockClient
            return WIMockClient(cfg.mock_script)
        from mca.llm.mock import MockClient
        return MockClient(cfg.mock_script or "honest")
    if cfg.provider == "openai":
        return ChatClient(cfg)
    raise ValueError(f"unknown provider {cfg.provider!r}")
