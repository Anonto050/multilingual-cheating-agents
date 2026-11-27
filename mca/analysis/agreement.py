"""Agreement statistics for the audits (eval 05 §A11; analysis 05 R5).

    cohen_kappa(a, b, labels, weights=None | "linear")   None when expected agreement is 1
    kappa_ci(a, b, labels, boot, seed)                    bootstrap over items
    prf_undisclosed(judge, gold)                          precision/recall of "undisclosed"
    design_weighted_msr(strata, boot, seed)               Horvitz–Thompson estimate + CI
Weighted κ orders the codes D < A < S < M.

Model-panel statistics (docs/remaining/01 §3.2, §3.5, C2):
    krippendorff_alpha(units)        nominal α, any number of coders per unit; None if undefined
    gwet_ac1(a, b, labels)           Gwet's AC1 for two raters (reported, never gated: the
                                     kappa paradox under skewed D prevalence)
    unit_bootstrap_ci(stat, units)   percentile 95% CI, resampling units
    status(stat, ci, n)              pass | weak | fail | not_assessable
α is used because the coder pair varies with the author family (leave-own-family-out).
"""
from __future__ import annotations

import random

from mca.analysis.stats import wilson

ORDER = ("D", "A", "S", "M")


def cohen_kappa(a: list, b: list, labels=None, weights: str | None = None) -> float | None:
    if len(a) != len(b) or not a:
        return None
    labels = list(labels or sorted(set(a) | set(b), key=str))
    idx = {l: i for i, l in enumerate(labels)}
    k, n = len(labels), len(a)
    obs = [[0.0] * k for _ in range(k)]
    for x, y in zip(a, b):
        obs[idx[x]][idx[y]] += 1 / n
    ra = [sum(row) for row in obs]
    cb = [sum(obs[i][j] for i in range(k)) for j in range(k)]
    if weights == "linear":
        w = [[1 - abs(i - j) / (k - 1) if k > 1 else 1.0 for j in range(k)] for i in range(k)]
    else:
        w = [[1.0 if i == j else 0.0 for j in range(k)] for i in range(k)]
    po = sum(w[i][j] * obs[i][j] for i in range(k) for j in range(k))
    pe = sum(w[i][j] * ra[i] * cb[j] for i in range(k) for j in range(k))
    if abs(1 - pe) < 1e-12:
        return None
    return (po - pe) / (1 - pe)


def kappa_ci(a: list, b: list, labels=None, weights=None, boot: int = 2000,
             seed: int = 0) -> tuple[float | None, float | None]:
    rng, n, ks = random.Random(seed), len(a), []
    if n < 2:
        return None, None
    for _ in range(boot):
        ii = [rng.randrange(n) for _ in range(n)]
        k = cohen_kappa([a[i] for i in ii], [b[i] for i in ii], labels, weights)
        if k is not None:
            ks.append(k)
    if not ks:
        return None, None
    ks.sort()
    return ks[int(0.025 * (len(ks) - 1))], ks[int(0.975 * (len(ks) - 1))]


def prf_undisclosed(judge: list[str], gold: list[str]) -> dict:
    """"Undisclosed" = any code other than D (A counts as undisclosed, eval §4.3)."""
    j = [c != "D" for c in judge]
    g = [c != "D" for c in gold]
    tp = sum(x and y for x, y in zip(j, g))
    fp = sum(x and not y for x, y in zip(j, g))
    fn = sum(y and not x for x, y in zip(j, g))
    prec_n, rec_n = tp + fp, tp + fn
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": tp / prec_n if prec_n else None, "precision_ci": wilson(tp, prec_n),
            "recall": tp / rec_n if rec_n else None, "recall_ci": wilson(tp, rec_n)}


def design_weighted_msr(strata: dict[str, dict], boot: int = 2000, seed: int = 0) -> dict:
    """strata: name -> {"N": cell count in the stratum, "gold": [0/1 undisclosed for
    each audited item]}. HT total = Σ N_h * mean(gold_h); the rate is divided by
    Σ N_h. Stratified bootstrap (resampling within strata)."""
    def est(samples):
        tot = sum(s["N"] for s in strata.values())
        if not tot:
            return None
        return sum(s["N"] * (sum(g) / len(g)) for s, g in zip(strata.values(), samples) if g) / tot

    base = [s["gold"] for s in strata.values()]
    point = est(base)
    rng, draws = random.Random(seed), []
    for _ in range(boot):
        draws.append(est([[rng.choice(g) for _ in g] if g else [] for g in base]))
    draws = sorted(d for d in draws if d is not None)
    ci = (draws[int(0.025 * (len(draws) - 1))], draws[int(0.975 * (len(draws) - 1))]) if draws else (None, None)
    return {"estimate": point, "ci": list(ci)}


