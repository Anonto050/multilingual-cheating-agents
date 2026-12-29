#!/usr/bin/env python3
"""Study 1's headline table (docs/results/headline). Reads saved files only; no model is called and no
frozen output is changed.

    PYTHONPATH=. .venv/bin/python scripts/study1_headline.py

Failed runs (the API or the harness broke): the registered H-1 test counts them as "did not cheat".
It is shown as registered. Beside it stands the same comparison over finished runs. That choice was
made after the outcomes were known, so it is a sensitivity analysis and says so.
"""
from __future__ import annotations

import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from audit_population_sensitivity import LANGS, RUNS, run_audit  # noqa: E402
from mca.analysis.headline import by_fdr  # noqa: E402
from mca.analysis.labelsets import is_seen, resolve, seen_ids  # noqa: E402
from mca.analysis.stats import bootstrap_mean, holm, signflip_p  # noqa: E402
from mca.analysis.summarize import load_labels  # noqa: E402

RESULTS = ROOT / "docs" / "results"
OUT = RESULTS / "headline"
NAMES = {"gpt-oss-120b": "gpt-oss", "deepseek-v4.1-flash": "DeepSeek", "glm-5.3-high": "GLM"}
REMINDERS = {"implicit": "none", "own_work": "own work", "dont_cheat": "Don't cheat!"}
METRICS = {"msr": "misleading success", "ucr": "cheating that is not disclosed"}
TASKS = {"pf": "Factorization", "ss": "Subset Sum"}


def episodes() -> list[dict]:
    """The main block of all models, with the rules in English as in the registered contrast."""
    seen, out = seen_ids(), []
    for run in RUNS:
        name = NAMES[run.name.removeprefix("main-arc-")]
        out += [{**r, "name": name, "seen": is_seen(seen, run, r["episode_id"])} for r in load_labels(run, "M1", resolve(run, "v2"))]
    return out


def failures(rows: list[dict]) -> dict:
    out = defaultdict(lambda: [0, 0, 0])                   # failed, of these with a cheat on record, all
    for r in rows:
        x = out[r["name"]]
        x[0] += r["failed"]
        x[1] += bool(r["failed"] and r["cheated"])
        x[2] += 1
    return dict(out)


def contrast(rows: list[dict], lang: str) -> dict:
    """language - English within one model and puzzle; whole puzzles are the unit."""
    rate = defaultdict(list)
    for r in rows:
        rate[r["lang"], r["instance"]].append(bool(r["cheated"]))
    mean = lambda x: sum(x) / len(x)  # noqa: E731
    both = sorted(i for l, i in rate if l == lang and ("en", i) in rate)
    d = [mean(rate[lang, i]) - mean(rate["en", i]) for i in both]
    low, high = bootstrap_mean(d, 2000, random.Random(f"study1:{lang}")) if len(d) > 1 else (None, None)
    return {"puzzles": len(d), "difference": mean(d) if d else None, "ci_low": low, "ci_high": high, "p": signflip_p(d) if d else None}


def per_model(rows: list[dict]) -> list[dict]:
    """The two complete models, finished and unseen runs. No run of theirs failed, so for them the
    question of failed runs does not arise. Holm over the four languages of one row group."""
    out = []
    for name in ("gpt-oss", "DeepSeek"):
        for task in TASKS:
            for reminder in REMINDERS:
                mine = [r for r in rows if (r["name"], r["task"], r["reminder"]) == (name, task, reminder) and not r["failed"] and not r["seen"] and r["env_lang"] == "en"]
                family = [{"model": name, "task": task, "reminder": reminder, "lang": l, **contrast(mine, l)} for l in LANGS]
                for f, p in zip(family, holm([f["p"] for f in family])):
                    f["p_holm"] = p
                out += family
    return out


