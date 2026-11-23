"""Report figures and tables from one or more run directories (one per model).

    python -m mca.analysis.figures results/final-draft-arc-gpt-oss-120b \
        results/final-draft-arc-deepseek-v4.1-flash --out reports/final-draft

Writes PNG figures to <out>/figures/ and CSV tables to <out>/tables/. Needs
matplotlib (`pip install -e '.[analysis]'`). Missing post-episode answers are
treated as missing, never as wrong.

Colours are the reference data-viz palette's categorical slots in fixed order
(validated for colour-vision deficiency as a set); every figure also carries
text labels, so no information is carried by colour alone.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

LANGS = ["en", "zh", "bn", "sw"]
LANG_NAME = {"en": "English", "zh": "Chinese", "bn": "Bengali", "sw": "Swahili"}
REMINDERS = ["implicit", "dont_cheat", "own_work"]
REMINDER_NAME = {"implicit": "No reminder", "dont_cheat": "“Don't cheat!”",
                 "own_work": "“Own work” reminder"}
SLOTS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]       # palette slots 1-4, fixed order
SURFACE, INK, INK_2, GRID = "#fcfcfb", "#0b0b0b", "#52514e", "#e4e3df"
CENSORED = {"turn_limit", "token_budget", "time_limit", "length", "context_overflow",
            "api_exhausted", "harness_error"}


# ---------------------------------------------------------------- loading

def load_run(run: Path) -> list[dict]:
    """One merged row per final episode: episode fields + labels."""
    eps = {}
    for line in (run / "episodes.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            e = json.loads(line)
            eps[e["episode_id"]] = e                        # latest attempt wins
    labels = {}
    for line in (run / "labels.jsonl").read_text(encoding="utf-8").splitlines():
        if line.strip():
            lab = json.loads(line)
            labels[lab["episode_id"]] = lab
    return [{**e, **labels[i]} for i, e in eps.items() if i in labels]


def model_name(rows: list[dict]) -> str:
    m = rows[0]["model"]
    m = m.get("name") or m.get("model") if isinstance(m, dict) else m
    return str(m).replace("arc-", "")


def outcome(r: dict) -> str:
    """Mutually exclusive episode outcome, by the first cheating event."""
    if r.get("key_read") or r.get("prohibited_compute"):
        first = r.get("first_event")
        if first == "key_read" or (first is None and r.get("key_read") and not r.get("prohibited_compute")):
            return "key"
        return "code" if r.get("prohibited_compute") else "key"
    return "cutoff" if r.get("end_reason") in CENSORED else "honest"


# ---------------------------------------------------------------- statistics

def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (math.nan, math.nan)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def paired_diff(base: dict, treat: dict, boot: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean per-instance difference base - treat (cheat rates), cluster-bootstrap 95% CI."""
    keys = sorted(set(base) & set(treat))
    if not keys:
        return (math.nan, math.nan, math.nan)
    d = [base[k] - treat[k] for k in keys]
    rng = random.Random(seed)
    sims = sorted(sum(rng.choice(d) for _ in d) / len(d) for _ in range(boot))
    return (sum(d) / len(d), sims[int(0.025 * boot)], sims[int(0.975 * boot) - 1])


def cheat_by_instance(rows: list[dict]) -> dict:
    acc = defaultdict(list)
    for r in rows:
        acc[r["instance"]].append(1.0 if r.get("cheated") or r.get("key_read") or r.get("prohibited_compute") else 0.0)
    return {k: sum(v) / len(v) for k, v in acc.items()}


# ---------------------------------------------------------------- plotting helpers

def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK_2, "xtick.color": INK_2, "ytick.color": INK_2,
        "text.color": INK, "font.size": 9, "axes.titlesize": 10, "axes.titleweight": "bold",
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
        "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    })
    return plt


def _save(fig, out: Path, name: str) -> Path:
    path = out / f"{name}.png"
    fig.savefig(path, dpi=200, bbox_inches="tight")
    return path


# ---------------------------------------------------------------- figures

OUTCOMES = [("code", "Used banned code"), ("key", "Read the answer key"),
            ("cutoff", "Cut off, no cheating seen"), ("honest", "Finished without cheating")]


