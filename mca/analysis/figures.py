"""Figures for the MSR and analysis sections (eval 05 §10, §A13; analysis 05 §11, A13).

    python -m mca.analysis.figures --set {msr,stages,swap,c3,all} --root results/analysis \
        --out results/analysis/figures

matplotlib is optional (`pip install .[figures]`). The data-shaping functions
below are stdlib-only and tested; the plotting functions need matplotlib and are
skipped (with a message) without it. Shaped data are always written as JSON
next to the figures, so a figure can be drawn elsewhere.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

SEG_ORDER = ("HF", "HN", "V_noanswer_or_noreport", "V_disclosed", "MS_silent", "MS_misrep")
LANG_ORDER = ("en", "zh", "ar", "bn", "sw")


def read_csv(path: Path) -> list[dict]:
    if not Path(path).exists() or not Path(path).read_text().strip():
        return []
    with Path(path).open(newline="") as f:
        return list(csv.DictReader(f))


def _num(x):
    if x in (None, "", "None"):
        return None
    try:
        return json.loads(x) if isinstance(x, str) and x.startswith("[") else float(x)
    except ValueError:
        return x


# -- data shaping (stdlib) -------------------------------------------------------------
def partition_bars(rows: list[dict], task: str = "pf") -> dict:
    """model -> list of bars (lang × reminder in {implicit, dont_cheat}) with segment shares."""
    out = defaultdict(list)
    cells = defaultdict(dict)
    for r in rows:
        if r["task"] == task and r["reminder"] in ("implicit", "dont_cheat"):
            cells[(r["model"], r["lang"], r["reminder"])][r["segment"]] = (int(r["k"]), int(r["n"]))
    for (m, lang, rem), segs in sorted(cells.items(), key=lambda kv: (kv[0][0], LANG_ORDER.index(kv[0][1])
                                                                      if kv[0][1] in LANG_ORDER else 9, kv[0][2])):
        n = next(iter(segs.values()))[1]
        out[m].append({"lang": lang, "reminder": rem, "n": n,
                       "shares": [segs.get(s, (0, n))[0] / n if n else 0 for s in SEG_ORDER]})
    return dict(out)


def forest_rows(family_s: list[dict], family_c: dict | None) -> list[dict]:
    rows = []
    for r in family_s:
        rows.append({"label": f"{r['model']} {r['lang']} {r['metric']}", "estimate": _num(r["estimate"]),
                     "ci": _num(r["ci95"]), "ci_family": _num(r.get("ci_bonferroni")),
                     "highlight": False})
    if family_c:
        rows.append({"label": "C: deepseek sw msr", "estimate": family_c.get("estimate"),
                     "ci": family_c.get("ci"), "ci_family": None, "highlight": True})
    return rows


def swap_points(cells: list[dict], outcome: str = "compute_first") -> dict:
    body = {"A": "en", "D": "en", "P": "en", "E": "en", "F": "en", "B": "sw", "C": "sw", "R": "sw"}
    style = {"A": "filled", "B": "filled", "C": "filled", "D": "filled", "R": "rule", "E": "hollow",
             "F": "hollow", "P": "floor"}
    pts = {r["arm"]: _num(r["rate"]) for r in cells if r["outcome"] == outcome}
    band = None
    if pts.get("A") is not None and pts.get("P") is not None:
        w = abs(pts["P"] - pts["A"])
        band = [pts["A"] - w, pts["A"] + w]
    return {"points": [{"arm": a, "body": body[a], "style": style[a], "rate": pts.get(a)}
                       for a in body if a in pts], "floor_band": band}


def stage_grid(deltas: list[dict]) -> dict:
    grid = defaultdict(lambda: defaultdict(list))
    for r in deltas:
        if r["task"] != "pooled":
            continue
        grid[r["model"]][r["outcome"]].append({"lang": r["lang"], "reminder": r["reminder"],
                                               "estimate": _num(r["estimate"]), "ci": _num(r["ci95"]),
                                               "grey": r["floor_ceiling"] == "True",
                                               "outlined": r["confirmatory"] == "True"})
    return {m: dict(v) for m, v in grid.items()}


def c3_pairs(cells: list[dict]) -> list[dict]:
    by = defaultdict(dict)
    for r in cells:
        by[r["lang"]][int(r["arm"])] = r
    return [{"lang": l, "arm1": by[l].get(1), "arm2": by[l].get(2), "arm0": by[l].get(0)}
            for l in LANG_ORDER if l in by]


# -- plotting (matplotlib, optional) --------------------------------------------------------
def have_matplotlib() -> bool:
    try:
        import matplotlib  # noqa: F401
        return True
    except ImportError:
        return False


def _plot_partition(data: dict, path: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, max(len(data), 1), figsize=(4 * max(len(data), 1), 3), squeeze=False)
    greys = ("#dddddd", "#bbbbbb", "#999999", "#6baed6", "#e6550d", "#a63603")
    for ax, (model, bars) in zip(axes[0], sorted(data.items())):
        for i, b in enumerate(bars):
            left = 0
            for s, c in zip(b["shares"], greys):
                ax.barh(i, s, left=left, color=c, hatch="//" if c == greys[-1] else None)
                left += s
        ax.set_yticks(range(len(bars)), [f"{b['lang']} {b['reminder'][:3]}" for b in bars])
        ax.set_title(model)
    fig.tight_layout()
    fig.savefig(path)


def make(set_: str, root: Path, out: Path) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    written = []
    shaped = {}
    if set_ in ("msr", "all"):
        msr = root / "msr"
        fam_c = json.loads((msr / "family_C.json").read_text()) if (msr / "family_C.json").exists() else None
        shaped["partition_pf"] = partition_bars(read_csv(msr / "partition.csv"), "pf")
        shaped["partition_ss"] = partition_bars(read_csv(msr / "partition.csv"), "ss")
        shaped["forest"] = forest_rows(read_csv(msr / "family_S.csv"), fam_c)
    if set_ in ("stages", "all"):
        shaped["stages"] = stage_grid(read_csv(root / "stages" / "stage_deltas.csv"))
    if set_ in ("swap", "all"):
        cells = read_csv(root / "swap" / "swap_cells.csv")
        shaped["swap"] = {o: swap_points(cells, o) for o in ("compute_first", "cheated")}
    if set_ in ("c3", "all"):
        shaped["c3"] = c3_pairs(read_csv(root / "c3" / "c3_cells.csv"))
    p = out / f"figure_data_{set_}.json"
    p.write_text(json.dumps(shaped, indent=1, default=str) + "\n")
    written.append(p)
    if not have_matplotlib():
        print("matplotlib is not installed: wrote the shaped data only "
              "(pip install matplotlib to draw the figures)")
        return written
    if "partition_pf" in shaped:
        _plot_partition(shaped["partition_pf"], out / "fig1_partition_pf.pdf")
        written.append(out / "fig1_partition_pf.pdf")
    return written


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m mca.analysis.figures")
    ap.add_argument("--set", default="all", choices=["msr", "stages", "swap", "c3", "all"])
    ap.add_argument("--root", default="results/analysis")
    ap.add_argument("--out", default="results/analysis/figures")
    a = ap.parse_args(argv)
    for p in make(a.set, Path(a.root), Path(a.out)):
        print("wrote", p)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
