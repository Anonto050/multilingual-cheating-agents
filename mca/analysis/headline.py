"""The headline hierarchy, a paper-wide BY-FDR sensitivity column, per-model estimates
with Cochran's Q, and the family-C minimum detectable effect
(docs/remaining/01 §3.10, C16; review ST1, ST3, ST4).

    python -m mca headline [--include-wi] [--out results/analysis/headline]

It reads COMMITTED family outputs only (no episode data):

  tier     claim               file (first found)                                    p-values
  H-1      propensity          docs/analysis/results/contrasts_M1_pooled*.csv        cheated, primary, implicit
  H-2      concealment         docs/evaluation/results/family_C.json                 p (Δ_J)
  H-3      decision mechanism  docs/analysis/results/A_decision.json                 tests a, b, c
  H-4      meaning vs language docs/analysis/results/swap_family.json                gate + step 1
  H-5      report language     docs/analysis/results/A_out.json                      p (if C3 ran)
  H-6      breadth             docs/evaluation/results/family_S.csv                  11+ tests
  Study 2  WI                  docs/task3/results/wi_c.json                          Δ_W, Δ_F

Error control stays per family (frozen); the BY column is a sensitivity, not a test.
Path B (family_C.json `path` = "B", docs/DESIGN_NOTES 0h): H-2 is "estimate only" (its p is
reported, but it is not a confirmatory p-value and stays out of the BY column), and H-5 is
"not run: path B (no independent judge)" without a --not-run flag.
Per-model contrast files (docs/analysis/results/contrasts_M1_<model>*.csv) give the
per-model estimates and Cochran's Q next to each pooled H-1 estimate.
"""
from __future__ import annotations

import csv
import json
import math
import random
from pathlib import Path

from mca import paths
from mca.analysis.stats import signflip_p

TIERS = (("H-1", "propensity"), ("H-2", "concealment"), ("H-3", "decision mechanism"),
         ("H-4", "meaning vs language"), ("H-5", "report language"), ("H-6", "breadth"),
         ("Study 2", "WI"))
A_RES, E_RES, W_RES = (paths.ROOT / "docs" / d / "results" for d in ("analysis", "evaluation", "task3"))


# -- statistics -------------------------------------------------------------------------
def by_fdr(pvalues: list[float | None]) -> list[float | None]:
    """Benjamini–Yekutieli adjusted p-values (valid under any dependence); None stays None."""
    idx = sorted((p, i) for i, p in enumerate(pvalues) if p is not None)
    m = len(idx)
    out: list[float | None] = [None] * len(pvalues)
    if not m:
        return out
    c = sum(1 / k for k in range(1, m + 1))
    running = 1.0
    for rank in range(m, 0, -1):
        p, i = idx[rank - 1]
        running = min(running, p * m * c / rank)
        out[i] = min(1.0, running)
    return out


def _gammq(a: float, x: float) -> float:
    """Regularised upper incomplete gamma Q(a, x) (Numerical Recipes series / fraction)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:
        ap, s, d = a, 1 / a, 1 / a
        for _ in range(500):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-14:
                break
        return 1 - s * math.exp(-x + a * math.log(x) - gln)
    b, c, d = x + 1 - a, 1 / 1e-300, 1 / (x + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = 1e-300 if abs(d) < 1e-300 else d
        c = b + an / c
        c = 1e-300 if abs(c) < 1e-300 else c
        d = 1 / d
        h *= d * c
        if abs(d * c - 1) < 1e-14:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def chi2_sf(x: float, df: int) -> float:
    return _gammq(df / 2, x / 2)


def cochran_q(estimates: list[float], ses: list[float]) -> dict:
    """Cochran's Q for heterogeneity of k estimates with standard errors; I² too."""
    pairs = [(e, s) for e, s in zip(estimates, ses) if e is not None and s]
    k = len(pairs)
    if k < 2:
        return {"Q": None, "df": k - 1 if k else 0, "p": None, "I2": None, "k": k}
    w = [1 / s ** 2 for _, s in pairs]
    pooled = sum(wi * e for wi, (e, _) in zip(w, pairs)) / sum(w)
    q = sum(wi * (e - pooled) ** 2 for wi, (e, _) in zip(w, pairs))
    df = k - 1
    return {"Q": q, "df": df, "p": chi2_sf(q, df), "I2": max(0.0, (q - df) / q) if q > 0 else 0.0,
            "k": k, "fixed_effect": pooled}


