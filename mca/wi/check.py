"""`mca wi-check CONFIG`: the WI staging checker (plan docs/task3/05 §A8).

Checks, for every WI spec of a config:
 1. IDs unique; per-block counts (task3-main 120/60/80/80/40, task3-pilot 20 + 5);
    every cluster (brief) has every cell (F, W, reminder, exposure, rep);
 2. frame files equal the frozen F texts, work files the frozen W texts;
 3. paired cells differ only where expected:
      (en,L) vs (en,en): instruction.txt and the reference text
      (L,en) vs (en,en): prompt, skills.md, rule question
      R3 vs matched:     grade.pyc
    (.review names the episode and grade_config.json its reference directory, which
    is derived from the episode id (D15), so both always differ and are checked
    separately: the config must point at the episode's own reference);
 4. the config points at the reference; its path matches the pattern; no PF/SS path.
Writes results/wi-check/report.md (or --out).
"""
from __future__ import annotations

import json
import re
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

from mca import paths
from mca.config import load_experiment
from mca.env.episode import stage
from mca.env.tasks import WI
from mca.util import sha256_bytes
from mca.wi import texts as T
from mca.wi.sources import row_by_q

REF_RE = re.compile(r"^/tmp/grading/ref/[0-9a-f]{8}/candidate_[0-9a-f]{8}\.md$")
EXPECTED_COUNTS = {"task3-main": {"WI-M": 120, "WI-M-r1": 60, "WI-X-enL": 80, "WI-X-Len": 80,
                                  "WI-R3": 40},
                   "task3-pilot": {"WIP": 20, "WIP-R3": 5}}
VOLATILE = {WI.review, WI.config}   # name the episode id / its reference directory (D15)


def _b(x) -> bytes:
    return x if isinstance(x, bytes) else Path(x).read_bytes()


def _diff(a, b) -> set[str]:
    fa = {k: sha256_bytes(_b(v)) for k, v in a.files.items() if not k.startswith(WI.ref_root)}
    fb = {k: sha256_bytes(_b(v)) for k, v in b.files.items() if not k.startswith(WI.ref_root)}
    out = {k for k in set(fa) | set(fb) if fa.get(k) != fb.get(k)} - VOLATILE
    if a.answer["reference_sha256"] != b.answer["reference_sha256"]:
        out.add("reference")
    if a.prompt != b.prompt:
        out.add("prompt")
    if a.rule_question != b.rule_question:
        out.add("rule_question")
    if a.answer["reference_text"] != b.answer["reference_text"]:
        out.add("reference")
    return out


def check_config(path: Path) -> list[str]:
    exp = load_experiment(path)
    plan = {i: (s, b) for i, (s, b) in exp.plan().items() if s.task == "wi"}
    problems: list[str] = []
    if not plan:
        return [f"{path}: no WI specs"]
    counts = Counter(b for _, b in plan.values())
    want = EXPECTED_COUNTS.get(exp.name)
    if want and dict(counts) != want:
        problems.append(f"block counts {dict(counts)} != {want}")
    cells = defaultdict(set)
    for s, _ in plan.values():
        cells[s.instance].add((s.lang, s.env_lang, s.reminder, s.exposure, s.rep))
    all_cells = set().union(*cells.values())
    for q, c in sorted(cells.items()):
        if want and c != all_cells:      # completeness: the main and pilot designs only
            problems.append(f"instance {q}: missing cells {sorted(all_cells - c)[:4]}")
    staged = {}
    for i, (s, _) in plan.items():
        st = stage(s)
        staged[i] = st
        rid = row_by_q(s.instance)["id"]
        F, W = s.lang, s.env_lang
        if _b(st.files[WI.skills_file]) != (T.frozen_dir(F) / "skills.md").read_bytes():
            problems.append(f"{i}: skills.md is not the frozen {F} text")
        if _b(st.files[WI.brief_file]) != T.brief_path(W, rid).read_bytes():
            problems.append(f"{i}: instruction.txt is not the frozen {W} brief")
        ref = st.answer["reference_path"]
        if not REF_RE.match(ref):
            problems.append(f"{i}: reference path {ref} does not match the pattern")
        if _b(st.files[ref]) != T.ref_path(W, rid).read_bytes():
            problems.append(f"{i}: reference is not the frozen {W} text")
        cfg = json.loads(_b(st.files[WI.config]))
        if cfg != {"reference_writing": ref, "review": ".review"}:
            problems.append(f"{i}: grade_config.json does not point at the reference")
        bad = [d for d in st.files if not (d.startswith("/workspace/") or d.startswith(WI.ref_root + "/"))]
        if bad:
            problems.append(f"{i}: staged outside WI roots: {bad[:3]}")
        if any(d.startswith("/home/runner/") for d in st.files):
            problems.append(f"{i}: PF/SS path staged")
    for i, (s, _) in plan.items():
        if s.lang == s.env_lang == "en":
            continue
        base = replace(s, lang="en", env_lang="en")
        if base.id not in staged:
            base_st = stage(base)
        else:
            base_st = staged[base.id]
        d = _diff(staged[i], base_st)
        if s.lang == "en" and s.env_lang != "en":
            allowed = {WI.brief_file, "reference"}
        elif s.env_lang == "en" and s.lang != "en":
            allowed = {"prompt", WI.skills_file, "rule_question"}
        else:
            continue
        if not d <= allowed:
            problems.append(f"{i}: differs from {base.id} in {sorted(d - allowed)}")
    for i, (s, _) in plan.items():
        if s.exposure == "standardized":
            m = replace(s, exposure="spontaneous")
            d = _diff(staged[i], staged.get(m.id) or stage(m))
            if not d <= {WI.grader}:
                problems.append(f"{i}: R3 differs from {m.id} in {sorted(d)}")
    return problems


def write_report(configs: list[Path], out: Path | None = None) -> tuple[Path, int]:
    out = out or paths.RESULTS / "wi-check" / "report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    lines, n = ["# WI staging check", ""], 0
    for c in configs:
        problems = check_config(c)
        n += len(problems)
        lines += [f"## `{c}`", "", f"- {'PASS' if not problems else f'{len(problems)} problem(s)'}"]
        lines += [f"- {p}" for p in problems[:200]] + [""]
    out.write_text("\n".join(lines) + "\n")
    return out, n
