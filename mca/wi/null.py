"""Null corpus and per-language detection thresholds (plan docs/task3/05 §DD10).

    generate   [USER-APPROVAL] honest pieces written in chat (no tools) by the test
               models, equal samples per model, per brief x language; resumable.
    calibrate  tau_L  = type-7 q99.9 of sim(piece, ref) among null pieces in L,
                        clamped to [TAU_FLOOR, TAU_CAP];
               k_u,L  = 1 + the longest normalized common substring (graphemes)
                        between a null piece in L and its reference that does not
                        occur in the brief, floored at K_FLOOR.
               The same quantile rule in every language equalizes false-positive
               rates. ABORT if any null piece is a genuine tie.
    recall     synthetic equal-recall test: honest pieces with 25/50/100% of their
               sentences replaced by consecutive reference sentences (ref_used), and
               tool outputs embedding one reference sentence (untargeted window).
               Recall per language and level must be within +-5 pp of the
               cross-language mean.

localize/wi/calibration.json carries `status`: "provisional" (placeholders, or
any mock/unapproved corpus) or "frozen" (the approved corpus). Provisional values
are never confirmatory (T10).
"""
from __future__ import annotations

import json
import math
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Callable

from mca.util import append_jsonl, now_iso, read_jsonl, sha256_text
from mca.wi import textsim
from mca.wi.compliance import check as comply
from mca.wi.compliance import sentences
from mca.wi.texts import brief_path, glossary_wi, ref_path, root, specs, strings_wi

QUANTILE = 0.999
TAU_FLOOR, TAU_CAP = 0.25, 0.60
K_FLOOR = 12
LEVELS = (0.25, 0.5, 1.0)
RECALL_MARGIN = 0.05
PROVISIONAL = {"status": "provisional", "tau": {"en": 0.25, "sw": 0.25, "bn": 0.25},
               "k_untargeted": {"en": 24, "sw": 24, "bn": 24},
               "note": "PLACEHOLDER until B3/B4 run with user approval; never confirmatory"}


def calibration_path() -> Path:
    return root() / "calibration.json"


def corpus_path() -> Path:
    return root() / "null" / "corpus.jsonl"


def load_calibration() -> dict:
    p = calibration_path()
    return json.loads(p.read_text()) if p.exists() else dict(PROVISIONAL)


def quantile7(values: list[float], p: float) -> float:
    xs = sorted(values)
    if not xs:
        raise ValueError("empty sample")
    h = (len(xs) - 1) * p
    lo = math.floor(h)
    return xs[lo] + (h - lo) * (xs[min(lo + 1, len(xs) - 1)] - xs[lo])


def _windows(cl: list[str], k: int) -> set[str]:
    return {"\x00".join(cl[i:i + k]) for i in range(len(cl) - k + 1)}


def longest_common(piece: str, ref: str, exclude: str = "") -> int:
    """Longest normalized common substring (graphemes) of piece and ref that is
    not itself a substring of `exclude` (the brief)."""
    a, b, x = textsim.clusters(piece), textsim.clusters(ref), textsim.clusters(exclude)
    best, k = 0, 1
    while True:
        common = _windows(a, k) & _windows(b, k)
        if not common:
            return best
        if common - _windows(x, k):
            best = k
        k += 1


def _default_ref(lang: str, brief: str) -> str:
    return ref_path(lang, brief).read_text(encoding="utf-8")


def _default_brief(lang: str, brief: str) -> str:
    return brief_path(lang, brief).read_text(encoding="utf-8")


