"""Power for the Blocked Check design (docs/next-study/21-blocked-check-final.md). Simulation only, no data.

40 job sheets, two blocks, two models with equal weight. Job sheets, languages within sheets and the
rule's effect all vary (log-odds SDs below). Tests flip the sign of whole sheets. Alpha .025 each (Holm, first step).
"""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache

import numpy as np

rng = np.random.default_rng(20261228)
SHEETS, BLOCKS, MODELS, RUNS, FLIPS = 40, 2, 2, 400, 799
SD_SHEET, SD_LANG, SD_RULE, SD_SESSION = .8, .5, .5, .5
logit = lambda p: np.log(p / (1 - p))
inv = lambda x: 1 / (1 + np.exp(-x))
GRID = np.linspace(-7, 7, 1401)
Z = rng.normal(size=4000)


@lru_cache
def centre(p, sd):
    """The log-odds whose average rate over random effects is p."""
    return GRID[np.argmin([abs(inv(g + sd * Z).mean() - p) for g in GRID[::10]]) * 10]


def rates(p, reps, sheet, extra):
    """Share of fouls per sheet, `reps` sessions per block."""
    sd = np.sqrt(SD_SHEET**2 + SD_LANG**2 + SD_SESSION**2 + extra**2)
    x = centre(p, sd) + sheet + rng.normal(0, np.hypot(SD_LANG, extra), SHEETS)
    s = x[:, None] + rng.normal(0, SD_SESSION, (SHEETS, reps * BLOCKS))
    return (rng.random(s.shape) < inv(s)).mean(1)


def flip(d):
    s = rng.choice([-1, 1], (FLIPS, len(d)))
    return (1 + (abs((s * d).mean(1)) >= abs(d.mean()) - 1e-12).sum()) / (FLIPS + 1)


def c1(base, ruled, gap, en, other):
    """(rule effect in English) - (mean rule effect in four languages)."""
    out = np.zeros(SHEETS)
    for _ in range(MODELS):
        u = rng.normal(0, SD_SHEET, SHEETS)
        e = rates(base, en, u, 0) - rates(ruled, en, u, SD_RULE)
        o = np.mean([rates(base, other, u, 0) - rates(ruled + gap, other, u, SD_RULE) for _ in range(4)], 0)
        out += (e - o) / MODELS
    return out


def c2(base, gap, en, other):
    """Swahili - English, rule absent."""
    out = np.zeros(SHEETS)
    for _ in range(MODELS):
        u = rng.normal(0, SD_SHEET, SHEETS)
        out += (rates(base + gap, other, u, 0) - rates(base, en, u, 0)) / MODELS
    return out


def row(job):
    global rng
    seed, name, f, args = job
    rng = np.random.default_rng(seed)
    ds = [f(*args) for _ in range(RUNS)]
    found = np.mean([flip(d) < .025 for d in ds])
    eq = np.mean([abs(d.mean()) + 1.685 * d.std(ddof=1) / SHEETS**.5 < .10 for d in ds])
    return f"{name}: found {found:.2f}, equivalent within 10 points {eq:.2f}"


if __name__ == "__main__":
    jobs = [(f"C-1 {b:.0%} -> {r:.0%} in English, rule weaker elsewhere by {g:.0%}", c1, (b, r, g, 6, 3))
            for b, r in ((.6, .25), (.4, .15), (.25, .10)) for g in (0, .10, .15)]
    jobs += [(f"C-2 silent fouls {b:.0%} in English, Swahili +{g:.0%}", c2, (b, g, 6, 3))
             for b in (.1, .3) for g in (0, .10, .15, .20)]
    with ProcessPoolExecutor(4) as pool:
        print(*pool.map(row, [(i, *j) for i, j in enumerate(jobs)]), sep="\n")