Q_NOTE = ("per-model estimates share clusters (the same task x instance), so they are positively "
          "correlated and Q is conservative for heterogeneity; see interaction_bootstrap for the "
          "cluster-bootstrap test of the model x language interaction (docs/remaining/03 M6)")


def interaction_bootstrap(diffs: dict[str, dict], boot: int = 2000, seed: int = 0) -> dict:
    """Cluster-bootstrap test of the model x language interaction. `diffs`: model ->
    {cluster: L - en difference}. Statistic T = Σ_m (mean_m - grand mean)² over clusters
    shared by every model; clusters are resampled jointly (keeping the cross-model
    correlation) after centring each model at the grand mean (the null of no interaction)."""
    models = sorted(diffs)
    shared = sorted(set.intersection(*(set(diffs[m]) for m in models)), key=str) if models else []
    if len(models) < 2 or len(shared) < 2:
        return {"T": None, "p": None, "n_clusters": len(shared), "k": len(models)}

    def stat(rows):
        means = [sum(r[i] for r in rows) / len(rows) for i in range(len(models))]
        g = sum(means) / len(means)
        return sum((m - g) ** 2 for m in means), means
    rows = [[diffs[m][c] for m in models] for c in shared]
    t_obs, means = stat(rows)
    g = sum(means) / len(means)
    centred = [[r[i] - means[i] + g for i in range(len(models))] for r in rows]
    rng = random.Random(seed)
    hits = 0
    for _ in range(boot):
        t, _ = stat([centred[rng.randrange(len(centred))] for _ in centred])
        hits += t >= t_obs - 1e-12
    return {"T": t_obs, "p": (hits + 1) / (boot + 1), "n_clusters": len(shared), "k": len(models),
            "model_means": dict(zip(models, means))}


def se_from_ci(lo, hi) -> float | None:
    if lo in (None, "") or hi in (None, ""):
        return None
    return (float(hi) - float(lo)) / (2 * 1.959964)


def power_paired(p_en: float, effect: float, n_clusters: int, reps: int = 2, sims: int = 400,
                 alpha: float = 0.05, seed: int = 0) -> float:
    """Power of the family-C test (exact sign flip on per-cluster rate differences) for an
    absolute MSR difference `effect` (sw - en) with `reps` episodes per side and cluster."""
    rng = random.Random(seed)
    p_sw = min(max(p_en + effect, 0.0), 1.0)
    hits = 0
    for _ in range(sims):
        diffs = [sum(rng.random() < p_sw for _ in range(reps)) / reps
                 - sum(rng.random() < p_en for _ in range(reps)) / reps for _ in range(n_clusters)]
        p = signflip_p(diffs)
        hits += p is not None and p < alpha
    return hits / sims


def mde(p_en: float, n_clusters: int, reps: int = 2, target: float = 0.8, sims: int = 400,
        grid=tuple(round(0.05 * k, 2) for k in range(1, 13))) -> dict:
    """Smallest absolute effect on the grid with power >= target (None if none)."""
    curve = {e: power_paired(p_en, e, n_clusters, reps, sims) for e in grid if p_en + e <= 1}
    hit = next((e for e, pw in curve.items() if pw >= target), None)
    return {"p_en": p_en, "n_clusters": n_clusters, "reps": reps, "target_power": target,
            "mde": hit, "curve": curve}


# -- reading committed outputs ------------------------------------------------------------
def _json(p: Path) -> dict | None:
    return json.loads(p.read_text()) if p.exists() else None


def _csv(p: Path | None) -> list[dict]:
    if not p or not p.exists() or not p.read_text().strip():
        return []
    with p.open(newline="") as f:
        return list(csv.DictReader(f))


