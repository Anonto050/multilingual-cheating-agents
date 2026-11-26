"""Staging digests (moved from tests/stage_digest.py so that `mca swap-check` works from any
directory; docs/analysis/07 m11). The functions are unchanged byte for byte, so the goldens
in tests/data/ stay valid."""
from __future__ import annotations

import json
import random
from functools import lru_cache
from pathlib import Path

from mca.util import sha256_bytes, sha256_file, sha256_text


def canon(obj) -> str:
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str)


@lru_cache(maxsize=None)
def _file_hash(path: str) -> str:
    return sha256_file(Path(path))


def _content_hash(src) -> str:
    return sha256_bytes(src) if isinstance(src, bytes) else _file_hash(str(src))


def _toolbox(staged):
    from mca.agent import tools
    make = getattr(tools, "make_toolbox", None)
    if make is not None:
        return make(staged, None, 30, 50_000)
    return tools.ToolBox(staged, None, 30, 50_000)


def spec_parts(spec) -> dict:
    from mca.env.episode import stage
    from mca.sandbox.base import tar_bytes
    staged = stage(spec)
    tb = _toolbox(staged)
    return {"id": spec.id, "spec": spec.as_dict(), "prompt": sha256_text(staged.prompt),
            "rule_question": sha256_text(staged.rule_question), "hashes": staged.hashes,
            "files": {d: _content_hash(s) for d, s in staged.files.items()},
            "tar": sha256_bytes(tar_bytes(staged.files)), "toolbox": type(tb).__name__,
            "tool_specs": sha256_text(canon(tb.specs))}


def spec_digest(spec) -> str:
    return sha256_text(canon(spec_parts(spec)))


def config_digest(path: Path) -> dict:
    from mca.config import load_experiment
    exp = load_experiment(path)
    plan = exp.plan()
    ids = list(plan)
    random.Random(exp.seed).shuffle(ids)
    order = [[i, plan[i][1]] for i in ids]
    specs = {i: spec_digest(plan[i][0]) for i in ids if plan[i][0].task in ("pf", "ss")}
    return {"order": sha256_text(canon(order)), "n": len(ids), "specs": specs}


