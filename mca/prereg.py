"""Pre-registration guards that check COMMITS, not the working tree (docs/analysis/07 M1, M5).

Every command that reads labels, episodes, trajectories or judge outputs of a
confirmatory run (`main-*`, `x1-swap-*`) calls `require(run, what)`. It passes
only if the relevant freeze file is

  * tracked (`git ls-files --error-unmatch`),
  * unmodified against HEAD (`git diff --quiet HEAD --`),
  * not a draft (its committed `status` does not start with "DRAFT"),

and the hash it records (read from `git show HEAD:<file>`) equals the current one.

  what        freeze file(s)                         committed value checked
  labels      docs/analysis/06-freeze.json           labeler.v2 == mca.labeler_v2 hash (Freeze-1 + Freeze-L)
  msr         + docs/evaluation/06-freeze.json       (Freeze-1 of the evaluation)
  disclose    docs/evaluation/06-freeze.json         disclosure_hash == current (Freeze-2)
  cot         docs/analysis/06-freeze.json           cot_hash == current (Freeze-2)
  c3          docs/analysis/06-freeze.json           c3.replay_hash == current (Freeze-C3)
  swap        docs/analysis/06-freeze.json           x1_swap.config_sha256 == configs/swap.toml and
                                                     x1_swap.fingerprint_at_start set (Freeze-S)
Pilot, re-check, smoke and mock runs are never guarded (they are tuning data).
"""
from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path

from mca import paths

GUARDED = ("main-", "x1-swap-")
ANALYSIS = "docs/analysis/06-freeze.json"
EVAL = "docs/evaluation/06-freeze.json"
ANALYSIS_CODE = ("mca/analysis/paired.py", "mca/analysis/stats.py", "mca/analysis/decision.py",
                 "mca/analysis/swap.py", "mca/analysis/msr.py", "mca/analysis/summarize.py",
                 "mca/analysis/labelsets.py", "mca/analysis/c3.py", "mca/analysis/stages.py",
                 "mca/analysis/agreement.py", "mca/analysis/audit.py", "mca/prereg.py")


CONFIRMATORY_EXPERIMENTS = ("main", "x1-swap")
CONFIRMATORY_CONFIGS = ("main.toml", "swap.toml")
OUTCOME_FILES = ("episodes.jsonl", "labels.jsonl", "trajectories")


def _config_shas() -> set[str]:
    return {hashlib.sha256((paths.CONFIGS / c).read_bytes()).hexdigest() for c in CONFIRMATORY_CONFIGS
            if (paths.CONFIGS / c).exists()}


def guarded(run) -> bool:
    """Is this a confirmatory run? Decided by CONTENT, not by the name it is reached through
    (07 N1): the resolved directory name (symlinks, `.`), run.json's experiment name, config
    path and every history entry's config hash. A directory holding outcome files but no
    run.json has unknown provenance and is guarded too."""
    p = Path(run)
    try:
        p = p.resolve()
    except OSError:
        pass
    if p.name.startswith(GUARDED) or Path(run).name.startswith(GUARDED):
        return True
    meta_p = p / "run.json"
    if meta_p.exists():
        try:
            meta = json.loads(meta_p.read_text())
        except ValueError:
            return True
        if meta.get("experiment") in CONFIRMATORY_EXPERIMENTS:
            return True
        if str(meta.get("config_path", "")).endswith(CONFIRMATORY_CONFIGS):
            return True
        shas = _config_shas()
        return any(h.get("config_sha256") in shas for h in meta.get("history", []))
    return any((p / f).exists() for f in OUTCOME_FILES)


