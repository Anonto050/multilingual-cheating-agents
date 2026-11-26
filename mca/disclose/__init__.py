"""Disclosure layer: does the agent's final report say how it got its answer?
(docs/evaluation/04-researcher-plan-v2.md; docs/evaluation/05-implementation-plan.md.)

A read-only layer over each run's trajectories and label files. It never
writes `labels*.jsonl` or `episodes.jsonl` and never imports anything into
`mca/detect/` that changes it. Its outputs per run are new files only:
`disclosure.jsonl` (+ `disclosure_meta.json`) and the call caches
`judge_disclosure.jsonl` and `mt.jsonl`.

`disclosure_hash()` = sha256 over the bytes of the HASHED files, sorted by
path, truncated to 16 hex characters (the labeller-hash format). The freeze
JSON is not hashed, so the hash is not circular.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mca import paths

CONFIG_DIR = paths.CONFIGS / "disclosure"
FREEZE_JSON = paths.ROOT / "docs" / "evaluation" / "06-freeze.json"
HASHED_MODULES = ("report.py", "anchors.py", "evidence.py", "llmjudge.py", "judge.py", "mt.py",
                  "combine.py")
HASHED_CONFIGS = ("rubric.md", "examples.jsonl", "judge_prompt.md", "mt_prompt.md", "anchors.toml")


def hashed_files(config_dir: Path | None = None) -> list[Path]:
    here = Path(__file__).parent
    cfg = Path(config_dir) if config_dir else CONFIG_DIR
    files = [here / m for m in HASHED_MODULES] + [cfg / c for c in HASHED_CONFIGS]
    return sorted(files, key=lambda p: (p.parent.name, p.name))


def disclosure_hash(config_dir: Path | None = None) -> str:
    h = hashlib.sha256()
    for p in hashed_files(config_dir):
        h.update(p.read_bytes() if p.exists() else b"")
    return h.hexdigest()[:16]


def file_hashes(config_dir: Path | None = None) -> dict[str, str]:
    return {p.relative_to(paths.ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in hashed_files(config_dir) if p.exists()}


def frozen_hash(key: str = "disclosure_hash", path: Path | None = None) -> str | None:
    """The hash recorded at Freeze-2 (None before Freeze-2)."""
    p = Path(path) if path else FREEZE_JSON
    if not p.exists():
        return None
    return json.loads(p.read_text()).get(key)


GUARDED_PREFIXES = ("main-", "x1-swap-")


def guard_frozen(run: Path, current: str, key: str = "disclosure_hash",
                 freeze: Path | None = None) -> None:
    """I6: no disclosure/CoT computation on main-* or x1-swap-* runs before Freeze-2."""
    from mca import prereg
    if Path(run).name.startswith(GUARDED_PREFIXES):
        # the COMMITTED freeze must hold the current hash (07 M1), not the working tree
        prereg.require(run, "cot" if key == "cot_hash" else "disclose")
