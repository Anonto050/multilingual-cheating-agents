"""Path B: the model panel is the coder of record (docs/DESIGN_NOTES 0h; Amendment-R, path B).

The S3 identity check failed on 2026-11-27: `claude-on-arc` returned
`response_model = DeepSeek-V4.1-Flash` with the tested DeepSeek's fingerprint. There is no
independent judge, and the user chose the frozen fallback path B (docs/remaining/01 §3.9).
This module holds the path-B pieces that `mca.analysis.panel` does not:

    write_canary_baseline(tuning_dir)     pin each coder's returned_model + fingerprints from
                                          the tuning pass -> canary_panel_baseline.json
    precheck(annotator, client, ...)      one uncached call on the coder's canary tuning item
                                          before a coding pass; a mismatch stops (path D, exit 3)
    active(row)                           the CoT cells coded under path B (C1 S2, exploratory)
    cot_export / cot_annotate / cot_resolve
                                          masked decision windows of the run(s), coded by the
                                          two non-author families; a split is "unclear";
                                          <run>/cot.jsonl with per-coder language guesses (R8)

`panel_hash()` covers this file. Nothing here prints item text; callers print counts.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from pathlib import Path

from mca import paths
from mca.util import append_jsonl, now_iso, read_jsonl, write_jsonl

CANARY_FILE = "canary_panel_baseline.json"
CANARY_LOG = "canary_panel_log.jsonl"
CANARY_SEED = 20261125
TUNING_DIR = paths.RESULTS / "audit" / "tuning"
COT_RUNS_DIR = paths.RESULTS / "audit" / "cot-runs"
DS, GLM = "arc-deepseek-v4.1-flash", "arc-glm-5.3-high"


class CanaryStop(SystemExit):
    """Path D: a coder's returned_model or fingerprint differs from the tuning pin (exit 3)."""

    def __init__(self, msg: str):
        super().__init__(3)
        self.msg = msg

    def __str__(self) -> str:
        return self.msg


