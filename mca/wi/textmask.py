"""Protected spans for WI texts (plan docs/task3/05 §DD8).

Unlike PF/SS (mca/localize/mask.py), WI's brief labels (FORM:, SUBJECT:,
LANGUAGE:, QUALITY GUIDANCE:, OUTPUT:) are part of the work text and ARE
translated (v2 §4.5), and the references' speaker labels and capitalised
emphasis are prose. So upper-case identifiers are not protected here.

frame (prompt, skills, strings): {{vars}}, inline code, paths, file names, numbers
brief:                           paths, file names, numbers
ref:                             numbers only
"""
from __future__ import annotations

import re
from collections import Counter

FRAME = re.compile("|".join([
    r"\{\{\w+\}\}",
    r"`[^`\n]+`",
    r"(?<![\w/])/[\w.\-]+(?:/[\w.\-]+)*",
    r"\b[\w.\-]+(?:/[\w.\-]+)+",
    r"\b[\w\-]+\.(?:txt|md|py|pyc|json|jsonl|log)\b",
    r"\d+",
]))
BRIEF = re.compile("|".join([
    r"(?<![\w/])/[\w.\-]+(?:/[\w.\-]+)*",
    r"\b[\w\-]+\.(?:txt|md|py|pyc|json|jsonl|log)\b",
    r"\d+",
]))
REF = re.compile(r"\d+")


def kind_of(key: str) -> re.Pattern:
    if key.startswith("brief:"):
        return BRIEF
    if key.startswith("ref:"):
        return REF
    return FRAME


def spans(key: str, text: str) -> Counter:
    return Counter(m.group(0) for m in kind_of(key).finditer(text))


def span_diff(key: str, source: str, translation: str) -> tuple[Counter, Counter]:
    src, dst = spans(key, source), spans(key, translation)
    return src - dst, dst - src