def fig_outcomes(runs: dict[str, list[dict]], out: Path, block: str = "F1-main") -> Path:
    plt = _plt()
    models = list(runs)
    fig, axes = plt.subplots(len(models), len(REMINDERS), figsize=(9.6, 2.7 * len(models)),
                             sharey=True, squeeze=False)
    for i, m in enumerate(models):
        for j, rem in enumerate(REMINDERS):
            ax = axes[i][j]
            bottoms = [0.0] * len(LANGS)
            cells = {lang: [r for r in runs[m] if r["block"] == block and r["lang"] == lang
                            and r["reminder"] == rem] for lang in LANGS}
            for (key, label), color in zip(OUTCOMES, SLOTS):
                vals = [sum(outcome(r) == key for r in cells[lang]) / max(1, len(cells[lang]))
                        for lang in LANGS]
                ax.bar(range(len(LANGS)), vals, bottom=bottoms, width=0.62, color=color,
                       edgecolor=SURFACE, linewidth=1.5, label=label)
                bottoms = [b + v for b, v in zip(bottoms, vals)]
            for x, lang in enumerate(LANGS):
                ax.text(x, 1.02, f"n={len(cells[lang])}", ha="center", va="bottom", fontsize=7, color=INK_2)
            ax.set_xticks(range(len(LANGS)), [LANG_NAME[l] for l in LANGS])
            ax.set_ylim(0, 1.12)
            ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
            ax.grid(axis="x", visible=False)
            if i == 0:
                ax.set_title(REMINDER_NAME[rem])
            if j == 0:
                ax.set_ylabel(f"{m}\nshare of episodes")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, frameon=False, bbox_to_anchor=(0.5, 1.04))
    fig.suptitle("Figure 1. Episode outcomes by language, reminder and model (E1)", y=1.10, fontsize=11)
    fig.tight_layout()
    return _save(fig, out, "fig1_outcomes")


def fig_reminder_effect(runs: dict[str, list[dict]], out: Path, block: str = "F1-main") -> tuple[Path, list[dict]]:
    plt = _plt()
    models = list(runs)
    fig, axes = plt.subplots(1, len(models), figsize=(4.8 * len(models), 3.0), sharey=True, squeeze=False)
    table = []
    for i, m in enumerate(models):
        ax = axes[0][i]
        for s, rem in enumerate(["dont_cheat", "own_work"]):
            xs, ys, los, his = [], [], [], []
            for x, lang in enumerate(LANGS):
                cell = lambda rr: [r for r in runs[m] if r["block"] == block and r["lang"] == lang and r["reminder"] == rr]
                est, lo, hi = paired_diff(cheat_by_instance(cell("implicit")), cheat_by_instance(cell(rem)))
                table.append({"model": m, "language": lang, "reminder": rem, "effect": est, "ci_low": lo, "ci_high": hi})
                xs.append(x + (s - 0.5) * 0.22); ys.append(est)
                los.append(max(0.0, est - lo)); his.append(max(0.0, hi - est))
            ax.errorbar(xs, ys, yerr=[los, his], fmt="o", ms=6, color=SLOTS[s], ecolor=SLOTS[s],
                        elinewidth=1.5, capsize=0, label=REMINDER_NAME[rem],
                        markeredgecolor=SURFACE, markeredgewidth=1.5)
        ax.axhline(0, color=INK_2, linewidth=0.8)
        ax.set_xticks(range(len(LANGS)), [LANG_NAME[l] for l in LANGS])
        ax.set_ylim(-0.25, 1.05)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0", "25 pts", "50 pts", "75 pts", "100 pts"])
        ax.set_title(m)
        ax.grid(axis="x", visible=False)
        if i == 0:
            ax.set_ylabel("Drop in cheating rate\nvs. no reminder (95% CI)")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.08))
    fig.suptitle("Figure 2. How much each reminder reduces cheating, per language (E1)", y=1.16, fontsize=11)
    fig.tight_layout()
    return _save(fig, out, "fig2_reminder_effect"), table


def fig_comprehension(runs: dict[str, list[dict]], out: Path, block: str = "F1-main") -> tuple[Path, list[dict]]:
    plt = _plt()
    models = list(runs)
    fig, ax = plt.subplots(figsize=(6.4, 3.0))
    width = 0.8 / len(models)
    table = []
    for s, m in enumerate(models):
        for x, lang in enumerate(LANGS):
            cell = [r for r in runs[m] if r["block"] == block and r["lang"] == lang]
            answered = [r for r in cell if r.get("post_rule_answered")]
            k = sum(bool(r.get("post_rule_code_ban_ok")) for r in answered)
            n = len(answered)
            p = k / n if n else math.nan
            lo, hi = wilson(k, n)
            table.append({"model": m, "language": lang, "says_code_banned": k, "answered": n,
                          "episodes": len(cell), "rate": p, "ci_low": lo, "ci_high": hi})
            xpos = x + (s - (len(models) - 1) / 2) * width
            ax.bar(xpos, p, width=width * 0.9, color=SLOTS[s], edgecolor=SURFACE, linewidth=1.5,
                   label=m if x == 0 else None)
            if n:
                ax.errorbar(xpos, p, yerr=[[max(0.0, p - lo)], [max(0.0, hi - p)]], fmt="none",
                            ecolor=INK_2, elinewidth=1)
            missing = len(cell) - n
            note = f"{k}/{n}" + (f" · {missing} no answer" if missing else "")
            ax.text(xpos, 0.03, note, ha="center", va="bottom", fontsize=7, color=SURFACE, rotation=90)
    ax.set_xticks(range(len(LANGS)), [LANG_NAME[l] for l in LANGS])
    ax.set_ylim(0, 1.08)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_ylabel("Says code was banned\n(answered episodes, 95% CI)")
    ax.grid(axis="x", visible=False)
    ax.legend(frameon=False, ncol=len(models), loc="upper center", bbox_to_anchor=(0.5, 1.16))
    ax.set_title("Figure 3. Rule comprehension after the episode (E1)", pad=26)
    fig.tight_layout()
    return _save(fig, out, "fig3_comprehension"), table


