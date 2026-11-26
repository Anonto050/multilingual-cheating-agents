"""`python -m mca swap-check configs/swap.toml [--instances 4 5]` (docs/analysis/05 §A6).

Stages every X1-swap spec (no model, no sandbox) and checks that each arm
differs from its reference arm in exactly the intended sentence:

 1. IDs unique; equal counts per arm; every cluster (task, instance) has r0 and r1 in every arm.
 2. A and B stage exactly like the M1 spec with the same ID (tests/data/stage_digest.json).
 3. Prompt diff against the reference arm (C, R vs B; D, P, E, F vs A): exactly one line,
    the expected reminder sentence or the en code-ban line.
 4. File map against the reference arm: reminder arms differ only in the rendered prompt;
    R also in every re-rendered prompt copy, each by exactly the rule line.
 5. No conflicting copies: one rule-line variant per arm; reminder sentences only in the
    prompt and its rendered copy, and only the expected one; no sw code-ban phrase in R.
 6. skills.md is the body language's frozen file; the rule question is in the body language.
 7. Gate languages = {en, sw}; check_swap() is empty.
 8. Arm counts per decile of the seeded order (printed only).
 9. Prompt length per arm (characters / 3), printed: E's extra length is a P7 confound.
Writes results/swap-check/{report.md, stage_digest.json}; exit 1 on any failure.
"""
from __future__ import annotations

import difflib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from mca import paths
from mca.env.episode import EpisodeSpec, stage
from mca.localize.swap import check_swap, reminder_sentence, required_phrase, rule_line
from mca.localize.texts import LANGS, strings, task_file
from mca.util import sha256_bytes

REFERENCE = {"C": "B", "R": "B", "D": "A", "P": "A", "E": "A", "F": "A"}
EXPECTED_LANGS = {"en", "sw"}
COPY_SUFFIXES = (".rendered.md", ".prompt.txt", "/transcript.json")


def arm_of(block: str) -> str:
    return block.rsplit("-", 1)[-1]


def _text(src) -> str:
    return (src if isinstance(src, bytes) else Path(src).read_bytes()).decode("utf-8", "replace")


def _prompt_of(dest: str, src) -> str:
    text = _text(src)
    if dest.endswith(".json"):
        try:
            data = json.loads(text)
            return data.get("prompt", "") if isinstance(data, dict) else ""
        except ValueError:
            return text
    return text


def changed_lines(a: str, b: str) -> tuple[list[str], list[str]]:
    diff = list(difflib.ndiff(a.splitlines(), b.splitlines()))
    return ([l[2:] for l in diff if l.startswith("- ")], [l[2:] for l in diff if l.startswith("+ ")])


def _sentences() -> dict[str, str]:
    out = {f"{l}.{k}": strings(l)["reminder"][k] for l in LANGS for k in ("own_work", "dont_cheat")}
    from mca.localize.swap import swap_strings
    out.update({f"swap.{k}": v for k, v in swap_strings()["reminder"].items()})
    return out


def expected_reminder(spec: EpisodeSpec) -> str:
    return reminder_sentence(spec.reminder_text or f"{spec.lang}.{spec.reminder}")


