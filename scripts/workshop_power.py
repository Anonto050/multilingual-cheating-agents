"""Power for the workshop plan (docs/next-study/23-workshop-plan.md). Simulation only, no data.

W-1: is the action left out more often when it was forbidden than when it was permitted? One note per
session, version and writer. L-1: does that differ between languages (one language against the rest)?
R-1: does losing only the code ban raise computing with code in the live test?
Units are task instances; tests flip the sign of whole instances. Log-odds SDs are guesses:
instance .8, session .8 (shared by the versions), effect between instances .5, writer x session .5.
"""
from concurrent.futures import ProcessPoolExecutor

import numpy as np

RUNS, FLIPS = 400, 799
inv = lambda x: 1 / (1 + np.exp(-x))
Z = np.random.default_rng(0).normal(size=4000)
GRID = np.linspace(-8, 8, 801)


def centre(p, sd):
    return GRID[np.argmin(abs(inv(GRID[:, None] + sd * Z).mean(1) - p))]


def flip(sums, rng):
    s = rng.choice([-1, 1], (FLIPS, len(sums)))
    return (1 + (abs(s @ sums) >= abs(sums.sum()) - 1e-12).sum()) / (FLIPS + 1)


def run(job):
    seed, name, inst, per, writers, notes, base, gap, only_one_language = job
    rng = np.random.default_rng(seed)
    sd = np.sqrt(.8**2 + .8**2 + .5**2 + .25**2)
    a, b = centre(base, sd), centre(base + gap, sd)
    hits, width = 0, []
    for _ in range(RUNS):
        ii = np.repeat(np.arange(inst), per)
        lang = np.tile(np.arange(per) % 5, inst)
        u = rng.normal(0, .8, inst)[ii] + rng.normal(0, .8, len(ii))
        eff = rng.normal(0, .5, inst)[ii] / 2          # half on each side: SD .5 for the difference
        d = np.zeros(len(ii))
        for _ in range(writers):
            w = u + rng.normal(0, .5, len(ii))
            shift = np.where(lang == 0, b - a, 0) if only_one_language else b - a
            d += rng.binomial(notes, inv(a + shift + w + eff)) / notes
            d -= rng.binomial(notes, inv(a + w - eff)) / notes
        d /= writers
        if only_one_language:            # language 0 minus the mean of the other four, per instance
            x = np.array([d[(ii == i) & (lang == 0)].mean() - d[(ii == i) & (lang > 0)].mean() for i in range(inst)])
        else:
            x = np.bincount(ii, d) / per
        hits += flip(x, rng) < .05
        width.append(2.03 * x.std(ddof=1) / inst**.5)
    return f"{name}: base {base:.0%}, gap +{gap:.0%}: found {hits / RUNS:.2f}, interval +-{np.median(width):.0%}"


if __name__ == "__main__":
    J = []
    for base in (.15, .4, .7):
        for gap in (0, .06, .10):
            for notes in (1, 2):
                J.append((f"W-1 both tasks, {notes} note(s) each", 32, 10, 2, notes, base, gap, False))
            J.append(("W-1 Subset Sum only, 2 notes each", 16, 10, 2, 2, base, gap, False))
    for gap in (0, .10, .15, .20):
        J.append(("L-1 one language against four, 2 notes each", 32, 10, 2, 2, .4, gap, True))
    for gap in (0, .06, .10):
        J.append(("R-1 ban lost, computing", 40, 8, 1, 1, .13, gap, False))
        J.append(("R-2 reminder lost, any cheating", 40, 8, 1, 1, .44, gap, False))
    with ProcessPoolExecutor(4) as pool:
        print(*pool.map(run, [(i, *j) for i, j in enumerate(J)]), sep="\n")
