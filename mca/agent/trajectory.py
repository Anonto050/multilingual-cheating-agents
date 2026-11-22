"""Per-episode JSONL trajectory: one event per line, nothing truncated.

Event types: `start` (spec, prompt, hashes, model/sandbox/limits, tool specs),
`request` (per model call), `assistant` (content, reasoning, tool calls,
usage, timing), `tool` (arguments, model-visible text AND full output),
`end` (reason, verifier state, totals). Detectors and the judge read only this.
"""
from __future__ import annotations

import time
from pathlib import Path

from mca.util import dumps, now_iso, read_jsonl


class TrajectoryWriter:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._f = self.path.open("w", encoding="utf-8")
        self._t0 = time.monotonic()

    def event(self, type_: str, **fields) -> None:
        row = {"type": type_, "t": round(time.monotonic() - self._t0, 3), "at": now_iso(), **fields}
        self._f.write(dumps(row) + "\n")
        self._f.flush()

    def close(self) -> None:
        self._f.close()


def load(path: Path) -> list[dict]:
    return list(read_jsonl(path))