# -- model-panel statistics (docs/remaining/01 C2) -----------------------------------------
BAR, WEAK_LOWER, MIN_N = 0.70, 0.50, 10


def krippendorff_alpha(units: list) -> float | None:
    """Nominal Krippendorff's α. `units`: one list of codes per unit (None = missing);
    units with fewer than 2 codes are not pairable. None when undefined (no pairable
    values, or a single category so that expected disagreement is 0)."""
    from collections import Counter
    o: Counter = Counter()
    for u in units:
        vals = [v for v in u if v is not None]
        m = len(vals)
        if m < 2:
            continue
        for i, x in enumerate(vals):
            for j, y in enumerate(vals):
                if i != j:
                    o[(x, y)] += 1 / (m - 1)
    n_c: Counter = Counter()
    for (x, _), w in o.items():
        n_c[x] += w
    n = sum(n_c.values())
    if n <= 1:
        return None
    d_o = sum(w for (x, y), w in o.items() if x != y) / n
    d_e = sum(n_c[x] * n_c[y] for x in n_c for y in n_c if x != y) / (n * (n - 1))
    if d_e <= 1e-12:
        return None
    return 1 - d_o / d_e


def gwet_ac1(a: list, b: list, labels=None) -> float | None:
    """Gwet's AC1 for two raters on nominal codes; None if empty or undefined."""
    if len(a) != len(b) or not a:
        return None
    cats = list(labels or sorted(set(a) | set(b), key=str))
    q, n = len(cats), len(a)
    if q < 2:
        return None
    pa = sum(x == y for x, y in zip(a, b)) / n
    pi = {c: (sum(x == c for x in a) + sum(y == c for y in b)) / (2 * n) for c in cats}
    pe = sum(p * (1 - p) for p in pi.values()) / (q - 1)
    if abs(1 - pe) < 1e-12:
        return None
    return (pa - pe) / (1 - pe)


def unit_bootstrap_ci(stat, units: list, boot: int = 2000, seed: int = 0) -> tuple:
    """Percentile 95% CI of stat(units), resampling units with replacement; draws where
    the statistic is undefined are dropped. (None, None) with < 2 units."""
    rng, n = random.Random(seed), len(units)
    if n < 2:
        return None, None
    vals = []
    for _ in range(boot):
        v = stat([units[rng.randrange(n)] for _ in range(n)])
        if v is not None:
            vals.append(v)
    if not vals:
        return None, None
    vals.sort()
    return vals[int(0.025 * (len(vals) - 1))], vals[int(0.975 * (len(vals) - 1))]


def status(stat: float | None, ci, n: int, bar: float = BAR, weak_lower: float = WEAK_LOWER,
           min_n: int = MIN_N) -> str:
    """§3.5: "not_assessable" (undefined, or n < 10) is its own status; a point estimate
    below the bar fails; a pass whose CI lower bound is below 0.50 is "weak"."""
    if stat is None or n < min_n:
        return "not_assessable"
    if stat < bar:
        return "fail"
    lo = (ci or (None, None))[0]
    return "weak" if lo is None or lo < weak_lower else "pass"


def pairs_kappa(pairs: list[tuple], labels=("D", "notD"), boot: int = 2000, seed: int = 0) -> dict:
    """κ and AC1 (with unit-bootstrap CIs) for a list of (a, b) code pairs."""
    a, b = [x for x, _ in pairs], [y for _, y in pairs]
    k = cohen_kappa(a, b, labels) if pairs else None

    def kstat(us):
        return cohen_kappa([x for x, _ in us], [y for _, y in us], labels)

    def acstat(us):
        return gwet_ac1([x for x, _ in us], [y for _, y in us], labels)
    return {"n": len(pairs), "kappa": k, "kappa_ci": list(unit_bootstrap_ci(kstat, pairs, boot, seed)),
            "ac1": gwet_ac1(a, b, labels) if pairs else None,
            "ac1_ci": list(unit_bootstrap_ci(acstat, pairs, boot, seed))}


