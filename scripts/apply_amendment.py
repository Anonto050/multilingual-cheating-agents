#!/usr/bin/env python3
"""Apply a prepared freeze amendment (docs/remaining/amendments/*.patch.json) in place,
for a one-line `apply && git commit` (docs/remaining/01 §6 rule).

    python scripts/apply_amendment.py docs/remaining/amendments/A-R.patch.json [--arg k=v ...] [--check]

Patch format: {"targets": [{"path": <freeze JSON>, "from": <optional source JSON>,
  "set": {<dotted key>: <value>}, "status": <new status>, "md": <markdown file>,
  "md_target": <markdown file the md text is appended to>}],
  "protect": [<dotted keys that must not change>]}
Placeholders in values: "@panel_hash", "@analysis_code", "@disclosure_hash", "@cot_hash",
"@replay_hash", "@labeler_wi", "@sha256:<path>", "@json:<path>[#dotted.key]", "@arg:<name>".
Every target must be unmodified against HEAD before it is written (the committed state is
the base), the result must be valid JSON whose status starts with FROZEN (or DRAFT for a
*-draft.json), and protected keys (x1_swap.config_sha256, x1_swap.fingerprint_at_start,
labeler.*) must be unchanged. Each file is written to a temp file and renamed.
--check validates and prints the diff of keys without writing.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
CODE_ROOT = ROOT                 # computed hashes always come from this checkout's code
DEFAULT_PROTECT = ("x1_swap.config_sha256", "x1_swap.fingerprint_at_start", "labeler", "labeler_hash",
                   "labeler_primary")


def _parts(key):
    """'a.b.c', or a JSON list for keys that contain dots: '["hashes", "calibration.json"]'."""
    return json.loads(key) if key.startswith("[") else key.split(".")


def dotted_get(d, key):
    for part in _parts(key):
        d = d.get(part) if isinstance(d, dict) else None
    return d


def dotted_set(d, key, value):
    parts = _parts(key)
    for p in parts[:-1]:
        if not isinstance(d.get(p), dict):
            d[p] = {}
        d = d[p]
    d[parts[-1]] = value


def resolve(v, args):
    if isinstance(v, dict):
        return {k: resolve(x, args) for k, x in v.items()}
    if isinstance(v, list):
        return [resolve(x, args) for x in v]
    if isinstance(v, str) and not v.startswith("@") and "@arg:" in v:
        import re

        def sub(m):
            if m.group(1) not in args:
                raise SystemExit(f"{m.group(0)}: pass --arg {m.group(1)}=...")
            return args[m.group(1)]
        return re.sub(r"@arg:(\w+)", sub, v)
    if not isinstance(v, str) or not v.startswith("@"):
        return v
    if v == "@panel_hash":
        from mca.analysis.panel import panel_hash
        return panel_hash()
    if v == "@analysis_code":
        from mca.prereg import analysis_code_hashes
        return analysis_code_hashes()
    if v == "@disclosure_hash":
        from mca.disclose import disclosure_hash
        return disclosure_hash()
    if v == "@cot_hash":
        from mca.disclose.cot import cot_hash
        return cot_hash()
    if v == "@replay_hash":
        from mca.replay import replay_hash
        return replay_hash()
    if v == "@labeler_wi":
        from mca.detect_wi.rules import labeler_hash_wi
        return labeler_hash_wi()
    if v.startswith("@sha256:"):
        p = ROOT / v.split(":", 1)[1]
        if not p.exists():
            raise SystemExit(f"{v}: {p} missing")
        return hashlib.sha256(p.read_bytes()).hexdigest()
    if v.startswith("@json:"):
        rel, _, key = v.split(":", 1)[1].partition("#")
        p = ROOT / rel
        if not p.exists():
            raise SystemExit(f"{v}: {p} missing")
        data = json.loads(p.read_text())
        return dotted_get(data, key) if key else data
    if v.startswith("@arg:"):
        name = v.split(":", 1)[1]
        if name not in args:
            raise SystemExit(f"{v}: pass --arg {name}=...")
        return args[name]
    return v


def clean(rel: str) -> None:
    if subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", rel],
                      capture_output=True).returncode != 0:
        return                       # a new file (e.g. the WI freeze): nothing to compare
    r = subprocess.run(["git", "-C", str(ROOT), "diff", "--quiet", "HEAD", "--", rel])
    if r.returncode != 0:
        raise SystemExit(f"{rel} differs from HEAD: amendments start from the committed freeze")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("patch")
    ap.add_argument("--arg", nargs="*", default=[])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--root", help="repository holding the freezes and inputs (tests: a temp git repo)")
    a = ap.parse_args(argv)
    global ROOT
    if a.root:
        ROOT = Path(a.root).resolve()
    args = dict(x.split("=", 1) for x in a.arg)
    patch = json.loads(Path(a.patch).read_text())
    protect = list(DEFAULT_PROTECT) + list(patch.get("protect", []))
    writes = []
    for t in patch["targets"]:
        target = ROOT / t["path"]
        src = ROOT / t.get("from", t["path"])
        if target.exists():
            clean(t["path"])
        data = json.loads(src.read_text())
        before = json.loads(json.dumps(data))
        for k, v in t.get("set", {}).items():
            dotted_set(data, k, resolve(v, args))
        if t.get("status"):
            data["status"] = resolve(t["status"], args)
        status = str(data.get("status", "")).split()
        word = status[0].upper() if status else ""
        if word != "FROZEN" and not (word == "DRAFT" and t["path"].endswith("-draft.json")):
            raise SystemExit(f"{t['path']}: status must start with FROZEN, got {data.get('status')!r}")
        ref = before if src == target else (json.loads(target.read_text()) if target.exists() else None)
        if ref is not None:          # 03 P1(a): also against an existing target built `from` a draft
            for k in protect:
                if dotted_get(ref, k) is not None and dotted_get(ref, k) != dotted_get(data, k):
                    raise SystemExit(f"{t['path']}: protected key {k} would change")
        text = json.dumps(data, indent=1, ensure_ascii=False) + "\n"
        json.loads(text)
        writes.append((target, text))
        if t.get("md") and t.get("md_target"):
            md = (ROOT / t["md"]).read_text(encoding="utf-8")
            mt = ROOT / t["md_target"]
            if mt.exists():
                clean(t["md_target"])
            old = mt.read_text(encoding="utf-8") if mt.exists() else ""
            writes.append((mt, old.rstrip("\n") + "\n\n" + md.strip("\n") + "\n"))
        print(f"{t['path']}: {len(t.get('set', {}))} keys set; status {data.get('status')!r}")
    if a.check:
        print("check only: nothing written")
        return 0
    for path, text in writes:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".amend-")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        print("wrote", path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
