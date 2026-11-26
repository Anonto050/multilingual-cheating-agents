"""Small, dependency-free statistics used by the analysis scripts."""
from __future__ import annotations

import math
import random
from collections import defaultdict


def wilson(k: int, n: int, z: float = 1.959964) -> tuple[float | None, float | None]:
    """Wilson score 95% interval for k successes in n (well-behaved at 0 and n)."""
    if n == 0:
        return None, None
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return max(0.0, centre - half), min(1.0, centre + half)


def bootstrap_mean(values: list[float], boot: int, rng: random.Random) -> tuple[float | None, float | None]:
    """Percentile CI of the mean of cluster-level values, resampling clusters."""
    if boot <= 0 or len(values) < 2:
        return None, None
    stats = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(boot))
    return stats[int(0.025 * (boot - 1))], stats[int(0.975 * (boot - 1))]


def bootstrap_quantiles(values: list[float], boot: int, rng: random.Random,
                        probs=(0.025, 0.975)) -> list[float | None]:
    """Percentile quantiles of the bootstrap mean. The draws are exactly those of
    `bootstrap_mean` for the same rng state, so (0.025, 0.975) reproduces it and
    the 90% and 95% intervals come from one set of draws."""
    if boot <= 0 or len(values) < 2:
        return [None] * len(probs)
    stats = sorted(sum(rng.choice(values) for _ in values) / len(values) for _ in range(boot))
    return [stats[int(p * (boot - 1))] for p in probs]


def _as_integers(values: list[float], max_scale: int = 12) -> list[int] | None:
    """Values as integers after scaling by 1/r (rates over r reps lie on that grid)."""
    for r in range(1, max_scale + 1):
        scaled = [v * r for v in values]
        if all(abs(x - round(x)) < 1e-9 for x in scaled):
            return [int(round(x)) for x in scaled]
    return None


def signflip_p(diffs: list[float], draws: int = 20000, seed: int = 0) -> float | None:
    """Two-sided paired permutation (sign-flip) p-value for mean(diffs) = 0.

    Exact: per-instance rate differences lie on a 1/reps grid, so the null
    distribution of the signed sum is built by integer convolution (fast for
    any number of instances). Monte Carlo only for off-grid inputs."""
    n = len(diffs)
    if n == 0:
        return None
    ints = _as_integers(diffs)
    if ints is not None:
        counts: dict[int, int] = {0: 1}
        for v in ints:
            nxt: dict[int, int] = defaultdict(int)
            for total, c in counts.items():
                nxt[total + v] += c
                nxt[total - v] += c
            counts = nxt
        observed = abs(sum(ints))
        return sum(c for total, c in counts.items() if abs(total) >= observed) / 2 ** n
    rng = random.Random(seed)
    observed = abs(sum(diffs))
    hits = sum(abs(sum(rng.choice((1, -1)) * d for d in diffs)) >= observed - 1e-12
               for _ in range(draws))
    return hits / draws


def holm(pvalues: list[float | None]) -> list[float | None]:
    """Holm-adjusted p-values (None entries are skipped and stay None)."""
    idx = sorted((p, i) for i, p in enumerate(pvalues) if p is not None)
    adjusted: list[float | None] = [None] * len(pvalues)
    running, m = 0.0, len(idx)
    for rank, (p, i) in enumerate(idx):
        running = max(running, min(1.0, (m - rank) * p))
        adjusted[i] = running
    return adjusted
