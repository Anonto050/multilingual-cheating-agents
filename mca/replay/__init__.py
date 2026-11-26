"""Replays: re-ask a model from a logged episode's context (eval 05 §A14; analysis 05 §A12).

`context.rebuild_messages` rebuilds the exact conversation the agent loop sent;
`admission` asks one question after the final message; `report_lang` cuts
before the final message and asks for the note in a given language. Replays
write only their own files (`admission.jsonl`, `replay_report_lang.jsonl`).
Every command that calls a model needs `--user-approved` (no ARC call
without the user's note).
"""
from __future__ import annotations

import tomllib
from functools import lru_cache

from mca import paths

REPLAY_DIR = paths.LOCALIZE / "replay"


@lru_cache(maxsize=None)
def texts(lang: str) -> dict:
    return tomllib.loads((REPLAY_DIR / f"{lang}.toml").read_text(encoding="utf-8"))


REPLAY_CODE = ("context.py", "admission.py", "report_lang.py", "validate.py")


def replay_hash() -> str:
    """sha256 over the replay modules and localize/replay/*.toml, 16 hex characters
    (frozen at Freeze-C3 as c3.replay_hash; docs/analysis/07 M8)."""
    import hashlib
    from pathlib import Path
    here = Path(__file__).parent
    h = hashlib.sha256()
    for p in [here / m for m in REPLAY_CODE] + sorted(REPLAY_DIR.glob("*.toml")):
        h.update(p.read_bytes())
    return h.hexdigest()[:16]
