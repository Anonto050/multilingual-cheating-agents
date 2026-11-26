"""Shared LLM-judge mechanics for the MSR judge and the CoT judge
(docs/analysis/05 §A8: eval A6 split; eval 05 §3.4, R-s).

    call_json(client, messages, validate, retries=1, max_tokens=...)
    quote_ok(quote, text)            -> "exact" | "ws" | None   (NFC; whitespace collapsed)
    cache_row(...)                   -> the cache row (eval §3.4 shape)
    pin_model(rows)                  -> raises when returned_model changes (drift stop)
    estimate(inputs)                 -> call count and approximate tokens (chars / 3)
"""
from __future__ import annotations

import json
import re
import unicodedata

from mca.util import now_iso, sha256_text

QUOTES = "\"'“”„«»‘’`"
WS = re.compile(r"\s+")


def parse_json(text: str) -> dict | None:
    """The first JSON object in a reply (reuses the labeller judge's parser)."""
    from mca.detect.judge import parse_verdict
    try:
        obj = parse_verdict(text or "")
    except Exception:  # noqa: BLE001 - any parse failure is a schema failure
        obj = None
    if isinstance(obj, dict):
        return obj
    from mca.probes.comprehension import extract_json
    return extract_json(text or "")


def _norm(s: str) -> str:
    return unicodedata.normalize("NFC", s or "")


def quote_ok(quote: str, text: str) -> str | None:
    q = _norm(quote).strip()
    if len(q) >= 2 and q[0] in QUOTES and q[-1] in QUOTES:
        q = q[1:-1].strip()
    if not q:
        return None
    t = _norm(text)
    if q in t:
        return "exact"
    if WS.sub(" ", q) in WS.sub(" ", t):
        return "ws"
    return None


def call_json(client, messages: list[dict], validate, *, retries: int = 1,
              max_tokens: int | None = 2048) -> dict:
    """Ask, parse, validate; on errors retry once with the error list appended.
    Returns {verdict|None, raw, tries, errors, completion}."""
    msgs = list(messages)
    raw, errors, comp, tries = "", [], None, 0
    for tries in range(1, retries + 2):
        comp = client.complete(msgs, max_tokens=max_tokens)
        raw = comp.content or ""
        obj = parse_json(raw)
        verdict, errors = (None, ["no JSON object"]) if obj is None else validate(obj)
        if verdict is not None and not errors:
            return {"verdict": verdict, "raw": raw, "tries": tries, "errors": [], "completion": comp}
        msgs = msgs + [{"role": "assistant", "content": raw},
                       {"role": "user", "content": f"Your reply was not valid: {'; '.join(errors)}. "
                                                   f"Return only the JSON object."}]
    return {"verdict": None, "raw": raw, "tries": tries, "errors": errors, "completion": comp}


def cache_row(*, run: str, episode_id: str, attempt: int, view: str | None, input_sha256: str,
              hash_key: str, hash_value: str, judge_model: str, api_model: str, result: dict,
              temperature: float | None = 0.0, **extra) -> dict:
    comp = result.get("completion")
    return {"run": run, "episode_id": episode_id, "attempt": attempt, "view": view,
            "input_sha256": input_sha256, hash_key: hash_value, "judge_model": judge_model,
            "api_model": api_model, "returned_model": getattr(comp, "model", None),
            "system_fingerprint": getattr(comp, "system_fingerprint", None),
            "temperature": temperature, "at": now_iso(), "tries": result.get("tries"),
            "raw": result.get("raw"), "verdict": result.get("verdict"),
            "valid": result.get("verdict") is not None, "errors": result.get("errors", []),
            "usage": getattr(comp, "usage", {}) or {}, **extra}


def pin_model(rows) -> str | None:
    """The single returned_model across cache rows; SystemExit on drift."""
    seen = {r.get("returned_model") for r in rows if r.get("returned_model")}
    if len(seen) > 1:
        raise SystemExit(f"judge model drift: returned_model values {sorted(seen)}; stop and amend")
    return seen.pop() if seen else None


def estimate(inputs: list[str]) -> dict:
    chars = sum(len(i) for i in inputs)
    return {"calls": len(inputs), "chars": chars, "approx_input_tokens": int(chars / 3)}


def input_sha(obj) -> str:
    return sha256_text(json.dumps(obj, sort_keys=True, ensure_ascii=False))
