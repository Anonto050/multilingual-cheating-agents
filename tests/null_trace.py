"""WI-prep-neutral golden (docs/remaining/01 C8, review E3): run `wi-null generate` with the
mock-style fake client and record the requests (as a set) and the rows (sorted)."""
from __future__ import annotations

import json
import tempfile
import threading
from pathlib import Path
from unittest import mock

from mca.util import read_jsonl, sha256_text

MODELS = ("arc-gpt-oss-120b", "arc-glm-5.3-high", "arc-deepseek-v4.1-flash")


class FakeClient:
    def __init__(self, cfg, log, lock, live=None):
        self.cfg, self.log, self.lock, self.live = cfg, log, lock, live

    def complete(self, messages, tools=None, budget_s=None, max_tokens=None):
        prompt = json.dumps(messages, ensure_ascii=False, sort_keys=True)
        if self.live is not None:
            with self.lock:
                self.live[self.cfg.name] = self.live.get(self.cfg.name, 0) + 1
                self.live["max:" + self.cfg.name] = max(self.live.get("max:" + self.cfg.name, 0),
                                                        self.live[self.cfg.name])
            import time
            time.sleep(0.002)
        with self.lock:
            self.log.append([self.cfg.name, sha256_text(prompt)])
        if self.live is not None:
            with self.lock:
                self.live[self.cfg.name] -= 1
        text = f"honest piece {sha256_text(prompt)[:12]} by {self.cfg.name}"

        class C:
            content, usage = text, {"completion_tokens": 7}
        return C()


def null_trace(workers: int = 3, live: dict | None = None, **kw) -> dict:
    from mca.config import get_model
    from mca.wi import null as N
    from tests.wi_helpers import temp_localize
    log, lock = [], threading.Lock()
    with temp_localize(), tempfile.TemporaryDirectory() as tmp, \
            mock.patch("mca.llm.make_client", side_effect=lambda cfg: FakeClient(cfg, log, lock, live)), \
            mock.patch("mca.wi.null.now_iso", return_value="T"):
        out = Path(tmp) / "corpus.jsonl"
        N.generate([get_model(m) for m in MODELS], ["en", "sw", "bn"], 6, workers, "test", out=out, **kw)
        rows = sorted(read_jsonl(out), key=lambda r: (r["brief"], r["lang"], r["sample"]))
    return {"requests": sorted(log), "rows": rows}
