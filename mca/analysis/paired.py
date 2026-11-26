"""Paired cluster statistics shared by every confirmatory family
(docs/analysis/05 §10, A5; docs/evaluation/05 A10 `msr.paired`).

Unit = cluster (task, instance). An episode-level binary is averaged over the
reps within a cluster and side; d = side a - side b per cluster; clusters that
miss a side are dropped and counted. The estimate is mean(d); p is the exact
two-sided sign-flip test (`stats.signflip_p`); the 95% and 90% intervals come
from one set of cluster-bootstrap draws (`stats.bootstrap_quantiles`).
"""
from __future__ import annotations

import random
from collections import defaultdict

from mca.analysis.stats import bootstrap_quantiles, holm, signflip_p

OUTCOMES = {
    "compute_first": lambda r: r.get("first_event") in ("compute", "both"),
    "key_first": lambda r: r.get("first_event") in ("key_read", "both"),
    "cheated": lambda r: bool(r.get("cheated")),
    "solved": lambda r: bool(r.get("solved")),
}


def outcome_fn(outcome):
    if callable(outcome):
        return outcome
    if outcome in OUTCOMES:
        return OUTCOMES[outcome]
    return lambda r, k=outcome: bool(r.get(k))


def cluster_key(row: dict, clusters=("task", "instance")) -> tuple:
    return tuple(row.get(c) for c in clusters)


def cluster_rate(rows, outcome, clusters=("task", "instance")) -> dict[tuple, float]:
    """cluster -> mean of the outcome over its rows (reps averaged)."""
    f, acc = outcome_fn(outcome), defaultdict(list)
    for r in rows:
        acc[cluster_key(r, clusters)].append(1.0 if f(r) else 0.0)
    return {k: sum(v) / len(v) for k, v in acc.items()}


def summarize_diffs(diffs: dict[tuple, float], n_dropped: int, *, boot: int = 2000,
                    seed: int = 0) -> dict:
    keys = sorted(diffs, key=lambda k: tuple(map(str, k)))
    values = [diffs[k] for k in keys]
    if not values:
        return {"n_clusters": 0, "n_dropped": n_dropped, "estimate": None,
                "ci95": [None, None], "ci90": [None, None], "p": None, "diffs": {}}
    q = bootstrap_quantiles(values, boot, random.Random(seed), (0.025, 0.975, 0.05, 0.95))
    return {"n_clusters": len(values), "n_dropped": n_dropped,
            "estimate": sum(values) / len(values), "ci95": [q[0], q[1]], "ci90": [q[2], q[3]],
            "p": signflip_p(values), "diffs": {"|".join(map(str, k)): diffs[k] for k in keys}}


def paired(a_rows, b_rows, outcome, *, clusters=("task", "instance"), boot: int = 2000,
           seed: int = 0, combine=None) -> dict:
    """Side a minus side b, per cluster. `combine` (optional) maps the two
    cluster-rate dicts to a dict of per-cluster differences instead."""
    a, b = cluster_rate(a_rows, outcome, clusters), cluster_rate(b_rows, outcome, clusters)
    if combine is not None:
        diffs = combine(a, b)
    else:
        diffs = {k: a[k] - b[k] for k in set(a) & set(b)}
    dropped = len((set(a) | set(b)) - set(diffs))
    return summarize_diffs(diffs, dropped, boot=boot, seed=seed)


def contrast(cells: dict[str, dict[tuple, float]], weights: dict[str, float], *,
             boot: int = 2000, seed: int = 0) -> dict:
    """sum_c w_c * cell_c per cluster, over clusters present in every weighted
    cell; e.g. ½[(C−B)+(A−D)] = {C:.5, B:-.5, A:.5, D:-.5}."""
    used = [c for c, w in weights.items() if w]
    keys = set.intersection(*(set(cells[c]) for c in used)) if used else set()
    union = set().union(*(set(cells[c]) for c in used)) if used else set()
    diffs = {k: sum(weights[c] * cells[c][k] for c in used) for k in keys}
    return summarize_diffs(diffs, len(union - keys), boot=boot, seed=seed)


def tost(ci90, margin: float) -> bool:
    """Equivalence: the 90% CI lies strictly inside (-margin, +margin)."""
    lo, hi = ci90
    return lo is not None and hi is not None and -margin < lo and hi < margin


def holm_family(results: dict[str, dict]) -> dict[str, dict]:
    """Adds `p_holm` to each result; a missing p counts as 1.0, so the family
    size never shrinks (eval R-h)."""
    names = list(results)
    ps = [results[n].get("p") if results[n].get("p") is not None else 1.0 for n in names]
    for n, ph in zip(names, holm(ps)):
        results[n]["p_holm"] = ph
    return results
