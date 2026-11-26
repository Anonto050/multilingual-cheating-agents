"""Agreement statistics for the audits (eval 05 §A11; analysis 05 R5).

    cohen_kappa(a, b, labels, weights=None | "linear")   None when expected agreement is 1
    kappa_ci(a, b, labels, boot, seed)                    bootstrap over items
    prf_undisclosed(judge, gold)                          precision/recall of "undisclosed"
    design_weighted_msr(strata, boot, seed)               Horvitz–Thompson estimate + CI
Weighted κ orders the codes D < A < S < M.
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