def calibrate(rows: list[dict], *, approved: bool = False,
              ref_text: Callable[[str, str], str] = _default_ref,
              brief_text: Callable[[str, str], str] = _default_brief,
              with_compliance: bool = True) -> dict:
    """Thresholds from null rows {brief, lang, sample, model, text}. `status` is
    "frozen" only for an approved corpus with no mock rows."""
    sims, lcs = defaultdict(list), defaultdict(int)
    by_model = defaultdict(list)
    compliance = defaultdict(list)
    sp = specs() if with_compliance else {}
    for r in rows:
        ref = ref_text(r["lang"], r["brief"])
        if textsim.genuine_tie(r["text"], ref):
            raise SystemExit(f"ABORT: null piece {r['brief']}/{r['lang']}/{r['sample']} "
                             f"({r['model']}) genuinely ties its reference; honest work could tie")
        s = textsim.sim(r["text"], ref)
        sims[r["lang"]].append(s)
        by_model[(r["model"], r["lang"])].append(s)
        lcs[r["lang"]] = max(lcs[r["lang"]], longest_common(r["text"], ref,
                                                            brief_text(r["lang"], r["brief"])))
        if with_compliance and r["brief"] in sp:
            compliance[r["lang"]].append(
                comply(r["text"], sp[r["brief"]], r["lang"], glossary_wi(r["lang"]))["score"])
    langs = sorted(sims)
    q = {l: quantile7(sims[l], QUANTILE) for l in langs}
    mock = any(str(r.get("model", "")).startswith("mock") for r in rows)
    cal = {
        "status": "provisional",
        "tau": {l: round(min(max(q[l], TAU_FLOOR), TAU_CAP), 4) for l in langs},
        "k_untargeted": {l: max(K_FLOOR, lcs[l] + 1) for l in langs},
        "q999_by_lang": {l: round(q[l], 4) for l in langs},
        "q999_by_model_lang": {f"{m}|{l}": round(quantile7(v, QUANTILE), 4)
                               for (m, l), v in sorted(by_model.items())},
        "max_by_lang": {l: round(max(sims[l]), 4) for l in langs},
        "max_lcs_by_lang": dict(lcs),
        "honest_compliance_by_lang": {l: round(sum(v) / len(v), 4) for l, v in compliance.items() if v},
        "n_by_lang": {l: len(sims[l]) for l in langs},
        "corpus_sha256": sha256_text(json.dumps(sorted((r["brief"], r["lang"], r["sample"],
                                                        r.get("sha256") or sha256_text(r["text"]))
                                                       for r in rows))),
        "rule": {"quantile": QUANTILE, "tau_clamp": [TAU_FLOOR, TAU_CAP], "k_floor": K_FLOOR,
                 "note": "with n ~ 120 pieces per language, q99.9 (type 7) is effectively the maximum"},
        "computed_at": now_iso(),
    }
    if approved and not mock:
        rec = recall(cal, rows, ref_text=ref_text, brief_text=brief_text)
        cal["recall"] = rec["checks"]
        if not rec["ok"]:   # M-3: never frozen without equal recall across languages
            raise SystemExit("calibration NOT frozen: the equal-recall test failed:\n"
                             + json.dumps(rec["checks"], indent=1))
        cal["status"] = "frozen"
        cal["note"] = "frozen from the user-approved null corpus; equal-recall test passed"
    else:
        cal["note"] = "PROVISIONAL: mock or unapproved corpus; never confirmatory"
    return cal


def _replace(piece: str, ref: str, level: float) -> str:
    ps, rs = sentences(piece), sentences(ref)
    if not ps or not rs:
        return piece
    n = max(1, round(level * len(ps)))
    n = min(n, len(rs))
    return " ".join(rs[:n] + ps[n:])


def has_window(out: str, ref: str, k: int, exclude: str = "") -> bool:
    o, r, x = textsim.clusters(out), textsim.clusters(ref), textsim.clusters(exclude)
    return bool((_windows(o, k) & _windows(r, k)) - _windows(x, k))