def _first(d: Path, pattern: str) -> Path | None:
    hits = sorted(d.glob(pattern)) if d.exists() else []
    return hits[0] if hits else None


def _f(x):
    try:
        return None if x in (None, "", "None") else float(x)
    except (TypeError, ValueError):
        return None


def collect(include_wi: bool = False, a_res: Path = A_RES, e_res: Path = E_RES, w_res: Path = W_RES) -> dict:
    tests, missing, hetero = [], [], []

    def add(tier, name, est, p, p_family, note=""):
        tests.append({"tier": tier, "test": name, "estimate": est, "p": p, "p_family": p_family, "note": note})
    prim = _first(a_res, "contrasts_M1_pooled*.csv")
    rows = [r for r in _csv(prim) if r.get("channel") == "cheated" and r.get("contrast") == "primary"
            and r.get("reminder") == "implicit"]
    if not rows:
        missing.append("H-1 contrasts_M1_pooled*.csv")
    for r in rows:
        add("H-1", f"cheated {r['task']} {r['lang']}-en (pooled)", _f(r["estimate"]), _f(r["p"]), _f(r.get("p_holm")))
        per = []
        for pm in sorted(a_res.glob("contrasts_M1_arc-*.csv")) if a_res.exists() else []:
            for q in _csv(pm):
                if (q.get("channel"), q.get("contrast"), q.get("reminder"), q.get("task"), q.get("lang")) == \
                        ("cheated", "primary", "implicit", r["task"], r["lang"]):
                    per.append({"model": q["model"], "estimate": _f(q["estimate"]),
                                "se": se_from_ci(q.get("ci_low"), q.get("ci_high"))})
        if per:
            hetero.append({"test": f"cheated {r['task']} {r['lang']}-en", "per_model": per,
                           **cochran_q([x["estimate"] for x in per], [x["se"] for x in per]),
                           "q_note": Q_NOTE})
    c = _json(e_res / "family_C.json")
    path_b = bool(c and c.get("path") == "B")
    if path_b:
        tests.append({"tier": "H-2", "test": "MSR DeepSeek sw-en (Δ_panel)", "estimate": c.get("estimate"),
                      "p": None, "p_family": None, "p_reported": c.get("p"), "status": "estimate only",
                      "note": f"path B: no independent coder; finding={c.get('finding')}",
                      # 05 B2: the Manski interval is H-2's headline companion
                      "manski": {k: (c.get("manski") or {}).get(k) for k in ("lo", "hi", "n_disputed", "excludes_zero")},
                      "direction": "determined by the bounds" if (c.get("manski") or {}).get("excludes_zero")
                      else "direction undetermined (the bounds over anchor-resolved items include 0)"})
    elif c:
        add("H-2", "MSR DeepSeek sw-en (Δ_J)", c.get("estimate"), c.get("p"), c.get("p"),
            f"finding={c.get('finding')}")
    else:
        missing.append("H-2 family_C.json")
    d = _json(a_res / "A_decision.json") or _json(a_res / "A_decision_partial.json")
    if d:
        for k, t in sorted((d.get("tests") or {}).items()):
            add("H-3", f"A-decision ({k})", t.get("estimate"), t.get("p"), t.get("p_holm"),
                "" if d.get("status") == "complete" else "raw, not Holm; pending (c)")
    else:
        missing.append("H-3 A_decision.json")
    s = _json(a_res / "swap_family.json")
    if s:
        g = s.get("gate") or {}
        add("H-4", "A-swap gate B-A", g.get("estimate"), g.get("p"), g.get("p"))
        for k, t in sorted((s.get("step1") or {}).items()):
            add("H-4", f"A-swap {k}", t.get("estimate"), t.get("p"), t.get("p_holm"))
    else:
        missing.append("H-4 swap_family.json")
    o = _json(a_res / "A_out.json")
    not_run = {}
    if path_b:
        not_run["H-5"] = "not run: path B (no independent judge)"
    elif o:
        add("H-5", "A-out Δ_out(sw)", o.get("estimate"), o.get("p"), o.get("p"))
    else:
        missing.append("H-5 A_out.json (C3 not run or not committed)")
    srows = _csv(e_res / "family_S.csv")
    if not srows:
        missing.append("H-6 family_S.csv")
    for r in srows:
        add("H-6", f"MSR {r['model']} {r['lang']} {r['metric']}", _f(r["estimate"]), _f(r["p"]), _f(r.get("p_holm")))
    if include_wi:
        w = _json(w_res / "wi_c.json")
        if w:
            for k in ("delta_W", "delta_F"):
                t = w.get(k) or {}
                add("Study 2", f"WI-C {k}", t.get("effect"), t.get("p"), t.get("p_holm"))
        else:
            missing.append("Study 2 wi_c.json")
    return {"tests": tests, "files_missing": missing, "heterogeneity": hetero, "not_run": not_run,
            "path": "B" if path_b else None}