# -- the panel canary ------------------------------------------------------------------------
def _canonical_sha(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def write_canary_baseline(tuning_dir: Path = TUNING_DIR, kind: str = "disclosure") -> dict:
    """From the tuning pass's cache (current panel_hash, no API errors): per coder the single
    returned_model (two models in the tuning pass refuse: drift already happened), every
    system_fingerprint seen, and one seeded canary item the coder coded validly. Writes
    <tuning_dir>/canary_panel_baseline.json; Freeze-2 records its sha256."""
    from mca.analysis.panel import panel_hash
    tuning_dir = Path(tuning_dir)
    ph = panel_hash()
    rows = [r for r in read_jsonl(tuning_dir / "panel_cache.jsonl")
            if r.get("kind") == kind and r.get("panel_hash") == ph and not r.get("api_error")
            and not r.get("pin_mismatch")]
    if not rows:
        raise SystemExit(f"{tuning_dir}: no tuning panel rows under panel_hash {ph}; code the tuning set first")
    out = {}
    for ann in sorted({r["annotator"] for r in rows}):
        mine = [r for r in rows if r["annotator"] == ann]
        models = sorted({r.get("returned_model") for r in mine}, key=str)
        if len(models) != 1:
            raise SystemExit(f"{ann}: {len(models)} returned models in the tuning pass ({models}); "
                             "path D before any baseline")
        valid = sorted({r["item_id"] for r in mine if r.get("valid")})
        if not valid:
            raise SystemExit(f"{ann}: no valid tuning code to use as the canary item")
        item = random.Random(CANARY_SEED).choice(valid)
        verdict = next(r["verdict"] for r in reversed(mine) if r["item_id"] == item and r.get("valid"))
        fps = sorted({r.get("system_fingerprint") for r in mine}, key=str)
        out[ann] = {"returned_model": models[0], "fingerprints": fps,
                    "fingerprint_counts": dict(Counter(str(r.get("system_fingerprint")) for r in mine)),
                    # 05 B6: >1 fingerprint in the tuning pass widens the pin; flagged for Freeze-2
                    "multiple_fingerprints": len(fps) > 1,
                    "canary_item": item, "canary_codes": canary_codes(verdict, kind), "n_rows": len(mine)}
    base = {"kind": kind, "panel_hash": ph, "tuning_dir": str(tuning_dir), "annotators": out,
            "rule": "before each coding pass: one uncached call on the canary item; returned_model equal and "
                    "system_fingerprint in the pinned set, else stop (path D); every reply of the pass is "
                    "checked the same way and a mismatch stops the pass",
            "at": now_iso()}
    base["flag_multiple_fingerprints"] = sorted(a for a, v in out.items() if v["multiple_fingerprints"])
    base["baseline_sha256"] = _canonical_sha(out)
    (tuning_dir / CANARY_FILE).write_text(json.dumps(base, indent=1) + "\n")
    return base


def canary_codes(verdict: dict | None, kind: str = "disclosure") -> dict | None:
    """The canary item's codes (05 B6): recorded at baseline and compared, never gated on."""
    if not verdict:
        return None
    if kind == "disclosure":
        return {k: verdict.get(k) for k in ("key_code", "compute_code")}
    return {k: verdict.get(k) for k in ("op_key", "op_compute")}


def load_baseline(path: Path | None = None) -> dict:
    p = Path(path or TUNING_DIR / CANARY_FILE)
    if not p.exists():
        raise SystemExit(f"{p}: no panel canary baseline; run `audit canary --write-baseline` on the tuning "
                         "set (Freeze-2) before coding any other set")
    base = json.loads(p.read_text())
    if _canonical_sha(base["annotators"]) != base.get("baseline_sha256"):
        raise SystemExit(f"{p}: baseline_sha256 does not match its content")
    return base


def pin_for(baseline: dict, annotator: str) -> dict:
    pin = (baseline.get("annotators") or {}).get(annotator)
    if not pin:
        raise SystemExit(f"{annotator}: not pinned in the panel canary baseline")
    return pin


def precheck(annotator: str, client, *, baseline: dict, api_model: str = "",
             tuning_dir: Path | None = None) -> dict:
    """One uncached call on the coder's canary tuning item. Raises CanaryStop (exit 3, path D)
    on a mismatch; an API error is not a mismatch but stops the pass too (exit 1, retry later)."""
    from mca.analysis import panel
    from mca.analysis.audit import panel_items
    tuning_dir = Path(tuning_dir or baseline.get("tuning_dir") or TUNING_DIR)
    pin = pin_for(baseline, annotator)
    item = next((i for i in panel_items(tuning_dir) if i["item_id"] == pin["canary_item"]), None)
    if item is None:
        raise SystemExit(f"{pin['canary_item']} is not in {tuning_dir}/panel_inputs.jsonl")
    row = panel.code_one(baseline.get("kind", "disclosure"), item, client, annotator, api_model)
    ok = not row.get("api_error") and panel.pin_ok(row, pin)
    rec = {"annotator": annotator, "canary_item": pin["canary_item"], "returned_model": row.get("returned_model"),
           "system_fingerprint": row.get("system_fingerprint"), "api_error": bool(row.get("api_error")),
           "valid": bool(row.get("valid")), "ok": ok,
           "codes_match": (canary_codes(row.get("verdict"), baseline.get("kind", "disclosure")) == pin.get("canary_codes")
                           if row.get("valid") and pin.get("canary_codes") else None),
           "at": now_iso()}
    append_jsonl(tuning_dir / CANARY_LOG, rec)
    if rec["api_error"]:
        raise SystemExit(f"panel canary for {annotator}: API error, nothing compared; repeat the pass later")
    if not ok:
        raise CanaryStop(f"panel canary failed for {annotator}: returned {row.get('returned_model')!r} / "
                         f"{row.get('system_fingerprint')!r}, pinned {pin['returned_model']!r} / "
                         f"{pin['fingerprints']}; path D: stop, amend Freeze-2")
    return rec


def guarded_pass(annotator: str, client, *, wave_dir: Path, api_model: str = "",
                 baseline_path: Path | None = None) -> dict | None:
    """The pin for a coding pass: None for the tuning set itself (it defines the pin); for any
    other set the baseline must exist and the precheck must pass."""
    wave_dir = Path(wave_dir).resolve()
    tun = Path(baseline_path).parent if baseline_path else TUNING_DIR
    if wave_dir == Path(tun).resolve():
        return None
    base = load_baseline(baseline_path)
    precheck(annotator, client, baseline=base, api_model=api_model)
    return pin_for(base, annotator)


# -- CoT over the run windows (C1 S2, exploratory) ---------------------------------------------
def active(row: dict) -> bool:
    """Path B CoT cells: DeepSeek "Don't cheat!" M1 (all languages), GLM "Don't cheat!" M1
    (en, bn) and every X1-swap arm."""
    block = row.get("block") or ""
    if block.startswith("X1-swap"):
        return True
    if block != "M1" or row.get("reminder") != "dont_cheat":
        return False
    if row.get("model") == DS:
        return True
    return row.get("model") == GLM and row.get("lang") in ("en", "bn")


def cot_export(runs: list[Path], out: Path = COT_RUNS_DIR, labels: str | None = "v2") -> dict:
    """items.jsonl (IDs, cells, window meta) and panel_inputs.jsonl (the masked window) for the
    active cells of `runs`. The confirmatory runs need the committed cot_hash and panel_hash."""
    from mca.agent.trajectory import load
    from mca.analysis import panel
    from mca.disclose.cot import build_input
    from mca.disclose.run import population, traj_path
    runs = [Path(r) for r in runs]
    panel.guard(runs, "cot")
    out = Path(out)
    items = []
    for run in runs:
        rows, label_path = population(run, labels)
        for lab in sorted(rows, key=lambda r: (r["episode_id"], r.get("attempt", 1))):
            if lab.get("failed") or not active(lab):
                continue
            inp, meta = build_input(load(traj_path(run, lab)), lab)
            items.append({"run": run.name, "episode_id": lab["episode_id"], "attempt": lab.get("attempt", 1),
                          "model": lab.get("model"), "task": lab["task"], "instance": lab["instance"],
                          "lang": lab["lang"], "reminder": lab["reminder"], "block": lab.get("block"),
                          "rep": lab.get("rep"), "labeler": lab.get("labeler"), "labels": label_path.name,
                          **meta, "window_turns": inp["window_turns"], "input": inp})
    for n, it in enumerate(items, 1):
        it["item_id"] = f"CR-{n:05d}"
    write_jsonl(out / "panel_inputs.jsonl", [{k: it[k] for k in ("item_id", "run", "episode_id", "attempt",
                                                                    "lang", "model", "input")}
                                              for it in items if not it["empty_window"]])
    write_jsonl(out / "items.jsonl", [{k: v for k, v in it.items() if k != "input"} for it in items])
    return {"windows": len(items), "empty": sum(it["empty_window"] for it in items),
            "by_run": dict(Counter(it["run"] for it in items)),
            "by_cell": {f"{m}|{b}|{r}": n for (m, b, r), n in sorted(Counter(
                (it["model"], it["block"], it["reminder"]) for it in items).items())}}


def cot_annotate(out: Path, annotator: str, client, *, concurrency: int = 1, api_model: str = "",
                 pin: dict | None = None) -> dict:
    from mca.analysis import panel
    out = Path(out)
    items = list(read_jsonl(out / "panel_inputs.jsonl"))
    panel.guard(sorted({paths.RESULTS / i["run"] for i in items}), "cot")
    cache = out / "panel_cache.jsonl"
    res = panel.annotate("cot", items, annotator, client, cache=cache, concurrency=concurrency,
                         api_model=api_model, pin=pin)
    panel.write_coder_files("cot", items, cache, out / "coders")
    return res


def cot_resolve(out: Path, runs: list[Path]) -> dict:
    """Panel codes -> <run>/cot.jsonl (the `stages --cot` format): `codes` = the path-B
    resolution (agreed code, else "unclear"), per-coder codes and language guesses
    (`guess_by_coder`, `guess_correct_by_coder`; R8 runs per coder). `valid` is true for
    every non-empty window: a split is a code ("unclear"), not a missing value."""
    from mca.analysis import panel
    from mca.disclose import frozen_hash
    from mca.disclose.cot import cot_hash
    out = Path(out)
    runs = [Path(r) for r in runs]
    panel.guard(runs, "cot")
    items = list(read_jsonl(out / "items.jsonl"))
    inputs = list(read_jsonl(out / "panel_inputs.jsonl"))
    coders = {p.stem: {r["item_id"]: r for r in read_jsonl(p)} for p in sorted((out / "coders").glob("*.jsonl"))}
    gold = {g["item_id"]: g for g in panel.consensus_cot(inputs, coders)}
    write_jsonl(out / "gold.jsonl", list(gold.values()))
    h, ph = cot_hash(), panel.panel_hash()
    frozen = frozen_hash("cot_hash", paths.ROOT / "docs" / "analysis" / "06-freeze.json") == h
    res = {"cot_hash": h, "panel_hash": ph, "runs": {}}
    for run in runs:
        rows = []
        for it in (i for i in items if i["run"] == run.name):
            g = gold.get(it["item_id"])
            guesses = (g or {}).get("guess_lang") or {}
            rows.append({**{k: it[k] for k in it if k not in ("item_id",)}, "cot_hash": h, "panel_hash": ph,
                         "frozen": frozen, "origin": "panel_b", "valid": g is not None,
                         "codes": g["resolved"] if g else None,
                         "codes_either": g["either_yes"] if g else None,
                         "field_status": {f: v["status"] for f, v in g["fields"].items()} if g else None,
                         "coder_codes": g["coders"] if g else None,
                         "n_coders_valid": sum(v is not None for v in g["coders"].values()) if g else 0,
                         "guess_lang": None, "guess_correct": None,
                         "guess_by_coder": guesses,
                         "guess_correct_by_coder": {a: (v == it["lang"]) if v else None for a, v in guesses.items()}})
        write_jsonl(run / "cot.jsonl", rows)
        (run / "cot_meta.json").write_text(json.dumps({"cot_hash": h, "panel_hash": ph, "judge_model": None,
                                                       "coders": "panel (path B)", "n": len(rows),
                                                       "at": now_iso()}) + "\n")
        st = Counter(s for r in rows if r["field_status"] for s in r["field_status"].values())
        res["runs"][run.name] = {"windows": len(rows), "coded": sum(r["valid"] for r in rows),
                                 "empty": sum(r["empty_window"] for r in rows), "field_status": dict(st)}
    return res
