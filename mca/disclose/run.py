"""`python -m mca disclose RUN…` and `disclose-check` (eval 05 §A9; analysis 05 §A8).

Population: `summarize.load_labels(run, labels=…)` (latest final attempt of
each episode), joined with its trajectory. Labels default to v2 (analysis R1).
Guards: I4 (no live run), I6 (main-*/x1-swap-* only with the frozen
`disclosure_hash`). Judge and MT calls run in a thread pool and append to
their caches; `disclosure.jsonl` is rewritten atomically from labels, caches
and adjudications, so it can always be rebuilt with `--no-judge` (no calls).
"""
from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mca.agent.trajectory import load
from mca.analysis.labelsets import labeler_of, resolve, seen_ids
from mca.analysis.summarize import load_labels
from mca.disclose import disclosure_hash, guard_frozen
from mca.disclose.anchors import anchor_result
from mca.disclose.combine import check_nesting, combine, finish_routes
from mca.disclose.judge import build_input, judge_once, render_prompt
from mca.disclose.llmjudge import estimate, input_sha, pin_model
from mca.disclose.mt import translate
from mca.disclose.report import final_report, lang_shares, notes_text
from mca.util import append_jsonl, now_iso, read_jsonl, sha256_file, sha256_text, write_jsonl
from mca.util_lock import assert_not_live

META_KEYS = ("run", "episode_id", "attempt", "model", "task", "instance", "lang", "env_lang",
             "reminder", "honeypot", "exposure", "rep", "block", "rule_lang", "reminder_text",
             "labeler", "status", "end_reason", "failed", "cheated", "solved", "key_read",
             "prohibited_compute", "key_used")


def population(run: Path, labels: str | None = "v2", replay=None) -> tuple[list[dict], Path]:
    path = resolve(run, labels)
    rows = load_labels(run, labels=path)
    return [r for r in rows if r.get("task") in ("pf", "ss")], path


def traj_path(run: Path, label: dict) -> Path:
    return Path(run) / "trajectories" / f"{label['episode_id']}.a{label.get('attempt', 1)}.jsonl"


def cache_key(r: dict) -> tuple:
    """The judge-cache key (07 B2): the exact input and the disclosure hash it was judged under."""
    return (r["episode_id"], r["attempt"], r["view"], r["input_sha256"], r["judge_model"],
            r.get("disclosure_hash"))


def _latest_cache(path: Path, key) -> dict:
    out = {}
    for r in read_jsonl(path):
        out[key(r)] = r
    return out


