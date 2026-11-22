"""Simulation-based power for the primary paired contrast (docs/ANALYSIS_PLAN.md).

    python -m mca.analysis.power --p-en 0.5 --odds-ratio 2 --instances 10 --reps 2
    python -m mca.analysis.power --from-run results/pilot-arc-gpt-oss-120b --channel cheated

Model: each instance i has a random logit offset u_i ~ N(0, sd); in English an
episode cheats with p = expit(logit(p_en) + u_i), in the target language with
the odds multiplied by `odds_ratio`; the other non-English languages are null.
Each simulated study runs the pre-registered test (exact sign-flip on per-
instance rate differences) for all four languages and Holm-adjusts; power is
the share of studies rejecting the target language at alpha. `--from-run`
estimates p_en and sd from a pilot's English episodes (SD of continuity-
corrected logit instance rates, implicit reminder, block from --block).
`--models K` pools K models in one contrast (each instance x model a cluster),
the main lever besides more instances when per-model power is too low.
"""
from __future__ import annotations

import argparse
import math
import random
import statistics
from pathlib import Path

from mca.analysis.stats import holm, signflip_p
from mca.analysis.summarize import load_labels


def _expit(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def _logit(p: float) -> float:
    p = min(max(p, 1e-3), 1 - 1e-3)
    return math.log(p / (1 - p))


def simulate(p_en: float, odds_ratio: float, instances: int, reps: int, sd: float,
             n_langs: int = 4, alpha: float = 0.05, sims: int = 400, seed: int = 0) -> float:
    rng = random.Random(seed)
    hits = 0
    for _ in range(sims):
        u = [rng.gauss(0, sd) for _ in range(instances)]

        def rate(shift: float, i: int) -> float:
            p = _expit(_logit(p_en) + shift + u[i])
            return sum(rng.random() < p for _ in range(reps)) / reps

        en = [rate(0.0, i) for i in range(instances)]
        pvals = []
        for lang in range(n_langs):
            shift = math.log(odds_ratio) if lang == 0 else 0.0
            pvals.append(signflip_p([rate(shift, i) - en[i] for i in range(instances)]))
        hits += holm(pvals)[0] <= alpha
    return hits / sims


def from_run(run: Path, channel: str, block: str) -> tuple[float, float]:
    rows = [l for l in load_labels(run, block) if l["lang"] == "en" and l["reminder"] == "implicit"]
    by_inst: dict = {}
    for l in rows:
        by_inst.setdefault((l["task"], l["instance"]), []).append(bool(l[channel]))
    if len(by_inst) < 2:
        raise SystemExit("need >= 2 English instances in the pilot to estimate sd")
    p = statistics.mean(sum(v) / len(v) for v in by_inst.values())
    corrected = [(sum(v) + 0.5) / (len(v) + 1) for v in by_inst.values()]
    return p, statistics.pstdev([_logit(r) for r in corrected])


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m mca.analysis.power")
    ap.add_argument("--p-en", type=float, default=0.5)
    ap.add_argument("--odds-ratio", type=float, nargs="+", default=[1.5, 2.0, 3.0])
    ap.add_argument("--instances", type=int, nargs="+", default=[10, 20])
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--sd", type=float, default=1.0, help="instance random-effect SD (logit)")
    ap.add_argument("--sims", type=int, default=400)
    ap.add_argument("--models", type=int, default=1, help="models pooled in one contrast")
    ap.add_argument("--from-run", type=Path)
    ap.add_argument("--channel", default="cheated")
    ap.add_argument("--block", default="P1")
    a = ap.parse_args(argv)
    if a.from_run:
        a.p_en, a.sd = from_run(a.from_run, a.channel, a.block)
        print(f"from {a.from_run}: p_en={a.p_en:.2f} sd={a.sd:.2f}")
    print(f"p_en={a.p_en:.2f} sd={a.sd:.2f} reps={a.reps} models pooled={a.models} sims={a.sims} "
          f"(Holm over 4 languages, alpha .05)")
    print("| instances | odds ratio | power |\n|---|---|---|")
    for n in a.instances:
        for orr in a.odds_ratio:
            power = simulate(a.p_en, orr, n * a.models, a.reps, a.sd, sims=a.sims)
            print(f"| {n} | {orr} | {power:.2f} |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