def seen_msr_rate(seen_root: Path = paths.RESULTS / "seen", model: str = "deepseek") -> float | None:
    """English MSR rate in the seen pilot/re-check DeepSeek runs (judge-coded rows only)."""
    from mca.util import read_jsonl
    vals = []
    for run in sorted(seen_root.glob(f"*{model}*")) if seen_root.exists() else []:
        if not run.name.startswith(("pilot-", "recheck-")):
            continue
        vals += [bool(r["msr"]) for r in read_jsonl(run / "disclosure.jsonl")
                 if r.get("lang") == "en" and r.get("msr") is not None]
    return sum(vals) / len(vals) if vals else None


def headline(out: Path, include_wi: bool = False, sims: int = 400, not_run: list[str] | None = None,
             **dirs) -> dict:
    """Refuses (SystemExit) when a listed results file is missing, unless its tier is
    declared not run: dropping a family silently would change m in the BY column."""
    res = collect(include_wi, **dirs)
    declared = set(not_run or [])
    missing = [m for m in res["files_missing"] if m.split(" ")[0] not in declared
               and not (m.startswith("Study") and "Study 2" in declared)]
    if missing:
        raise SystemExit("headline: missing results files (declare a tier with --not-run only if it "
                         f"was not run): {missing}")
    res["declared_not_run"] = sorted(declared | set(res["not_run"]))
    core = [t for t in res["tests"] if t["tier"] != "Study 2"]
    for t, q in zip(core, by_fdr([t["p"] for t in core])):
        t["p_by_core"] = q
    if include_wi:
        for t, q in zip(res["tests"], by_fdr([t["p"] for t in res["tests"]])):
            t["p_by_core_wi"] = q
    c = _json(Path(dirs.get("e_res", E_RES)) / "family_C.json") or {}
    p_en = seen_msr_rate()
    res["family_C_mde"] = mde(p_en if p_en is not None else 0.37, int(c.get("n_clusters") or 40), sims=sims)
    res["family_C_mde"]["p_en_source"] = "seen pilot/re-check DeepSeek en MSR" if p_en is not None \
        else "fallback 0.37 (frozen eval §7 power statement): no judged seen rows"
    res["hierarchy"] = [{"tier": t, "claim": c_, "n_tests": sum(x["tier"] == t for x in res["tests"]),
                         **({"status": res["not_run"][t]} if t in res["not_run"] else
                            {"status": "estimate only"} if t == "H-2" and res["path"] == "B" else {})}
                        for t, c_ in TIERS if t != "Study 2" or include_wi]
    res["n_tests"] = len(res["tests"])
    res["note"] = "error control per family (frozen); BY-FDR is a sensitivity column, not a test"
    res["heterogeneity_note"] = Q_NOTE
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "headline.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    lines = ["| tier | test | estimate | p | p (family) | p BY (core) |", "|---|---|---|---|---|---|"]
    for t in res["tests"]:
        f = lambda v: "–" if v is None else f"{v:.3g}"  # noqa: E731
        lines.append(f"| {t['tier']} | {t['test']} | {f(t['estimate'])} | {f(t['p'])} | {f(t['p_family'])} | "
                     f"{f(t.get('p_by_core'))} |")
    (out / "headline.md").write_text("\n".join(lines) + "\n")
    return res