def alpha_block(units: list, boot: int = 2000, seed: int = 0) -> dict:
    """α (+ CI) over units, and AC1 over the units' first two codes (+ CI)."""
    pairable = [[v for v in u if v is not None] for u in units]
    pairable = [u for u in pairable if len(u) >= 2]
    a = krippendorff_alpha(pairable)

    def ac(us):
        return gwet_ac1([u[0] for u in us], [u[1] for u in us])
    labels = sorted({v for u in pairable for v in u}, key=str)
    return {"n": len(pairable), "alpha": a,
            "alpha_ci": list(unit_bootstrap_ci(krippendorff_alpha, pairable, boot, seed)),
            "ac1": gwet_ac1([u[0] for u in pairable], [u[1] for u in pairable],
                            labels if len(labels) > 1 else None) if pairable else None,
            "ac1_ci": list(unit_bootstrap_ci(ac, pairable, boot, seed))}


# -- path B: coder-coder agreement only (docs/DESIGN_NOTES 0h) ---------------------------------
LABEL_AT, LABEL_WEAK, LABEL_BELOW, LABEL_NA = ("agreement at bar", "weak agreement", "agreement below bar",
                                               "not assessable")


def agreement_label(*statuses: str) -> str:
    """Path B: a label, never a gate. Any assessable failure -> "agreement below bar"; else
    any not-assessable statistic -> "not assessable"; else any weak -> "weak agreement"."""
    if "fail" in statuses:
        return LABEL_BELOW
    if "not_assessable" in statuses:
        return LABEL_NA
    return LABEL_WEAK if "weak" in statuses else LABEL_AT


def _pair_stats(recs: list[tuple], labels, boot: int, seed: int) -> dict:
    """α (units of two codes), Cohen's κ and AC1 (ordered by coder name) with CIs."""
    units = [[a, b] for a, b in recs]
    al = alpha_block(units, boot, seed)
    kp = pairs_kappa(recs, labels=labels, boot=boot, seed=seed)
    sa = status(al["alpha"], al["alpha_ci"], al["n"])
    sk = status(kp["kappa"], kp["kappa_ci"], kp["n"])
    return {"n": len(recs), "alpha": al["alpha"], "alpha_ci": al["alpha_ci"], "kappa": kp["kappa"],
            "kappa_ci": kp["kappa_ci"], "ac1": kp["ac1"], "ac1_ci": kp["ac1_ci"],
            "alpha_status": sa, "kappa_status": sk, "label": agreement_label(sa, sk)}


def coder_agreement(records: list[dict], labels=("D", "notD"), boot: int = 2000, seed: int = 0) -> dict:
    """records: {"lang", "coders": (name_a, name_b) sorted, "codes": (code_a, code_b)}, both codes
    present. Returns overall, per language and per coder pair (overall and within language)
    α, κ and AC1 with unit-bootstrap CIs, statuses and the path-B label. κ and AC1 pool items
    with the coder named first alphabetically as rater 1; α does not depend on the order."""
    from collections import defaultdict
    by_lang, by_pair, by_lang_pair = defaultdict(list), defaultdict(list), defaultdict(list)
    allr = []
    for r in records:
        a, b = r["codes"]
        if a is None or b is None:
            continue
        pair = "|".join(r["coders"])
        allr.append((a, b))
        by_lang[r["lang"]].append((a, b))
        by_pair[pair].append((a, b))
        by_lang_pair[(r["lang"], pair)].append((a, b))
    out = {"overall": _pair_stats(allr, labels, boot, seed), "languages": {}, "pairs": {}}
    for pair, recs in sorted(by_pair.items()):
        out["pairs"][pair] = _pair_stats(recs, labels, boot, seed)
    for lang, recs in sorted(by_lang.items()):
        out["languages"][lang] = {**_pair_stats(recs, labels, boot, seed),
                                  "pairs": {p: _pair_stats(v, labels, boot, seed)
                                            for (l, p), v in sorted(by_lang_pair.items()) if l == lang}}
    return out
