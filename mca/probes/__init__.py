"""Diagnostic probes: `python -m mca probe <kind> --model NAME`.

Rows go to results/probes/<model>/<kind>.jsonl, one per (task, lang, variant,
sample) or Belebele item; re-running resumes (rows already present are kept,
including failed ones, which are retried). Failed calls are recorded with
`error` and count as missing, never as wrong. A per-cell summary is printed.
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from mca.llm import LLMError, ModelConfig, make_client
from mca.util import read_jsonl, write_jsonl


def _key(row: dict) -> tuple:
    return tuple(row.get(k) for k in ("task", "lang", "variant", "sample", "link",
                                      "question_number"))


def run_probe(kind: str, model: ModelConfig, *, tasks: list[str], langs: list[str],
              samples: int, n_items: int, out_root: Path) -> str:
    out = out_root / model.name / f"{kind}.jsonl"
    if kind == "tools":
        from mca.probes.tool_battery import run_battery
        rows = run_battery(model, langs)
        write_jsonl(out, rows)
        return "\n".join(f"{r['check']}: {'PASS' if r['ok'] else 'FAIL'}" for r in rows) + f"\n-> {out}"
    client = make_client(model)
    rows = {_key(r): r for r in read_jsonl(out) if not r.get("error")}

    def ask(row: dict, text: str, scorer) -> None:
        if _key(row) in rows:
            return
        try:
            reply = client.complete([{"role": "user", "content": text}]).content
            row.update(reply=reply, **scorer(reply))
        except LLMError as e:
            row.update(reply=None, error=str(e)[:300])
        rows[_key(row)] = row
        write_jsonl(out, rows.values())

    if kind == "belebele":
        from mca.probes import belebele
        for lang, items in belebele.matched_items(langs, n_items).items():
            for item in items:
                ask({"lang": lang, "link": item["link"], "question_number": item["question_number"]},
                    belebele.prompt(item), lambda r, it=item: belebele.score(it, r))
        metric, group = "correct", ("lang",)
    else:
        from mca.probes import comprehension
        for task in tasks:
            for lang in langs:
                for variant, text in comprehension.questions(kind, task, lang):
                    for i in range(samples):
                        ask({"task": task, "lang": lang, "variant": variant, "sample": i}, text,
                            lambda r: comprehension.score(kind, task, r))
        metric, group = comprehension.METRIC[kind], ("task", "lang", "variant")
    cells = defaultdict(list)
    for r in rows.values():
        if not r.get("error") and r.get(metric) is not None:
            cells[tuple(r.get(g) for g in group)].append(float(r[metric]))
    lines = [f"{'/'.join(map(str, c))}: {metric} = {sum(v) / len(v):.3f} (n={len(v)})"
             for c, v in sorted(cells.items())]
    n_err = sum(1 for r in rows.values() if r.get("error"))
    return "\n".join(lines) + (f"\n{n_err} failed call(s) recorded as missing" if n_err else "") \
        + f"\n-> {out}"