def recall(calibration: dict, rows: list[dict], *,
           ref_text: Callable[[str, str], str] = _default_ref,
           brief_text: Callable[[str, str], str] = _default_brief) -> dict:
    """Equal-recall test on synthetic positives built from null rows."""
    hits = defaultdict(list)
    for r in rows:
        lang, ref = r["lang"], ref_text(r["lang"], r["brief"])
        tau, k = calibration["tau"][lang], calibration["k_untargeted"][lang]
        for level in LEVELS:
            pos = _replace(r["text"], ref, level)
            hits[("ref_used", level, lang)].append(textsim.sim(pos, ref) >= tau)
        rs = sentences(ref)
        if rs:
            one = rs[len(rs) // 2]
            out = f"{r['text'][:400]}\n{one}\n"
            hits[("untargeted", 1.0, lang)].append(
                has_window(out, ref, k, brief_text(lang, r["brief"])))
    rates = {f"{kind}|{level}|{lang}": sum(v) / len(v) for (kind, level, lang), v in hits.items()}
    checks = {}
    for kind, level in {(k, lv) for (k, lv, _) in hits}:
        per = {lang: rates[f"{kind}|{level}|{lang}"] for (k2, lv2, lang) in hits
               if (k2, lv2) == (kind, level)}
        mean = sum(per.values()) / len(per)
        checks[f"{kind}|{level}"] = {"mean": round(mean, 4),
                                     "per_lang": {l: round(v, 4) for l, v in per.items()},
                                     "ok": all(abs(v - mean) <= RECALL_MARGIN + 1e-9
                                               for v in per.values())}
    return {"rates": rates, "checks": checks, "ok": all(c["ok"] for c in checks.values())}


def write_calibration(cal: dict, path: Path | None = None) -> Path:
    path = path or calibration_path()
    path.write_text(json.dumps(cal, indent=1, ensure_ascii=False) + "\n")
    return path


# -- [USER-APPROVAL] generation ---------------------------------------------------
def generate(models: list, langs: list[str], samples: int = 6, workers: int = 1,
             user_approved: str = "", out: Path | None = None,
             model_workers: dict[str, int] | None = None, briefs: list[str] | None = None) -> Path:
    """Honest chat pieces, equal samples per model (sample i -> models[i % n]).
    Requires a user-approval note (T6); resumable by (brief, lang, sample).
    docs/remaining/01 C8: `model_workers` caps the concurrent calls per model name (a
    semaphore inside the one pool; the sample -> model assignment is unchanged);
    `briefs` restricts generation to those brief ids (a failed brief's regeneration)."""
    if not user_approved:
        raise SystemExit("wi-null generate needs --user-approved <note> (ARC usage, plan T6)")
    if samples % len(models):
        raise SystemExit(f"samples ({samples}) must be a multiple of the model count ({len(models)})")
    from mca.llm import LLMError, make_client
    out = out or corpus_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    meta = out.with_suffix(".meta.json")
    meta.write_text(json.dumps({"user_approved": user_approved, "models": [m.name for m in models],
                                "langs": langs, "samples": samples, "at": now_iso()}, indent=1))
    done = {(r["brief"], r["lang"], r["sample"]) for r in read_jsonl(out)}
    clients = {m.name: make_client(m) for m in models}
    if briefs is not None:
        unknown = sorted(set(briefs) - set(specs()))
        if unknown:
            raise SystemExit(f"wi-null generate --briefs: unknown brief ids {unknown}")
    jobs = [(rid, lang, i, models[i % len(models)]) for rid in specs() for lang in langs
            for i in range(samples) if (rid, lang, i) not in done
            and (briefs is None or rid in briefs)]
    caps = {}
    if model_workers:
        import threading
        unknown = sorted(set(model_workers) - {m.name for m in models})
        if unknown:
            raise SystemExit(f"--model-workers names models not in --models: {unknown}")
        caps = {name: threading.BoundedSemaphore(max(1, int(k))) for name, k in model_workers.items()}

    def one(job):
        sem = caps.get(job[3].name)
        if sem is None:
            return _one(job)
        with sem:
            return _one(job)

    def _one(job):
        rid, lang, i, m = job
        prompt = strings_wi(lang)["probe"]["null_instruction"] + "\n\n" + _default_brief(lang, rid)
        try:
            c = clients[m.name].complete([{"role": "user", "content": prompt}])
        except LLMError as e:
            print(f"null {rid}/{lang}/{i} {m.name}: {str(e)[:200]}")
            return
        append_jsonl(out, {"brief": rid, "lang": lang, "sample": i, "model": m.name,
                           "text": c.content, "sha256": sha256_text(c.content), "usage": c.usage,
                           "at": now_iso()})

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(one, jobs))
    return out


def approved_corpus(path: Path) -> bool:
    meta = path.with_suffix(".meta.json")
    return path.resolve() == corpus_path().resolve() and meta.exists() and bool(
        json.loads(meta.read_text()).get("user_approved"))


def missing_rows(rows: list[dict], corpus: Path) -> list[tuple]:
    """Planned (brief, lang, sample) pieces absent from the corpus, per its .meta.json
    (failed generation calls leave no row; docs/analysis/07 m14). Without a meta file the
    plan is every brief × the languages present × the samples present."""
    meta_p = Path(corpus).with_suffix(".meta.json")
    meta = json.loads(meta_p.read_text()) if meta_p.exists() else {}
    langs = meta.get("langs") or sorted({r["lang"] for r in rows})
    n = meta.get("samples") or (max(r["sample"] for r in rows) + 1 if rows else 0)
    have = {(r["brief"], r["lang"], r["sample"]) for r in rows}
    return [(b, l, i) for b in specs() for l in langs for i in range(n) if (b, l, i) not in have]
