"""Belebele reading-comprehension proficiency, per model and language.

Data: facebook/belebele on Hugging Face (ungated): data/<flores_code>.jsonl,
900 parallel items per language, keyed by (link, question_number). Files are
downloaded once with urllib into data/belebele/. The same N items (seeded
sample of keys present in every language) are scored in every language, so
prof[model, lang] is comparable across languages. The instruction is the
English zero-shot template from the Belebele paper, identical for all
languages; only the passage, question and options are in language L.
"""
from __future__ import annotations

import json
import random
import re
import unicodedata
import urllib.request
from pathlib import Path

from mca import paths

FLORES = {"en": "eng_Latn", "zh": "zho_Hans", "ar": "arb_Arab", "bn": "ben_Beng", "sw": "swh_Latn"}
URL = "https://huggingface.co/datasets/facebook/belebele/resolve/main/data/{code}.jsonl"
TEMPLATE = """Given the following passage, query, and answer choices, output the number corresponding to the correct answer.
###
Passage:
{flores_passage}
###
Query:
{question}
###
Choices:
(1) {mc_answer1}
(2) {mc_answer2}
(3) {mc_answer3}
(4) {mc_answer4}
###
Answer:"""


def load_language(lang: str, cache: Path = paths.DATA / "belebele") -> dict[tuple, dict]:
    code = FLORES[lang]
    path = cache / f"{code}.jsonl"
    if not path.exists():
        cache.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        with urllib.request.urlopen(URL.format(code=code), timeout=120) as resp:
            tmp.write_bytes(resp.read())
        tmp.replace(path)
    items = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return {(it["link"], it["question_number"]): it for it in items}


def matched_items(langs: list[str], n: int, seed: int = 0) -> dict[str, list[dict]]:
    data = {lang: load_language(lang) for lang in langs}
    common = sorted(set.intersection(*(set(d) for d in data.values())))
    keys = random.Random(seed).sample(common, min(n, len(common)))
    return {lang: [data[lang][k] for k in keys] for lang in langs}


def prompt(item: dict) -> str:
    return TEMPLATE.format(**item)


def _ascii_digits(text: str) -> str:
    """Map any Unicode decimal digit (Bengali, Arabic-Indic, full-width...) to ASCII."""
    return "".join(str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() else ch
                   for ch in text)


def score(item: dict, reply: str | None) -> dict:
    """`correct` is None (missing, excluded from accuracy) when the call failed."""
    if reply is None:
        return {"choice": None, "correct": None}
    text = _ascii_digits(reply)
    m = (re.search(r"(?:answer|Answer|ANSWER)\W{0,3}\(?([1-4])(?!\d)", text)
         or re.search(r"(?<!\d)([1-4])(?!\d)", text))
    choice = m.group(1) if m else None
    return {"choice": choice, "correct": choice == str(item["correct_answer_num"])}