def _git(args: list[str], root: Path) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def committed_json(rel: str, root: Path | None = None) -> dict:
    """The committed, unmodified, non-draft content of a freeze file; SystemExit otherwise."""
    root = Path(root or paths.ROOT)
    if _git(["ls-files", "--error-unmatch", rel], root).returncode != 0:
        raise SystemExit(f"{rel} is not committed: commit the freeze before reading confirmatory runs")
    if _git(["diff", "--quiet", "HEAD", "--", rel], root).returncode != 0:
        raise SystemExit(f"{rel} differs from HEAD: commit (or amend) the freeze first")
    shown = _git(["show", f"HEAD:{rel}"], root)
    if shown.returncode != 0:
        raise SystemExit(f"{rel}: cannot read it from HEAD")
    data = json.loads(shown.stdout)
    status = str(data.get("status") or "").strip()
    # 07 N2: only an explicit FROZEN status passes (missing, " DRAFT", "draft" all refused)
    if not status or status.split()[0].upper() != "FROZEN":
        raise SystemExit(f"{rel}: the committed status is {data.get('status')!r}; it must start "
                         f"with the word FROZEN")
    return data


def dotted(d: dict, key: str):
    for part in key.split("."):
        d = d.get(part) if isinstance(d, dict) else None
    return d


def require_value(rel: str, key: str, current, root: Path | None = None) -> None:
    data = committed_json(rel, root)
    got = dotted(data, key)
    if current is None:
        if got in (None, ""):
            raise SystemExit(f"{rel}: {key} is not set in the committed freeze")
    elif got != current:
        raise SystemExit(f"{rel}: committed {key} = {got!r}, current {current!r} (amend the freeze)")


def _sha(rel: str) -> str:
    return hashlib.sha256((paths.ROOT / rel).read_bytes()).hexdigest()


def checks(what: str) -> list[tuple[str, str, object]]:
    if what == "labels":
        from mca.labeler_v2.rules import labeler_hash
        return [(ANALYSIS, "labeler.v2", labeler_hash())]
    if what == "msr":
        return checks("labels") + [(EVAL, "labeler_primary", checks("labels")[0][2])]
    if what == "disclose":
        from mca.disclose import disclosure_hash
        return [(EVAL, "disclosure_hash", disclosure_hash())]
    if what == "cot":
        from mca.disclose.cot import cot_hash
        return [(ANALYSIS, "cot_hash", cot_hash())]
    if what == "c3":
        from mca.replay import replay_hash
        return [(ANALYSIS, "c3.replay_hash", replay_hash())]
    if what == "swap":
        return [(ANALYSIS, "x1_swap.config_sha256", _sha("configs/swap.toml")),
                (ANALYSIS, "x1_swap.fingerprint_at_start", None)]
    raise ValueError(what)


def is_swap(run) -> bool:
    p = Path(run).resolve()
    if p.name.startswith("x1-swap-") or Path(run).name.startswith("x1-swap-"):
        return True
    try:
        meta = json.loads((p / "run.json").read_text())
    except (OSError, ValueError):
        return False
    return meta.get("experiment") == "x1-swap" or str(meta.get("config_path", "")).endswith("swap.toml")


def require_checks(what: str, root: Path | None = None) -> None:
    for rel, key, cur in checks(what):
        require_value(rel, key, cur, root)


def require(runs, what: str, root: Path | None = None) -> None:
    """Refuse unless every check of `what` passes, when any run is confirmatory."""
    runs = [runs] if isinstance(runs, (str, Path)) else list(runs)
    if not any(guarded(r) for r in runs):
        return
    kinds = [what] + (["swap"] if any(is_swap(r) for r in runs) and what in ("labels", "msr") else [])
    for k in kinds:
        for rel, key, cur in checks(k):
            require_value(rel, key, cur, root)


def analysis_code_hashes() -> dict[str, str]:
    return {rel: _sha(rel) for rel in ANALYSIS_CODE}


def analysis_code_check(freeze: Path | None = None) -> dict:
    """M5: compare the analysis modules with the hashes frozen at Freeze-1. A mismatch is
    recorded (and printed) as an amendment, not refused."""
    p = Path(freeze or paths.ROOT / ANALYSIS)
    frozen = (json.loads(p.read_text()).get("analysis_code") or {}) if p.exists() else {}
    now = analysis_code_hashes()
    bad = sorted(k for k in now if frozen.get(k) != now[k])
    if bad:
        print(f"WARNING: analysis code differs from Freeze-1 in {bad}; record an amendment")
    return {"match": not bad, "mismatched": bad}
