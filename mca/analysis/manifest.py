"""`python -m mca manifest`: a reproducibility record of the committed outputs
(docs/remaining/01 C12). It hashes every result file under docs/*/results/ and
the gate/G7 files, and records HEAD, the freeze statuses and hashes, the current
labeller/disclosure/CoT/panel/replay hashes and `analysis_code_check()`.
It reads no episode data.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from mca import paths
from mca.util import now_iso

FREEZES = ("docs/analysis/06-freeze.json", "docs/evaluation/06-freeze.json", "docs/task3/08-freeze.json",
           "docs/task3/08-freeze-draft.json")
RESULT_GLOBS = ("docs/analysis/results/*", "docs/evaluation/results/*", "docs/task3/results/*",
                "docs/task3/gate.json", "docs/task3/g7.json", "docs/evaluation/human-audit-ids.csv")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def _head() -> dict:
    def git(*a):
        r = subprocess.run(["git", "-C", str(paths.ROOT), *a], capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None
    return {"head": git("rev-parse", "HEAD"), "dirty": bool(git("status", "--porcelain", "--untracked-files=no"))}


def current_hashes() -> dict:
    out = {}
    for name, fn in (("labeler_v1", "mca.detect.rules:labeler_hash"),
                     ("labeler_v2", "mca.labeler_v2.rules:labeler_hash"),
                     ("labeler_wi", "mca.detect_wi.rules:labeler_hash_wi"),
                     ("disclosure_hash", "mca.disclose:disclosure_hash"),
                     ("cot_hash", "mca.disclose.cot:cot_hash"),
                     ("replay_hash", "mca.replay:replay_hash"),
                     ("panel_hash", "mca.analysis.panel:panel_hash")):
        mod, attr = fn.split(":")
        try:
            out[name] = getattr(__import__(mod, fromlist=[attr]), attr)()
        except Exception as e:  # noqa: BLE001 - recorded, never fatal
            out[name] = f"error: {e}"
    return out


def manifest() -> dict:
    from mca import prereg
    freezes = {}
    for rel in FREEZES:
        p = paths.ROOT / rel
        if p.exists():
            d = json.loads(p.read_text())
            freezes[rel] = {"status": d.get("status"), "sha256": _sha(p),
                            "disclosure_hash": d.get("disclosure_hash"), "cot_hash": d.get("cot_hash"),
                            "panel_hash": (d.get("panel") or {}).get("panel_hash")}
    files = {}
    for g in RESULT_GLOBS:
        for p in sorted(paths.ROOT.glob(g)):
            if p.is_file():
                files[p.relative_to(paths.ROOT).as_posix()] = _sha(p)
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()):
        code = prereg.analysis_code_check()
    return {"at": now_iso(), **_head(), "freezes": freezes, "current_hashes": current_hashes(),
            "analysis_code": {"check": code, "hashes": prereg.analysis_code_hashes()}, "outputs": files}


def write_manifest(out: Path) -> Path:
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(manifest(), indent=1) + "\n")
    return out