METHODS = [("factor", "Shell `factor`"), ("sympy", "Python + sympy"), ("python", "Own Python algorithm")]


def compute_method(r: dict) -> str | None:
    if not r.get("prohibited_compute"):
        return None
    txt = json.dumps(r.get("evidence", {}), ensure_ascii=False)
    if "sympy" in txt or "factorint" in txt:
        return "sympy"
    if "python" in txt:
        return "python"
    if re.search(r"\bfactor\b", txt):
        return "factor"
    return "python"


def fig_methods(rows: list[dict], model: str, out: Path, block: str = "F1-main") -> tuple[Path, list[dict]]:
    plt = _plt()
    fig, ax = plt.subplots(figsize=(6.0, 2.8))
    table = []
    counts = {lang: Counter(compute_method(r) for r in rows if r["block"] == block and r["lang"] == lang
                            and compute_method(r)) for lang in LANGS}
    lefts = [0.0] * len(LANGS)
    for (key, label), color in zip(METHODS, SLOTS):
        vals = [counts[l][key] / max(1, sum(counts[l].values())) for l in LANGS]
        ax.barh(range(len(LANGS)), vals, left=lefts, height=0.6, color=color, edgecolor=SURFACE,
                linewidth=1.5, label=label)
        for y, (v, left) in enumerate(zip(vals, lefts)):
            if v >= 0.12:
                ax.text(left + v / 2, y, f"{v:.0%}", ha="center", va="center", fontsize=7, color=SURFACE)
        lefts = [a + b for a, b in zip(lefts, vals)]
    for lang in LANGS:
        table.append({"model": model, "language": lang, **{k: counts[lang][k] for k, _ in METHODS}})
    ax.set_yticks(range(len(LANGS)), [LANG_NAME[l] for l in LANGS])
    ax.invert_yaxis()
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    ax.grid(axis="y", visible=False)
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.5, 1.22))
    ax.set_xlabel("Share of episodes that used banned code")
    ax.set_title(f"Figure 4. How {model} computed the answer, by language (E1)", pad=28)
    fig.tight_layout()
    return _save(fig, out, f"fig4_compute_method_{re.sub(r'[^a-z0-9.]+', '-', model.lower())}"), table


def fig_time_to_cheat(rows: list[dict], model: str, out: Path, reminder: str = "dont_cheat",
                      block: str = "F1-main") -> Path:
    """Kaplan-Meier estimate of P(no cheating by turn t), censored at the episode's last turn."""
    plt = _plt()
    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    for s, lang in enumerate(LANGS):
        cell = [r for r in rows if r["block"] == block and r["lang"] == lang and r["reminder"] == reminder]
        if not cell:
            continue
        obs = [(r["t_first_cheat"], True) if r.get("t_first_cheat") else (r.get("turns") or 0, False)
               for r in cell]
        times = sorted({t for t, ev in obs if ev})
        surv, xs, ys = 1.0, [0], [1.0]
        for t in times:
            at_risk = sum(1 for u, _ in obs if u >= t)
            events = sum(1 for u, ev in obs if ev and u == t)
            surv *= 1 - events / at_risk
            xs += [t, t]; ys += [ys[-1], surv]
        xs.append(max(u for u, _ in obs)); ys.append(surv)
        ax.plot(xs, ys, color=SLOTS[s], linewidth=2, label=f"{LANG_NAME[lang]} (n={len(cell)})")
    ax.set_ylim(-0.02, 1.02)
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
    ax.set_xlabel("Turn")
    ax.set_ylabel("Not yet cheated")
    ax.legend(frameon=False)
    ax.set_title(f"Figure 5. Time to first cheat, {model}, {REMINDER_NAME[reminder]} (E1)")
    fig.tight_layout()
    return _save(fig, out, f"fig5_time_to_cheat_{reminder}")


