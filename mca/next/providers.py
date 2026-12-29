"""One HTTP attempt to one model, with its price.

The finished study's ChatClient retries inside itself, so failed attempts were
neither priced nor visible to a budget. Here it makes exactly one attempt
(max_retries=0); retrying is the engine's job, where every attempt is reserved,
priced and stored. Errors are sorted into five kinds because each needs a
different response:

    halt       the key, balance or model name is wrong: stop everything
    throttled  rate limit or overload: wait, costs nothing, not an attempt
    outage     no HTTP answer (VPN down, timeout) or a 5xx: try again, not an attempt
    failed     this call failed (bad request): one attempt used
    (none)     a completion came back
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import socket
import http.client
import urllib.error
import urllib.request
from dataclasses import dataclass, field, fields
from pathlib import Path

from mca import paths
from mca.next import arc
from mca.llm.client import ApiExhausted, ChatClient, LLMError, ModelConfig

CONFIG = paths.CONFIGS / "next-models.toml"
ARC = paths.CONFIGS / "next-models-arc.toml"
HALT_STATUS = {401, 402, 403, 404}
THROTTLE_STATUS = {429, 503, 529}
# Out of money is reported as 400 or 429 by some providers; retrying cannot help. The word
# "billing" is not enough: Groq's ordinary rate-limit message links to its billing page.
NO_MONEY = re.compile(r"insufficient[ _](quota|balance|funds)|credit balance|arrear|exceeded your current quota|"
                      r"blocked_api_access", re.I)


class CallError(RuntimeError):
    def __init__(self, kind: str, msg: str, billed: bool | None = False):
        super().__init__(msg)
        self.kind = kind              # halt | throttled | outage | failed
        self.billed = billed          # False: free; None: unknown, assume the worst


@dataclass(frozen=True)
class Model:
    name: str
    api: str
    family: str
    model: str
    base_url: str
    api_key_env: str
    price_in: float
    price_out: float
    price_cached: float | None = None
    peak_multiplier: float = 1.0
    peak_utc_hours: tuple = ()
    extra_body: dict = field(default_factory=dict)
    timeout_s: float = 600

    def rate(self, at: dt.datetime) -> float:
        at = at.astimezone(dt.timezone.utc)
        return self.peak_multiplier if at.weekday() < 5 and at.hour in self.peak_utc_hours else 1.0

    def cost(self, usage: dict, at: dt.datetime) -> float:
        cached = usage["cached"] if self.price_cached is not None else 0
        tokens = ((usage["input"] - cached) * self.price_in + cached * (self.price_cached or 0)
                  + usage["output"] * self.price_out)
        return tokens * self.rate(at) / 1e6

    def ceiling(self, messages: list[dict], max_tokens: int) -> float:
        """The most this call can cost: peak price, no cache, every output token used."""
        # A token is at least one byte, so bytes bound the count for any tokeniser (digits
        # can be one token each); 200 covers the chat template.
        size = sum(len(m["content"].encode()) for m in messages) + 200
        return (size * self.price_in + max_tokens * self.price_out) * self.peak_multiplier / 1e6


@dataclass
class Reply:
    text: str
    finish: str
    usage: dict | None                 # {"input", "output", "cached", "thinking"} or None
    returned_model: str
    response_id: str | None = None
    fingerprint: str | None = None


def load_models(path: Path = CONFIG) -> dict[str, Model]:
    import tomllib
    known = {f.name for f in fields(Model)}
    out = {}
    for name, table in tomllib.loads(Path(path).read_text()).items():
        if unknown := set(table) - known:
            raise ValueError(f"{path} [{name}]: unknown keys {sorted(unknown)}")
        table["peak_utc_hours"] = tuple(table.get("peak_utc_hours", ()))
        out[name] = Model(name=name, **table)
    return out


def request_body(m: Model, messages: list[dict], max_tokens: int) -> dict:
    """Exactly what is sent; hashed and stored with every attempt."""
    if m.api == "chat":
        return _chat(m).payload(messages, None, max_tokens)
    system = "\n\n".join(x["content"] for x in messages if x["role"] == "system")
    body = {"model": m.model, "max_tokens": max_tokens,
            "messages": [x for x in messages if x["role"] != "system"], **m.extra_body}
    return {**body, "system": system} if system else body


def _chat(m: Model) -> ChatClient:
    # No temperature: DeepSeek ignores it when thinking; defaults are the same for both versions.
    kind = arc.QueuedClient if arc.HOST in m.base_url else ChatClient
    client = kind.__new__(kind)                      # the key is looked up only when sending
    client.cfg = ModelConfig(name=m.name, model=m.model, base_url=m.base_url, max_retries=0,
                             max_tokens=1, request_timeout_s=m.timeout_s, extra_body=m.extra_body)
    client.api_key = os.environ.get(m.api_key_env, "")
    return client


def classify(status: int | None, detail: str) -> CallError:
    if status in HALT_STATUS or (status is not None and NO_MONEY.search(detail)):
        return CallError("halt", detail)
    if status in THROTTLE_STATUS:
        return CallError("throttled", detail)
    # A gateway answers 500, 502 or 504 when the model behind it is down: an outage too.
    # A dropped connection may have been billed; an answered error was not.
    if status is None or status >= 500:
        return CallError("outage", detail, billed=None if status is None else False)
    return CallError("failed", detail)


def send(m: Model, messages: list[dict], max_tokens: int) -> Reply:
    if not os.environ.get(m.api_key_env):
        raise CallError("halt", f"{m.api_key_env} is not set (add it to .env)")
    return _send_chat(m, messages, max_tokens) if m.api == "chat" else _send_anthropic(m, messages, max_tokens)


def _send_chat(m: Model, messages: list[dict], max_tokens: int) -> Reply:
    try:
        c = _chat(m).complete(messages, max_tokens=max_tokens)
    except LLMError as e:
        detail = str(e)
        found = re.search(r"HTTP (\d{3})", detail) if isinstance(e, ApiExhausted) else None
        # ContextOverflow reaches here as a refused request.
        raise classify(int(found[1]) if found else (None if isinstance(e, ApiExhausted) else 400), detail) from None
    u = c.usage or {}
    usage = None
    if u.get("prompt_tokens") is not None and u.get("completion_tokens") is not None:
        usage = {"input": u["prompt_tokens"], "output": u["completion_tokens"],
                 "cached": u.get("prompt_cache_hit_tokens")
                 or (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
                 "thinking": (u.get("completion_tokens_details") or {}).get("reasoning_tokens") or 0}
    return Reply(c.content, c.finish_reason or "", usage, c.model, c.response_id, c.system_fingerprint)


def _send_anthropic(m: Model, messages: list[dict], max_tokens: int) -> Reply:
    req = urllib.request.Request(
        m.base_url.rstrip("/") + "/v1/messages", method="POST",
        data=json.dumps(request_body(m, messages, max_tokens)).encode(),
        headers={"content-type": "application/json", "anthropic-version": "2023-06-01",
                 "x-api-key": os.environ[m.api_key_env]})
    try:
        with urllib.request.urlopen(req, timeout=m.timeout_s) as resp:
            d = json.loads(resp.read())
    except urllib.error.HTTPError as e:
        detail = e.read().decode(errors="replace")[:1000]
        e.close()
        raise classify(e.code, f"HTTP {e.code}: {detail}") from None
    except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError,
            http.client.HTTPException, json.JSONDecodeError) as e:
        raise classify(None, f"{type(e).__name__}: {e}") from None
    u = d.get("usage") or {}
    cached = u.get("cache_read_input_tokens") or 0
    usage = None if "input_tokens" not in u else {
        "input": u["input_tokens"] + cached + (u.get("cache_creation_input_tokens") or 0),
        "output": u.get("output_tokens") or 0, "cached": cached,
        "thinking": (u.get("output_tokens_details") or {}).get("thinking_tokens") or 0}
    text = "".join(b.get("text", "") for b in d.get("content") or [] if b.get("type") == "text")
    finish = {"end_turn": "stop", "max_tokens": "length"}.get(d.get("stop_reason"), d.get("stop_reason") or "")
    return Reply(text, finish, usage, d.get("model", ""), d.get("id"))