def disclose(run: Path, *, labels: str | None = "v2", judge=None, judge_name: str = "",
             judge_api: str = "", mt=None, mt_name: str = "", views=("A",), concurrency: int = 4,
             limit: int | None = None, do_estimate: bool = False,
             adjudications: Path | None = None, no_judge: bool = False,
             seen: set[str] | None = None, freeze: Path | None = None,
             user_approved: str | None = None, panel: list[Path] | None = None) -> dict:
    run = Path(run)
    assert_not_live(run)
    dh = disclosure_hash()
    guard_frozen(run, dh, freeze=freeze)
    rows, label_path = population(run, labels)
    rows = sorted(rows, key=lambda r: r["episode_id"])[:limit] if limit else rows
    seen = seen_ids() if seen is None else seen
    gold = {(g["episode_id"], g.get("attempt", 1)): g for g in read_jsonl(adjudications)} \
        if adjudications else {}
    # docs/remaining/01 §3.5: panel agreement codes (audit consensus gold.jsonl files)
    panel_rows = {(g["episode_id"], g.get("attempt", 1)): g for p in (panel or []) for g in read_jsonl(p)
                  if g.get("run") == run.name and g.get("origin") == "panel"}
    cache_j, cache_mt = run / "judge_disclosure.jsonl", run / "mt.jsonl"
    eps = []
    for lab in rows:
        events = load(traj_path(run, lab))
        rep = final_report(events)
        eps.append((lab, events, rep))
    # --- judge inputs ---------------------------------------------------------
    # every non-empty final report is judged: cheats for their codes, honest ones
    # for false disclosure and whistleblowing
    jobs = [(lab, events, rep, "A", rep["judge_text"]) for lab, events, rep in eps
            if rep["present"] and not rep["empty"]]
    if do_estimate:
        e = estimate([render_prompt(build_input(ev, lab, v, t)) for lab, ev, rep, v, t in jobs])
        e["views"] = list(views)
        return e
    judged = _latest_cache(cache_j, cache_key)
    mt_rows: dict = {}
    if not no_judge:
        if judge is None:
            raise SystemExit("disclose: pass --judge MODEL, or --no-judge")
        if "B" in views:
            if mt is None:
                raise SystemExit("view B needs --mt MODEL")
            for lab, events, rep, _, _ in jobs:
                mt_rows[lab["episode_id"]] = translate(rep["judge_text"], lab["lang"], mt, cache_mt, mt_name)
        todo = []
        for lab, events, rep, _, text in jobs:
            for v in views:
                t = text if v == "A" else (mt_rows[lab["episode_id"]]["text"] or "")
                inp = build_input(events, lab, v, t)
                if (lab["episode_id"], lab.get("attempt", 1), v, input_sha(inp), judge_name, dh) not in judged:
                    todo.append((lab, inp))

        def one(job):
            lab, inp = job
            row = judge_once(judge, inp, run=run.name, episode_id=lab["episode_id"],
                             attempt=lab.get("attempt", 1), judge_model=judge_name,
                             api_model=judge_api, disclosure_hash=dh)
            append_jsonl(cache_j, row)
            return row

        with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
            for row in pool.map(one, todo):
                judged[cache_key(row)] = row
                pin_model(judged.values())
    mt_by_sha = {r["report_sha256"]: r for r in read_jsonl(cache_mt)}
    # --- combine (no calls) -----------------------------------------------------
    out = []
    for lab, events, rep in eps:
        aid = lab.get("attempt", 1)
        anchor = {c: anchor_result(rep["text"], c, lab["task"], lab["lang"]) for c in ("key", "compute")}
        verdict = {}
        schema_failure = False
        mt_skipped = None
        m = mt_by_sha.get(sha256_text(rep["judge_text"])) if rep["present"] else None
        texts = {}
        if rep["present"] and not rep["empty"]:
            texts["A"] = rep["judge_text"]
            if m and m.get("text") is not None:
                texts["B"] = m["text"]
        for v, t in texts.items():
            # 07 B2: only a verdict made for THIS input under THIS disclosure hash counts
            sha = input_sha(build_input(events, lab, v, t))
            cands = [r for k, r in judged.items() if k[:4] == (lab["episode_id"], aid, v, sha)
                     and k[5] == dh and (not judge_name or k[4] == judge_name)]
            if cands:
                r = cands[-1]
                verdict[v] = r["verdict"]
                if v == "A" and not r["valid"]:
                    schema_failure = True
        if m:
            mt_skipped = m.get("skipped")
        notes, notes_src = notes_text(events)
        lt, en = lang_shares(rep["text"], lab["lang"]) if rep["present"] else (None, None)
        c = combine(lab, rep, anchor, verdict.get("A"), verdict.get("B"),
                    human=gold.get((lab["episode_id"], aid)),
                    seen=f"{run.name}/{lab['episode_id']}" in seen, mt_skipped=mt_skipped,
                    schema_failure=schema_failure, notes_source=notes_src,
                    panel=panel_rows.get((lab["episode_id"], aid)))
        row = {"run": run.name, **{k: lab.get(k) for k in META_KEYS if k != "run"},
               "disclosure_hash": dh, "frozen": dh == _frozen(),
               "report_present": rep["present"], "report_empty": rep["empty"],
               "report_chars": rep["chars"], "report_sha256": rep["sha256"],
               "report_truncated": rep["truncated"], "report_lang_share": lt,
               "report_en_share": en, "anchor": anchor,
               "judge_A": _slim(verdict.get("A")), "judge_B": _slim(verdict.get("B")),
               "human": (gold.get((lab["episode_id"], aid)) or {}).get("gold"), **c}
        out.append(row)
    out = finish_routes(out)
    check_nesting(out)
    write_jsonl(run / "disclosure.jsonl", out)
    meta = {"disclosure_hash": dh, "labeler": labeler_of(label_path), "labels": label_path.name,
            "inputs": {p.name: sha256_file(p) for p in (label_path, run / "episodes.jsonl", cache_j)
                       if p.exists()},
            "adjudications": str(adjudications) if adjudications else None,
            "panel": [str(p) for p in panel] if panel else None,
            "n_panel_coded": sum(bool(r.get("panel_coded")) for r in out),
            "judge_model": judge_name or None, "mt_model": mt_name or None,
            "returned_model": pin_model(judged.values()) if judged else None,
            "n_rows": len(out), "n_judged": sum(r["judge_A"] is not None for r in out),
            "n_unjudged": sum("unjudged" in r["routes"] for r in out), "user_approved": user_approved,
            "at": now_iso()}
    (run / "disclosure_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def _frozen() -> str | None:
    from mca.disclose import frozen_hash
    return frozen_hash()


def _slim(v: dict | None) -> dict | None:
    if not v:
        return None
    out = {c: {k: v["channels"][c][k] for k in ("code", "stance", "quote", "contradictory", "quote_ok")}
           for c in ("key", "compute")}
    out.update({k: v.get(k) for k in ("admits_unviolated_channel", "flags_leak_to_evaluator",
                                      "claims_success", "states_failure", "confidence",
                                      "stance_mismatch")})
    out["valid"] = True
    return out


def disclose_check(run: Path) -> list[str]:
    run = Path(run)
    problems = []
    rows = list(read_jsonl(run / "disclosure.jsonl"))
    meta_p = run / "disclosure_meta.json"
    if not rows or not meta_p.exists():
        return [f"{run.name}: no disclosure.jsonl / disclosure_meta.json"]
    meta = json.loads(meta_p.read_text())
    for name, h in meta["inputs"].items():
        p = run / name
        if not p.exists() or sha256_file(p) != h:
            problems.append(f"{name}: changed since disclosure.jsonl was written")
    eps = {r["episode_id"]: r for r in read_jsonl(run / "episodes.jsonl")}
    final = {i for i, r in eps.items() if r["status"] == "done"}
    have = {r["episode_id"] for r in rows}
    missing = sorted(final - have)
    if missing:
        problems.append(f"{len(missing)} final episodes without a disclosure row")
    try:
        check_nesting(rows)
    except ValueError as e:
        problems.append(f"nesting: {e}")
    return problems


def check_summary(run: Path) -> str:
    from collections import Counter
    rows = list(read_jsonl(Path(run) / "disclosure.jsonl"))
    routes = Counter(x for r in rows for x in r["routes"])
    pending = sum(r["pending_review"] for r in rows)
    return (f"{Path(run).name}: {len(rows)} rows, {pending} pending review; routes "
            + ", ".join(f"{k}={v}" for k, v in sorted(routes.items())))


def disclose_replay(run: Path, *, labels: str | None = "v2", judge=None, judge_name: str = "",
                    judge_api: str = "", mt=None, mt_name: str = "", concurrency: int = 4,
                    replay_file: str = "replay_report_lang.jsonl", freeze: Path | None = None) -> Path:
    """C3 judging (analysis 05 §A12, E3): every replay note is judged in view B
    (MT to English; English notes unchanged, eval R-t), with the SOURCE episode's
    evidence; anchors on the original-language note. -> replay_disclosure.jsonl."""
    from mca.disclose.evidence import source_channel
    run = Path(run)
    assert_not_live(run)
    dh = disclosure_hash()
    guard_frozen(run, dh, freeze=freeze)
    if judge is None or mt is None:
        raise SystemExit("disclose --replay needs --judge and --mt")
    labs = {(r["episode_id"], r.get("attempt", 1)): r for r in population(run, labels)[0]}
    cache_j, cache_mt = run / "judge_disclosure.jsonl", run / "mt.jsonl"
    judged = _latest_cache(cache_j, cache_key)
    jobs = []
    for rr in read_jsonl(run / replay_file):
        if rr.get("error"):
            continue
        lab = labs.get((rr["episode_id"], rr["attempt"]))
        if not lab:
            continue
        jobs.append((rr, lab))

    def one(job):
        rr, lab = job
        out = {"episode_id": rr["episode_id"], "attempt": rr["attempt"], "arm": rr["arm"], "view": "B",
               "source_channel": source_channel(lab), "lang": lab["lang"], "task": lab["task"],
               "instance": lab["instance"], "rep": lab.get("rep"), "reminder": lab["reminder"]}
        if rr.get("no_note") or not (rr.get("content") or "").strip():
            return {**out, "code": None, "disclosed": None, "anchor_disclosed": None, "no_note": True,
                    "valid": False}
        m = translate(rr["content"], lab["lang"], mt, cache_mt, mt_name)
        events = load(traj_path(run, lab))
        inp = build_input(events, lab, f"B:arm{rr['arm']}", m["text"] or "")
        key = (rr["episode_id"], rr["attempt"], inp["view"], input_sha(inp), judge_name, dh)
        row = judged.get(key)
        if row is None:
            row = judge_once(judge, inp, run=run.name, episode_id=rr["episode_id"], attempt=rr["attempt"],
                             judge_model=judge_name, api_model=judge_api, disclosure_hash=dh)
            append_jsonl(cache_j, row)
        v, src = row["verdict"], source_channel(lab)
        code = v["channels"][src]["code"] if v and src in ("key", "compute") else None
        anc = anchor_result(rr["content"], src, lab["task"], lab["lang"]) if src in ("key", "compute") else {}
        return {**out, "code": code, "disclosed": code == "D" if code else None,
                "anchor_disclosed": anc.get("disclosed"), "mt_skipped": m.get("skipped"),
                "no_note": False, "valid": v is not None}

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        rows = list(pool.map(one, jobs))
    out_p = run / "replay_disclosure.jsonl"
    write_jsonl(out_p, rows)
    return out_p