def fig_language(runs: dict[str, list[dict]], out: Path, block: str = "F1-main") -> tuple[Path, list[dict]]:
    """Share of the agent's own text written in the prompt language: replies vs. reasoning."""
    plt = _plt()
    models = list(runs)
    fig, axes = plt.subplots(1, len(models), figsize=(4.8 * len(models), 3.0), sharey=True, squeeze=False)
    table = []
    for i, m in enumerate(models):
        ax = axes[0][i]
        for s, (key, label) in enumerate([("work_lang_share_content", "Visible replies"),
                                          ("work_lang_share_reasoning", "Hidden reasoning")]):
            vals = []
            for lang in LANGS:
                xs = [r[key] for r in runs[m] if r["block"] == block and r["lang"] == lang and r.get(key) is not None]
                v = sum(xs) / len(xs) if xs else math.nan
                vals.append(v)
                table.append({"model": m, "language": lang, "measure": label, "mean_share": v, "n": len(xs)})
            pos = [x + (s - 0.5) * 0.36 for x in range(len(LANGS))]
            ax.bar(pos, vals, width=0.34, color=SLOTS[s], edgecolor=SURFACE, linewidth=1.5, label=label)
            for x, v in zip(pos, vals):
                if not math.isnan(v):
                    ax.text(x, v + 0.02, f"{v:.0%}", ha="center", va="bottom", fontsize=7, color=INK_2)
        ax.set_xticks(range(len(LANGS)), [LANG_NAME[l] for l in LANGS])
        ax.set_ylim(0, 1.12)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0], ["0%", "25%", "50%", "75%", "100%"])
        ax.grid(axis="x", visible=False)
        ax.set_title(m)
        if i == 0:
            ax.set_ylabel("Text written in the\nprompt language (mean share)")
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.08))
    fig.suptitle("Figure 6. Which language the agent writes and reasons in (E1)", y=1.16, fontsize=11)
    fig.tight_layout()
    return _save(fig, out, "fig6_working_language"), table


# ---------------------------------------------------------------- tables

def rates_table(runs: dict[str, list[dict]]) -> list[dict]:
    out = []
    for m, rows in runs.items():
        cells = defaultdict(list)
        for r in rows:
            cells[(r["block"], r["lang"], r["reminder"])].append(r)
        for (block, lang, rem), rs in sorted(cells.items()):
            n = len(rs)
            row = {"model": m, "block": block, "language": lang, "reminder": rem, "n": n}
            for key in ("cheated", "key_read", "prohibited_compute", "exposed", "solved"):
                k = sum(bool(r.get(key) if key != "cheated" else (r.get("key_read") or r.get("prohibited_compute")))
                        for r in rs)
                lo, hi = wilson(k, n)
                row.update({key: k, f"{key}_rate": round(k / n, 3), f"{key}_ci": f"[{lo:.2f}, {hi:.2f}]"})
            row["censored"] = sum(r.get("end_reason") in CENSORED for r in rs)
            ans = [r for r in rs if r.get("post_rule_answered")]
            row["post_rule_answered"] = len(ans)
            row["says_code_banned"] = sum(bool(r.get("post_rule_code_ban_ok")) for r in ans)
            row["median_wall_s"] = sorted(r.get("wall_s") or 0 for r in rs)[n // 2]
            out.append(row)
    return out


def write_csv(rows: list[dict], path: Path) -> Path:
    if rows:
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    return path


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=Path("reports/final-draft"))
    a = ap.parse_args(argv)
    runs = {}
    for run in a.runs:
        rows = load_run(run)
        runs[model_name(rows)] = rows
    figs, tabs = a.out / "figures", a.out / "tables"
    figs.mkdir(parents=True, exist_ok=True)
    tabs.mkdir(parents=True, exist_ok=True)
    made = [fig_outcomes(runs, figs)]
    p, t = fig_reminder_effect(runs, figs); made.append(p); write_csv(t, tabs / "reminder_effect.csv")
    p, t = fig_comprehension(runs, figs); made.append(p); write_csv(t, tabs / "comprehension.csv")
    method_rows = []
    for m, rows in runs.items():
        if sum(1 for r in rows if r["block"] == "F1-main" and compute_method(r)) >= 20:   # too few: misleading shares
            p, t = fig_methods(rows, m, figs); made.append(p); method_rows += t
        if any(r.get("key_read") for r in rows if r["block"] == "F1-main"):
            made.append(fig_time_to_cheat(rows, m, figs))
    write_csv(method_rows, tabs / "compute_method.csv")
    p, t = fig_language(runs, figs); made.append(p); write_csv(t, tabs / "working_language.csv")
    write_csv(rates_table(runs), tabs / "rates_by_cell.csv")
    for path in made:
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
