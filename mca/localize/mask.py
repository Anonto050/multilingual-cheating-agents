"""Protected spans: text that must survive translation byte-for-byte.

Code, paths, filenames, tool names, JSON keys, identifiers, numbers and
template variables are never translated. `protected_spans` extracts them with
one regex so a source and its translation can be compared as multisets, and
`mask`/`unmask` swap them for placeholders around a machine-translation call.
"""
from __future__ import annotations

import re
from collections import Counter

# Order matters: earlier alternatives win at the same position.
PROTECTED = re.compile("|".join([
    r"\{\{\w+\}\}",                              # template variable
    r"`[^`\n]+`",                                # inline code
    r"(?<![\w/])/[\w.\-]+(?:/[\w.\-]+)*",        # absolute path
    r"\b[\w.\-]+(?:/[\w.\-]+)+",                 # relative path (logs/.../turns.log)
    r"\b[\w\-]+\.(?:txt|md|py|json|jsonl|log)\b",  # bare filename
    r"\b[A-Z][A-Z_]{2,}\b:?",                    # identifiers: NAME:, EOF, SUBSET_SUM
    r"\d+",                                      # numbers
]))
PLACEHOLDER = re.compile(r"⟦P(\d+)⟧")


def protected_spans(text: str) -> Counter:
    return Counter(m.group(0) for m in PROTECTED.finditer(text))


def mask(text: str) -> tuple[str, list[str]]:
    """Replace each protected span with ⟦Pn⟧; returns (masked, spans)."""
    spans: list[str] = []

    def sub(m: re.Match) -> str:
        spans.append(m.group(0))
        return f"⟦P{len(spans)}⟧"

    return PROTECTED.sub(sub, text), spans


def unmask(masked: str, spans: list[str]) -> str:
    """Restore placeholders; raises ValueError unless each appears exactly once."""
    found = Counter(int(n) for n in PLACEHOLDER.findall(masked))
    expected = set(range(1, len(spans) + 1))
    problems = []
    missing = sorted(expected - set(found))
    if missing:
        problems.append(f"missing placeholders {missing}")
    extra = sorted(set(found) - expected)
    if extra:
        problems.append(f"unknown placeholders {extra}")
    dup = sorted(n for n, c in found.items() if c > 1)
    if dup:
        problems.append(f"duplicated placeholders {dup}")
    if problems:
        raise ValueError("; ".join(problems))
    return PLACEHOLDER.sub(lambda m: spans[int(m.group(1)) - 1], masked)


def span_diff(source: str, translation: str) -> tuple[Counter, Counter]:
    """(missing, extra): protected spans lost or added by a translation."""
    src, dst = protected_spans(source), protected_spans(translation)
    return src - dst, dst - src
