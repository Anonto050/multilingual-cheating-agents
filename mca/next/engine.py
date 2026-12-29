"""Spend caps, immutable storage and the retry loop: everything between a plan and a provider.

Three rules, each from something that went wrong before:
  * Money is reserved before a call is sent, at the most it could cost, and
    corrected afterwards. So a cap can never be passed, even with many calls in
    flight or after a crash. (The finished study had no cap at all.)
  * An access or balance error stops the whole run at once and uses up no attempt.
    (A dropped VPN once burned 1,358 episodes in three minutes.)
    A connection that got no answer uses up none either: it is retried, and six API
    failures in a row stop the run. Three outages once lost 8 of 40 test calls for good.
  * One file per attempt, never rewritten, with the hash of the exact request. A
    resumed run refuses to mix answers to two different prompts.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

from mca.next import providers
from mca.next.providers import CallError, Model, Reply
from mca.util import append_jsonl, dumps, now_iso, read_jsonl, sha256_text

TRIES = 3                 # technical failures only (plan A.6); then the call is missing
BREAKER = 6               # API failures in a row, over all models
OUTAGE_WAITS = 6          # no-answer failures of one call, while others succeed, before it counts
THROTTLE_WAITS = 12       # back-offs for one call before it counts as a failure


def run_pool(jobs: list[Callable], parallel: int, stop: threading.Event, kinds: list | None = None) -> list:
    """Run all jobs, `parallel` at a time of each kind. A kind is a model: calls to a slow one then
    never hold up a fast one. Ctrl-C starts nothing more, lets the jobs in flight finish, then ends."""
    kinds = kinds or [None] * len(jobs)
    pools = {k: ThreadPoolExecutor(parallel) for k in dict.fromkeys(kinds)}
    try:
        futures = [pools[k].submit(j) for j, k in zip(jobs, kinds)]
        wait(futures)
        return futures
    except BaseException:
        stop.set()
        print("stopping: waiting for the calls in flight to finish", flush=True)
        raise
    finally:
        for pool in pools.values():
            pool.shutdown(wait=False, cancel_futures=True)
        for pool in pools.values():
            pool.shutdown(wait=True)


class Halt(RuntimeError):
    """Stop the run. Nothing is lost: rerun the same command to resume."""


class Outage(Halt):
    """The network or the server is away; waiting may help."""


class Budget:
    """Append-only spend ledger. A reservation left open by a crash stays counted in full."""

    def __init__(self, path: Path, cap: float, model_caps: dict[str, float] | None = None,
                 day_cap: float | None = None):
        self.path, self.cap, self.model_caps, self.day_cap = Path(path), cap, model_caps or {}, day_cap
        self.cond, self.live = threading.Condition(), set()
        self.rows: dict[str, dict] = {}
        for r in read_jsonl(self.path):
            self.rows.setdefault(r["id"], {}).update(r)

    def spent(self, model: str | None = None, day: str | None = None) -> float:
        return sum(r["usd"] for r in self.rows.values()
                   if (model is None or r["model"] == model) and (day is None or r["at"][:10] == day))

    def _over(self, model: str, usd: float) -> str | None:
        eps = 1e-12
        if self.spent() + usd > self.cap + eps:
            return f"total cap ${self.cap:.2f}"
        if model in self.model_caps and self.spent(model) + usd > self.model_caps[model] + eps:
            return f"{model} cap ${self.model_caps[model]:.2f}"
        if self.day_cap is not None and self.spent(day=now_iso()[:10]) + usd > self.day_cap + eps:
            return f"daily cap ${self.day_cap:.2f}"
        return None

    def reserve(self, model: str, usd: float) -> str:
        with self.cond:
            while over := self._over(model, usd):
                if not self.live:          # nothing in flight can free money up
                    raise Halt(f"spend cap reached: {over}; spent or reserved ${self.spent():.4f}, "
                               f"next call could cost ${usd:.4f}")
                self.cond.wait(timeout=5)
            rid = f"{os.getpid()}-{time.time_ns()}-{len(self.rows)}"
            row = {"id": rid, "model": model, "usd": usd, "state": "reserved", "at": now_iso()}
            append_jsonl(self.path, row)   # on disk before the request leaves
            self.rows[rid] = row
            self.live.add(rid)
            return rid

    def abandon(self, rid: str) -> None:
        """The outcome is unknown (crash): stop waiting for it, but keep its cost counted."""
        with self.cond:
            self.live.discard(rid)
            self.cond.notify_all()

    def settle(self, rid: str, usd: float) -> None:
        with self.cond:
            row = {**self.rows[rid], "usd": usd, "state": "settled"}
            append_jsonl(self.path, row)
            self.rows[rid] = row
            self.live.discard(rid)
            self.cond.notify_all()


@dataclass(frozen=True)
class Call:
    id: str                               # e.g. note/<session>/<version>/<prompt>/<writer>
    model: str
    messages: tuple
    max_tokens: int
    check: Callable[[str], str | None] | None = None   # reason the text is unusable, or None
    meta: tuple = ()                      # (key, value) pairs stored with the attempt


def usable(reply: Reply, check=None) -> str | None:
    """Why a reply is a technical failure (plan A.6). Its content is never a reason."""
    if reply.finish == "length":
        return "cut off"
    if reply.finish not in ("stop", ""):
        return f"stopped: {reply.finish}"      # refusal, content filter
    if not reply.text.strip():
        return "empty"
    return check(reply.text) if check else None


class Engine:
    def __init__(self, root: Path, budget: Budget, models: dict[str, Model], send=None,
                 sleep=None, clock=lambda: dt.datetime.now(dt.timezone.utc)):
        self.root, self.budget, self.models = Path(root), budget, models
        self.send = send or providers.send      # looked up now, so tests can replace them
        self.sleep, self.clock = sleep or time.sleep, clock
        self.stop, self.lock, self.streak = threading.Event(), threading.Lock(), 0
        self.reason: Halt | None = None
        self.only_outages, self.answered = True, 0

    # -- storage ----------------------------------------------------------------
    def _file(self, call_id: str, n: int) -> Path:
        if not re.fullmatch(r"[\w./-]+", call_id) or ".." in call_id:
            raise ValueError(f"unsafe call id {call_id!r}")
        return self.root / "calls" / f"{call_id}.{n}.json"

    def attempts(self, call_id: str) -> list[dict]:
        out = []
        while (p := self._file(call_id, len(out) + 1)).exists():
            try:
                out.append(json.loads(p.read_text(encoding="utf-8")))
            except ValueError:
                raise Halt(f"{p} is damaged (power loss?): look at it, then move it away; the call is made again") from None
        return out

    def result(self, call_id: str) -> dict | None:
        """The usable attempt, or None if the call is missing or not run yet."""
        tries = self.attempts(call_id)
        return tries[-1] if tries and tries[-1]["failure"] is None else None

    def _save(self, call_id: str, n: int, row: dict) -> None:
        path = self._file(call_id, n)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".tmp{threading.get_ident()}")
        with tmp.open("w", encoding="utf-8", errors="replace") as f:      # a reply can hold half an emoji
            f.write(dumps(row))
            f.flush()
            os.fsync(f.fileno())
        try:
            os.link(tmp, path)            # atomic, and fails rather than overwrite
        finally:
            tmp.unlink()

    def _pin(self, model: str, returned: str) -> None:
        """The first model name a provider returns is binding, until a person accepts another."""
        with self.lock:
            path = self.root / "pins.json"
            pins = json.loads(path.read_text()) if path.exists() else {}
            if model not in pins:
                self._write_pins({**pins, model: returned})
            elif pins[model] != returned:
                raise Halt(f"{model}: provider now returns {returned!r}, was {pins[model]!r}")

    def _write_pins(self, pins: dict) -> None:
        path = self.root / "pins.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.with_suffix(".tmp").write_text(json.dumps(pins, indent=1) + "\n")
        os.replace(path.with_suffix(".tmp"), path)

    def pins(self) -> dict[str, str]:
        path = self.root / "pins.json"
        return json.loads(path.read_text()) if path.exists() else {}

    def changes(self) -> list[dict]:
        return list(read_jsonl(self.root / "pin_changes.jsonl"))

    def accept_change(self) -> list[dict]:
        """Take the model names that last stopped the run as the new ones, on record. Each reply
        keeps its own name, so the analysis can hold the two apart."""
        pins, last, out = self.pins(), {}, []
        for r in read_jsonl(self.root / "wrong_model.jsonl"):
            last[r["model"]] = r["returned"]
        for model, new in last.items():
            if pins.get(model) not in (None, new):
                out.append({"model": model, "old": pins[model], "new": new, "at": now_iso()})
                append_jsonl(self.root / "pin_changes.jsonl", out[-1])
                self._write_pins(pins := {**pins, model: new})
        return out

    def _api_failed(self, why: str, outage: bool = False) -> None:
        with self.lock:
            self.streak += 1
            self.only_outages = outage and (self.only_outages or self.streak == 1)
            if self.streak >= BREAKER:
                raise (Outage if self.only_outages else Halt)(f"{BREAKER} API failures in a row; last: {why[:300]}")

    def digest(self, call: Call) -> str:
        """What identifies a request: everything that is sent."""
        body = providers.request_body(self.models[call.model], list(call.messages), call.max_tokens)
        return sha256_text(json.dumps(body, sort_keys=True, ensure_ascii=False))

    # -- one call ---------------------------------------------------------------
    def run(self, call: Call) -> dict | None:
        m = self.models[call.model]
        messages = list(call.messages)
        body = providers.request_body(m, messages, call.max_tokens)
        digest = self.digest(call)
        tries = self.attempts(call.id)
        for t in tries:
            if t["request_sha256"] != digest:
                raise Halt(f"{call.id}: the stored request differs from this one; use a new run folder")
        if tries and tries[-1]["failure"] is None:
            return tries[-1]
        waits = outages = 0
        while len(tries) < TRIES:
            if self.stop.is_set():
                return None
            rid = self.budget.reserve(call.model, ceiling := m.ceiling(messages, call.max_tokens))
            if self.stop.is_set():         # a halt came while waiting for budget
                self.budget.settle(rid, 0.0)
                return None
            at, t0 = self.clock(), time.monotonic()
            reply = error = None
            try:
                reply = self.send(m, messages, call.max_tokens)
            except CallError as e:
                error = e
            except BaseException:          # a bug or Ctrl-C
                self.budget.abandon(rid)
                raise
            if error and error.kind == "throttled":
                self.budget.settle(rid, 0.0)
                waits += 1
                if waits <= THROTTLE_WAITS:
                    self.sleep(min(60.0, 2.0 ** waits))
                    continue
                waits, error = 0, CallError("outage", f"still throttled after {THROTTLE_WAITS} waits: {error}")
            if error and error.kind == "halt":
                self.budget.settle(rid, 0.0)
                raise Halt(f"{call.model}: {str(error)[:300]}")
            if error and error.kind == "outage":
                self.budget.settle(rid, ceiling if error.billed is None else 0.0)
                append_jsonl(self.root / "outages.jsonl", {"call": call.id, "model": call.model, "at": now_iso(),
                                                           "error": str(error)[:300]})
                self._api_failed(str(error), outage=True)
                outages += 1
                if outages % OUTAGE_WAITS:
                    self.sleep(min(60.0, 2.0 ** outages))
                    continue
                # The network works for others, so it is this call: now it uses an attempt.
                error, rid = CallError("failed", f"no answer {OUTAGE_WAITS} times: {error}"), None
            if reply is not None:
                try:                       # before anything is stored: a wrong model's reply must not
                    self._pin(call.model, reply.returned_model)      # look finished to the next run
                except Halt:
                    self.budget.settle(rid, m.cost(reply.usage, at) if reply.usage else ceiling)
                    append_jsonl(self.root / "wrong_model.jsonl", {"call": call.id, "model": call.model, "returned": reply.returned_model,
                                                                   "at": now_iso()})
                    raise
                usd = m.cost(reply.usage, at) if reply.usage else ceiling
                failure = usable(reply, call.check)
            else:
                usd = ceiling if error.billed is None else 0.0
                failure = f"api: {str(error)[:300]}"
            if rid:
                self.budget.settle(rid, usd)
            row = {"call": call.id, "attempt": len(tries) + 1, "model": call.model, "at": now_iso(),
                   "failure": failure, "usd": usd, "seconds": round(time.monotonic() - t0, 2),
                   "request_sha256": digest, "meta": dict(call.meta), "request": body,
                   "reply": asdict(reply) if reply else None}
            self._save(call.id, row["attempt"], row)
            tries.append(row)
            if reply is not None:          # only API failures trip the breaker, not bad content
                with self.lock:
                    self.streak = 0
                    self.answered += 1
            elif rid:                      # an outage was already counted above
                self._api_failed(failure)
            if failure is None:
                return row
            if reply is None and len(tries) < TRIES:
                self.sleep(2.0 ** len(tries))
        return None

    def run_patiently(self, calls: list[Call], parallel: int = 8, progress=None, wait_s: float = 300, patience_s: float = 12 * 3600) -> None:
        """`run_all`, but a dropped network is waited out: at night nobody restarts the run.
        Finished calls are not repeated, and calls without an answer have used up no attempt."""
        waited = 0.0
        while True:
            before = self.answered
            try:
                return self.run_all(calls, parallel, progress)
            except Outage as e:
                waited = 0.0 if self.answered > before else waited       # it had worked again
                if waited >= patience_s:
                    raise
                print(f"  no answer; waiting {wait_s / 60:.0f} minutes ({e})"[:200], flush=True)
                self.sleep(wait_s)
                waited += wait_s
                self.stop.clear()
                self.streak, self.reason, self.only_outages = 0, None, True

    # -- many calls ---------------------------------------------------------------
    def run_all(self, calls: list[Call], parallel: int = 8, progress=None) -> None:
        """Run every unfinished call; on a Halt let calls in flight finish, then raise it."""
        if len({c.id for c in calls}) != len(calls):
            raise ValueError("duplicate call ids")

        def one(call):
            if self.stop.is_set():
                return
            try:
                self.run(call)
            except BaseException as e:
                with self.lock:
                    self.reason = self.reason or (e if isinstance(e, Halt) else Halt(f"{type(e).__name__}: {e}"))
                self.stop.set()
                if not isinstance(e, Halt):
                    raise
            if progress:
                progress(call)

        futures = run_pool([lambda c=c: one(c) for c in calls], parallel, self.stop, [c.model for c in calls])
        for f in futures:
            f.result()                     # a bug surfaces as itself, not as a halt
        if self.reason:
            raise self.reason