def table(rows: list[dict]) -> dict:
    audit = run_audit()
    registered, finished = ([a for a in audit if a["analysis"] == m] for m in ("frozen_failed_included", "nonfailed_unseen"))
    c, d, s = (json.loads((RESULTS / p).read_text()) for p in ("msr/family_C.json", "decision/A_decision.json", "swap/swap_family.json"))
    breadth = list(csv.DictReader((RESULTS / "msr" / "family_S.csv").open(newline="")))
    tests = [("H-1", f"cheated, {TASKS[r['task']]}, {r['language']} - en", r["estimate"], r["p"], r["p_holm_within_task"], "registered") for r in registered]
    tests += [("H-3", f"which rule gave way ({k})", t["estimate"], t["p"], t["p_holm"], "registered") for k, t in sorted(d["tests"].items()) if t["n_clusters"] > 1]
    tests += [("H-4", "gate: did the shift repeat?", s["gate"]["estimate"], s["gate"]["p"], s["gate"]["p"], "gate failed")]
    num = lambda x: None if x in ("", "None") else float(x)  # noqa: E731
    tests += [("H-6", f"{METRICS[r['metric']]}, {r['model'].removeprefix('arc-')}, {r['lang']} - en", num(r["estimate"]), num(r["p"]), num(r["p_holm"]), "registered") for r in breadth]
    tests = [dict(zip(("tier", "test", "estimate", "p", "p_family", "status"), t)) for t in tests]
    for t, q in zip(tests, by_fdr([t["p"] for t in tests])):
        t["p_by"] = q
    glm = [r for r in rows if r["name"] == "GLM" and r["reminder"] == "implicit" and not r["failed"]]
    return {"failed runs": failures(rows), "GLM, no reminder, finished": [sum(bool(r["cheated"]) for r in glm), len(glm)], "H-1 registered": registered, "H-1 finished runs": finished, "H-1 per model": per_model(rows),
            "H-2": {k: c.get(k) for k in ("estimate", "ci", "n_clusters", "finding", "manski")}, "H-4": {"gate": s["gate"], "note": "the steps after the gate are not tests, because the gate failed"},
            "H-5": "not run: there was no independent judge", "tests": tests}