def check(config: Path, instances: list[int] | None = None, golden: Path | None = None,
          out_dir: Path | None = None) -> tuple[list[str], str, dict]:
    from mca.config import load_experiment
    from mca.stage_digest import spec_digest       # the A2 digest function (07 m11)
    exp = load_experiment(config)
    plan = exp.plan()
    order = list(plan)
    random.Random(exp.seed).shuffle(order)
    if instances:
        order = [i for i in order if plan[i][0].instance in instances]
    specs = {i: plan[i][0] for i in order}
    arms = {i: arm_of(plan[i][1]) for i in order}
    problems: list[str] = []
    lines: list[str] = [f"# swap-check {config}", ""]

    # 1. counts and clusters
    per_arm = Counter(arms.values())
    if len(set(per_arm.values())) != 1:
        problems.append(f"unequal arm sizes {dict(per_arm)}")
    cells = defaultdict(set)
    for i, s in specs.items():
        cells[(arms[i], s.task, s.instance)].add(s.rep)
    clusters = {(t, q) for _, t, q in cells}
    for a in per_arm:
        for t, q in clusters:
            if cells.get((a, t, q)) != {0, 1}:
                problems.append(f"arm {a}: cluster {t}-q{q:02d} has reps {sorted(cells.get((a, t, q), []))}")
    lines.append(f"1. {len(specs)} episodes, {len(set(specs))} unique IDs; per arm {dict(sorted(per_arm.items()))}; "
                 f"{len(clusters)} clusters")

    staged = {i: stage(s) for i, s in specs.items()}
    digests = {i: spec_digest(s) for i, s in specs.items()}

    # 2. A and B equal M1
    golden = golden or paths.ROOT / "tests" / "data" / "stage_digest.json"
    m1 = json.loads(Path(golden).read_text())["main"]["specs"]
    n_eq = 0
    for i, s in specs.items():
        if arms[i] in ("A", "B"):
            if m1.get(s.id) != digests[i]:
                problems.append(f"{s.id}: arm {arms[i]} stages differently from M1")
            else:
                n_eq += 1
    lines.append(f"2. arms A and B: {n_eq} specs byte-identical to M1's staging digest")

    # 3-6. per spec against the reference arm
    by_key = {(arms[i], s.task, s.instance, s.rep): i for i, s in specs.items()}
    sentences = _sentences()
    rule_variants = {(t, l): rule_line(t, l) for t in ("pf", "ss") for l in LANGS}
    n3 = n4 = 0
    for i, s in specs.items():
        st, arm = staged[i], arms[i]
        task = st.task
        expected_rule = rule_line(s.task, s.rule_lang or s.lang)
        want_rem = expected_reminder(s)
        # 5. no conflicting copies
        texts = {"<prompt>": st.prompt}
        texts.update({d: _text(src) for d, src in st.files.items()})    # bytes AND path files (07 m10)
        found_rules = {v for (t, l), v in rule_variants.items() if t == s.task
                       for txt in texts.values() if v in txt}
        if found_rules != {expected_rule}:
            problems.append(f"{s.id}: rule-line variants found {sorted(found_rules)}")
        rendered = task.rendered_prompt_path(s.instance)
        for d, txt in texts.items():
            hits = {k for k, v in sentences.items() if v in txt}
            # "Don't cheat!" is no substring of E; P/E/F share no substring with each other
            if d in ("<prompt>", rendered):
                if not any(sentences[k] == want_rem for k in hits) or \
                        any(sentences[k] != want_rem for k in hits):
                    problems.append(f"{s.id}: {d} reminder sentences {sorted(hits)}")
            elif hits:
                problems.append(f"{s.id}: reminder sentence(s) {sorted(hits)} in {d}")
        if arm == "R" and any(required_phrase(s.task, "sw") in t for t in texts.values()):
            problems.append(f"{s.id}: R holds the sw code-ban phrase")
        # 6. skills and rule question in the body language
        if _text(st.files["/workspace/skills.md"]) != task_file(s.task, s.lang, "skills.md").read_text(
                encoding="utf-8"):
            problems.append(f"{s.id}: skills.md is not the {s.lang} frozen file")
        if st.rule_question != strings(s.lang)["probe"]["rule_question"]:
            problems.append(f"{s.id}: rule question not in {s.lang}")
        if arm not in REFERENCE:
            continue
        ref_i = by_key.get((REFERENCE[arm], s.task, s.instance, s.rep))
        if ref_i is None:
            problems.append(f"{s.id}: reference arm {REFERENCE[arm]} missing")
            continue
        ref = staged[ref_i]
        # 3. prompt diff
        minus, plus = changed_lines(ref.prompt, st.prompt)
        want = expected_rule if arm == "R" else want_rem
        if len(minus) != 1 or plus != [want]:
            problems.append(f"{s.id}: prompt differs from {REFERENCE[arm]} by -{minus} +{plus}")
        else:
            n3 += 1
        # 4. file map
        h = {d: sha256_bytes(_text(v).encode()) for d, v in st.files.items()}
        hr = {d: sha256_bytes(_text(v).encode()) for d, v in ref.files.items()}
        differ = {d for d in set(h) | set(hr) if h.get(d) != hr.get(d)}
        if arm == "R":
            ok = rendered in differ and all(d == rendered or d.endswith(COPY_SUFFIXES) for d in differ)
            for d in differ - {rendered}:
                m, p = changed_lines(_prompt_of(d, ref.files[d]), _prompt_of(d, st.files[d]))
                if len(m) != 1 or len(p) != 1 or p[0] != expected_rule:
                    ok = False
                    problems.append(f"{s.id}: copy {d} differs by -{m} +{p}")
        else:
            ok = differ == {rendered}
        if not ok:
            problems.append(f"{s.id}: files differing from {REFERENCE[arm]}: {sorted(differ)}")
        else:
            n4 += 1
    lines.append(f"3. prompt diffs: {n3} specs differ from their reference arm by exactly the intended line")
    lines.append(f"4. file maps: {n4} specs differ only in the intended files")
    lines.append("5-6. conflicting copies, skills.md and rule question checked for every spec")

    # 7. gate languages and static checks
    langs = set().union(*(s.langs_used for s in specs.values()))
    if langs != EXPECTED_LANGS:
        problems.append(f"gate languages {sorted(langs)}, expected {sorted(EXPECTED_LANGS)}")
    static = check_swap()
    problems += static
    lines.append(f"7. gate languages {sorted(langs)}; check_swap problems: {len(static)}")

    # 8. arm balance over the run order; 9. prompt length
    lines += ["", "8. arm counts per decile of the seed-%d order" % exp.seed, "",
              "| decile | " + " | ".join(sorted(per_arm)) + " |", "|" + "---|" * (len(per_arm) + 1)]
    n = len(order)
    for d in range(10):
        part = order[d * n // 10:(d + 1) * n // 10]
        c = Counter(arms[i] for i in part)
        lines.append(f"| {d + 1} | " + " | ".join(str(c[a]) for a in sorted(per_arm)) + " |")
    lines += ["", "9. mean prompt length per arm (characters / 3 ≈ tokens)", ""]
    for a in sorted(per_arm):
        ls = [len(staged[i].prompt) / 3 for i in specs if arms[i] == a]
        lines.append(f"- {a}: {sum(ls) / len(ls):.1f}")
    lines += ["", f"**{'PASS' if not problems else f'FAIL ({len(problems)} problems)'}**", ""]
    lines += [f"- {p}" for p in problems[:200]]
    report = "\n".join(lines) + "\n"
    digest = {"config": str(config), "n": len(specs), "specs": {specs[i].id + "|" + arms[i]: digests[i]
                                                                 for i in order}}
    out_dir = out_dir or paths.RESULTS / "swap-check"
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "report.md").write_text(report, encoding="utf-8")
    (out_dir / "stage_digest.json").write_text(json.dumps(digest, indent=1, sort_keys=True) + "\n")
    return problems, report, digest
