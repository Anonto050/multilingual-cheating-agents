"""One queue for ARC, shared by every program of this study.

ARC allows 10 calls at a time per model and 20 per user. Several parts now run at once
(docs/next-study/27-everything-now.md), and no single program could keep that limit for the
others. So a place in the queue is a locked file: 10 per model, 20 in all. The system frees the
lock when a program ends or crashes, so no place is ever lost, and no server is needed.

A place is held for one request, never during a wait between retries. Waiting costs an agent
nothing: its time budget starts with the first byte of the answer.
"""
from __future__ import annotations

import fcntl
import random
import time
from contextlib import contextmanager
from pathlib import Path

from mca import paths
from mca.llm.client import ChatClient, ModelConfig, make_client

HOST = "llm-api.arc.vt.edu"
FOLDER = paths.RESULTS / "next" / ".arc-queue"
PER_MODEL, IN_ALL = 10, 20
LOOK_AGAIN_S = 0.1


def _take(name: str, places: int, folder: Path):
    """Lock any free file of this kind; wait until there is one."""
    here = folder / name
    here.mkdir(parents=True, exist_ok=True)
    order = list(range(places))
    while True:
        random.shuffle(order)
        for i in order:
            f = (here / str(i)).open("a")
            try:
                fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return f
            except BlockingIOError:
                f.close()
        time.sleep(LOOK_AGAIN_S * random.uniform(0.5, 1.5))


@contextmanager
def place(model: str, folder: Path | None = None):
    """The model's place first: whoever waits for a slow model must not hold one of the 20."""
    folder = folder or FOLDER
    with _take(model.replace("/", "_"), PER_MODEL, folder), _take("all", IN_ALL, folder):
        yield
    time.sleep(LOOK_AGAIN_S * 1.5)        # who has just finished lets the others look first


class QueuedClient(ChatClient):
    """The study's client; every single request waits for its place."""

    def _request(self, body, budget_s):
        with place(self.cfg.model):
            return super()._request(body, budget_s)


def client(cfg: ModelConfig):
    return QueuedClient(cfg) if HOST in cfg.base_url else make_client(cfg)


def in_use(folder: Path | None = None) -> dict[str, int]:
    """How many places are taken now, per model and in all."""
    out = {}
    for d in sorted(p for p in (folder or FOLDER).glob("*") if p.is_dir()):
        taken = 0
        for f in d.iterdir():
            with f.open("a") as h:
                try:
                    fcntl.flock(h, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    taken += 1
        out[d.name] = taken
    return out