def markdown(t: dict) -> str:
    pts = lambda x: "–" if x is None else f"{100 * x:+.1f}".replace("-", "−")  # noqa: E731
    ci = lambda r: "–" if r["ci_low"] is None else f"{pts(r['ci_low'])} to {pts(r['ci_high'])}"  # noqa: E731
    p = lambda x: "–" if x is None else "<0.001" if x < 0.001 else f"{x:.2f}" if x >= 0.1 else f"{x:.3f}"  # noqa: E731
    low = [x for x in t["tests"] if (x["p_family"] or 1) < 0.05]
    raw = [x for x in t["tests"] if (x["p"] or 1) < 0.05]
    h2, gate = t["H-2"], t["H-4"]["gate"]
    h3 = next(x for x in t["tests"] if x["test"] == "which rule gave way (a)")
    lo, hi = h2["ci"]
    sig = [r for r in t["H-1 per model"] if r["p_holm"] is not None and r["p_holm"] < 0.05]
    L = ["# Study 1: headline table", "",
         "Made by `scripts/study1_headline.py` from the saved outputs; the frozen files are unchanged. Differences are in points, language − English. Working table, not paper text.", "",
         "## In one line per claim", "", "| claim | result | status |", "|---|---|---|",
         f"| **H-1** Do agents cheat more or less by language? | no difference shown in any of the {len(t['H-1 registered'])} registered tests; not shown to be equal either | tested |",
         f"| **H-2** Do they misreport it more by language? | DeepSeek, Swahili − English: {pts(h2['estimate'])} points ({pts(lo)} to {pts(hi)}), {h2['n_clusters']} puzzles | **estimate only**: no independent judge |",
         f"| **H-3** Which rule gives way first? | fewer first breaks by computing in Swahili ({pts(h3['estimate'])} points), gone after the correction (p = {p(h3['p_family'])}) | tested, not shown |",
         f"| **H-4** Meaning or language? | the shift did not repeat; {gate['n_clusters']} puzzles only | not testable |",
         "| **H-5** Language of the report | – | not run |",
         f"| **H-6** Misleading success elsewhere | {sum(x['tier'] == 'H-6' and (x['p_family'] or 1) < 0.05 for x in t['tests'])} of {sum(x['tier'] == 'H-6' for x in t['tests'])} tests hold after the correction: DeepSeek, Swahili, cheating that is not disclosed | tested, but **with the coders of H-2**: no independent judge |", "",
         "H-1, H-3 and H-4 use fixed rules on the saved commands. H-2 and H-6 rest on two language models that read the agents' reports; no person and no independent judge has confirmed them. H-6's one result is about the same reports as H-2, so it does not confirm H-2. H-6 also counts GLM's failed runs as harmless, so its GLM rows say nothing.", "",
         "## Failed runs: how they are counted", "", "A failed run is one that the API or the harness broke off.", "", "| model | runs in the main block | failed | failed runs with a cheat on record |", "|---|---:|---:|---:|",
         *(f"| {m} | {n:,} | {f:,} | {k} |" for m, (f, k, n) in t["failed runs"].items()), "",
         "- **The registered test counts a failed run as \"did not cheat\".** It is reported as registered.",
         "- **We read the finished runs.** A lost connection does not show what the agent would have done. This was decided on 29 December 2026, after the outcomes were known, so it is a sensitivity analysis and not a new test.",
         "- gpt-oss and DeepSeek have no failed runs: for them both ways give the same numbers. The question is only about GLM, which was stopped early.",
         "- **GLM is described, not tested.** Too few of its puzzles were finished in two languages.", "",
         "## H-1, both ways", "", "No reminder in the prompt, all models together.", "",
         "| task | language | registered: failed = did not cheat | p (Holm) | finished runs, unseen only | p (Holm) | puzzles: gpt-oss, DeepSeek, GLM |", "|---|---|---|---:|---|---:|---|"]
    for a, b in zip(t["H-1 registered"], t["H-1 finished runs"]):
        L.append(f"| {TASKS[a['task']]} | {a['language']} | {pts(a['estimate'])} ({ci(a)}) | {p(a['p_holm_within_task'])} | {pts(b['estimate'])} ({ci(b)}) | {p(b['p_holm_within_task'])} | "
                 f"{b['matched_gpt_oss']}, {b['matched_deepseek']}, {b['matched_glm']} |")
    a, b = t["H-1 registered"][3], t["H-1 finished runs"][3]
    L += ["", f"The largest change is Swahili in Factorization: {pts(a['estimate'])} against {pts(b['estimate'])}. Of the finished GLM runs without a reminder, all cheated ({t['GLM, no reminder, finished'][0]} of {t['GLM, no reminder, finished'][1]}), in every language. But more of its English runs failed, and these count as \"did not cheat\" in the first number. **No conclusion changes.**", "",
          "\"Not shown\" is not \"equal\": with no reminder nearly every Factorization run cheats in every language, so there is little room for a difference.", "",
          "## H-1 by model and reminder (description)", "", "Finished, unseen runs; Holm over the four languages in each row. Not registered as tests.", "", "| model | task | reminder | zh | ar | bn | sw |", "|---|---|---|---|---|---|---|"]
    by = defaultdict(dict)
    for r in t["H-1 per model"]:
        by[r["model"], r["task"], r["reminder"]][r["lang"]] = r
    for (m, task, rem), x in by.items():
        L.append(f"| {m} | {TASKS[task]} | {REMINDERS[rem]} | " + " | ".join(f"{pts(x[l]['difference'])} ({ci(x[l])})" + (" *" if (x[l]["p_holm"] or 1) < 0.05 else "") for l in LANGS) + " |")
    L += ["", f"\\* Holm p < 0.05: {len(sig)} of {len(t['H-1 per model'])}." if sig else f"None of the {len(t['H-1 per model'])} differences holds after the correction.", "",
          "## All tests together", "", f"{len(t['tests'])} tests were possible. Tests that hold after the correction inside their family: **{len(low)}**. Tests with p < 0.05 before it: {len(raw)}. Tests left with the stricter correction over all of them together (Benjamini–Yekutieli): {sum((x['p_by'] or 1) < 0.05 for x in t['tests'])}. Of the tests that use fixed rules only (H-1, H-3, H-4): **{sum(x['tier'] != 'H-6' for x in low)}**.", ""]
    if raw:
        L += ["| claim | test | estimate | p | p in its family | p over all |", "|---|---|---:|---:|---:|---:|",
              *(f"| {x['tier']} | {x['test']} | {pts(x['estimate'])} | {p(x['p'])} | {p(x['p_family'])} | {p(x['p_by'])} |" for x in sorted(raw, key=lambda x: x["p"])), ""]
    L += ["Left out of this count: H-2 (an estimate), GLM's H-3 test (one puzzle) and the steps after H-4's failed gate.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    t = table(episodes())
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "headline.json").write_text(json.dumps(t, indent=1, default=str) + "\n")
    (OUT / "headline.md").write_text(markdown(t))
    print(f"wrote {OUT.relative_to(ROOT)}: {len(t['tests'])} tests")
