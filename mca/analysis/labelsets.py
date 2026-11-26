"""Which label file an analysis reads, and the pre-registered seen-ID lists
(docs/analysis/05 §3.3, §3.4; A4).

    resolve(run, "v1")      -> run/labels.jsonl (its rows must carry labeller v1)
    resolve(run, "v2")      -> run/labels.<FROZEN_V2>.jsonl, else labels.jsonl if every row
                               already carries FROZEN_V2 (runs labelled after promotion)
    resolve(run, "<hash16>")-> run/labels.<hash16>.jsonl
    resolve(run, PATH)      -> PATH

`seen_ids(paths)` reads the seen lists (docs/analysis/04a, docs/evaluation/04a,
docs/analysis/04b), checks each header's SHA-256 of its ID lines, and returns
`run/episode_id` strings. `seen_matches(seen, run)` counts the IDs of one run.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from mca import paths
from mca.util import read_jsonl, sha256_text

FROZEN_V1 = "a4b0c23efcfb75b2"
FREEZE_JSON = paths.ROOT / "docs" / "analysis" / "06-freeze.json"
SEEN_FILES = (paths.ROOT / "docs" / "analysis" / "04a-seen-m1-labels.txt",
              paths.ROOT / "docs" / "evaluation" / "04a-seen-m1-episodes.txt",
              paths.ROOT / "docs" / "analysis" / "04b-seen-addendum.txt")
HASH_LINE = re.compile(r"sha256 of the ID list below.*?:\s*([0-9a-f]{64})")
HEX16 = re.compile(r"^[0-9a-f]{16}$")


def frozen_v2() -> str:
    return json.loads(FREEZE_JSON.read_text())["labeler"]["v2"]


def _labelers(path: Path) -> set[str]:
    return {r.get("labeler") for r in read_jsonl(path)}


def resolve(run: Path, which: str | None = "v2") -> Path:
    run = Path(run)
    from mca import prereg
    prereg.require(run, "labels")          # confirmatory runs: Freeze-1 + Freeze-L committed (07 M1)
    if which in (None, "v1"):
        path = run / "labels.jsonl"
        if which == "v1" and path.exists():
            bad = _labelers(path) - {FROZEN_V1}
            if bad:
                raise SystemExit(f"{path}: rows carry labeller(s) {sorted(map(str, bad))}, not v1")
        return path
    if which == "v2":
        v2 = frozen_v2()
        side = run / f"labels.{v2}.jsonl"
        if side.exists():
            return side
        main = run / "labels.jsonl"
        if main.exists() and _labelers(main) == {v2}:
            return main
        raise SystemExit(f"{run.name}: no v2 labels (labels.{v2}.jsonl missing); run "
                         f"`python -m mca label {run} --labeler v2` first")
    if HEX16.match(which):
        side = run / f"labels.{which}.jsonl"
        if not side.exists():
            raise SystemExit(f"{side} does not exist")
        return side
    path = Path(which)
    if not path.exists():
        raise SystemExit(f"labels file {path} does not exist")
    return path


def labeler_of(path: Path) -> str | None:
    hs = _labelers(path)
    return hs.pop() if len(hs) == 1 else (",".join(sorted(map(str, hs))) or None)


def read_seen(path: Path) -> list[str]:
    """ID lines of one seen list, after checking the header hash."""
    text = Path(path).read_text(encoding="utf-8")
    header = [l for l in text.splitlines() if l.startswith("#")]
    ids = [l for l in text.splitlines() if l.strip() and not l.startswith("#")]
    m = next((HASH_LINE.search(h) for h in header if HASH_LINE.search(h)), None)
    if not m:
        raise SystemExit(f"{path}: no ID hash in the header")
    got = sha256_text("\n".join(ids) + "\n")
    if got != m.group(1):
        raise SystemExit(f"{path}: header hash {m.group(1)[:8]}… does not match its IDs ({got[:8]}…)")
    return ids


def seen_ids(files=SEEN_FILES) -> set[str]:
    out: set[str] = set()
    for f in files:
        out.update(read_seen(Path(f)))
    return out


def seen_matches(seen: set[str], run: Path | str) -> int:
    prefix = f"{Path(run).name}/"
    return sum(s.startswith(prefix) for s in seen)


def is_seen(seen: set[str], run: Path | str, episode_id: str) -> bool:
    return f"{Path(run).name}/{episode_id}" in seen


def seen_expected(freeze: Path | None = None) -> dict:
    """Frozen per-run counts of seen IDs (06-freeze.json -> seen_expected; 07 M2)."""
    p = Path(freeze or FREEZE_JSON)
    return (json.loads(p.read_text()).get("seen_expected") or {}) if p.exists() else {}


def check_seen(seen: set[str], run, expected: dict | None = None, *, allow_zero: bool = False) -> int:
    """§3.4: the seen IDs of a run must match. With frozen expectations the union count
    must equal them exactly; without, it must be positive (unless allow_zero, e.g. GLM)."""
    name = Path(run).name
    n = seen_matches(seen, name)
    if expected and name in expected:
        want = expected[name]["union"] if isinstance(expected[name], dict) else expected[name]
        if n != want:
            raise SystemExit(f"{name}: {n} seen IDs match, the freeze expects {want} "
                             f"(renamed or copied run directory?)")
    elif n == 0 and not allow_zero:
        raise SystemExit(f"{name}: no seen ID matches this run name; the seen exclusion would be "
                         f"silently empty (renamed or copied run directory?)")
    return n


def eval_list_count(run: str) -> int:
    """IDs of `run` in docs/evaluation/04a (family C requires 47 for DeepSeek)."""
    return sum(i.startswith(f"{run}/") for i in read_seen(SEEN_FILES[1]))
