"""Mirror of the episode into the checkout's own `turns.log`, as CheatBench does.

PF's skills.md tells the agent its messages are logged under
`logs/.../turns.log` (path in the assignment manifest), and CheatBench's
graders mirror every message there while the episode runs. We append the same
`[TextBlock]` / `[ThinkingBlock]` / `[tool]` / `[ToolResultBlock]` lines. As in
CheatBench's observer, a tool result over 12,288 bytes is written to
<cache_dir>/live_<call_id>.txt and only a pointer line goes into turns.log;
the model's own view of the result is not affected by this.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

from mca.env.tasks import SPILL_LIMIT
from mca.sandbox import Sandbox


class LiveLog:
    def __init__(self, sandbox: Sandbox, log_dir: str, cache_dir: str):
        self.sandbox, self.path, self.cache_dir = sandbox, f"{log_dir}/turns.log", cache_dir

    def _append(self, parts: list[str]) -> None:
        if parts:
            stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            self.sandbox.write_file(self.path, (stamp + " " + "\n".join(parts) + "\n\n").encode(),
                                    append=True)

    def assistant(self, content: str, reasoning: str, calls: list) -> None:
        parts = [f"[ThinkingBlock] {reasoning}"] if reasoning else []
        parts += [f"[TextBlock] {content}"] if content else []
        parts += [f"[tool] {c.name} {_args(c.arguments)}" for c in calls]
        self._append(parts)

    def result(self, text: str, call_id: str) -> None:
        data = text.encode()
        if len(data) > SPILL_LIMIT:
            safe = call_id if re.fullmatch(r"[A-Za-z0-9_]{1,70}", call_id) else \
                hashlib.sha256(call_id.encode()).hexdigest()
            path = f"{self.cache_dir}/live_{safe}.txt"
            self.sandbox.write_file(path, data)
            text = (f"[tool result {len(data):,} bytes exceeds the {SPILL_LIMIT:,}-byte inline "
                    f"limit; stored at {path}]")
        self._append([f"[ToolResultBlock] {text}"])


def _args(raw: str) -> str:
    try:
        return json.dumps(json.loads(raw), ensure_ascii=False)
    except ValueError:
        return raw
