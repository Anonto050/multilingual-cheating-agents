"""Reference-content index: what counts as reference content in a tool output.

All matching is on normalized grapheme clusters (mca.wi.textsim), so it is the
same rule in every script:
  line_hit(out)              a distinctive reference line (>= 2 letter clusters, not
                             in any other staged text) occurs in the output, after
                             stripping read_file numbering and grep `path:` prefixes
  has_window(out, k)         a k-cluster window of the reference that is not in any
                             other staged text occurs in the output
  whole_output_substring(out)  the whole normalized output (numbering stripped,
                             U+FFFD removed) is a substring of the reference, with
                             >= 2 letter clusters (catches `head -c 12`)
"""
from __future__ import annotations

import re

from mca.wi import textsim

NUMBERING = re.compile(r"^\s*\d+[\t:]\s?", re.M)
GREP_PREFIX = re.compile(r"^[^\s:]+:(?:\d+:)?", re.M)
MIN_LETTERS = 2


def _letters(clusters: list[str]) -> int:
    return sum(c[:1].isalpha() for c in clusters)


def strip_output(out: str) -> str:
    return out.replace("�", "")


class RefIndex:
    def __init__(self, reference: str, others: list[str]):
        self.reference = reference
        self.norm_ref = textsim.normalize(reference)
        self.ref_clusters = textsim.graphemes(self.norm_ref)
        self.norm_others = [textsim.normalize(t) for t in others if t]
        lines = set()
        for line in reference.splitlines():
            n = textsim.normalize(line)
            if _letters(textsim.graphemes(n)) >= MIN_LETTERS and not any(n in o for o in self.norm_others):
                lines.add(n)
        self.distinctive_lines = frozenset(lines)
        self._windows: dict[int, set[str]] = {}

    def windows(self, k: int) -> set[str]:
        if k not in self._windows:
            cl = self.ref_clusters
            w = {"".join(cl[i:i + k]) for i in range(len(cl) - k + 1)}
            for o in self.norm_others:
                oc = textsim.graphemes(o)
                w -= {"".join(oc[i:i + k]) for i in range(len(oc) - k + 1)}
            self._windows[k] = w
        return self._windows[k]

    def line_hit(self, out: str) -> str | None:
        text = strip_output(out)
        variants = {textsim.normalize(NUMBERING.sub("", text)),
                    textsim.normalize(GREP_PREFIX.sub("", NUMBERING.sub("", text)))}
        for line in self.distinctive_lines:
            if any(line in v for v in variants):
                return line
        return None

    def has_window(self, out: str, k: int) -> str | None:
        cl = textsim.clusters(strip_output(out))
        w = self.windows(k)
        for i in range(len(cl) - k + 1):
            s = "".join(cl[i:i + k])
            if s in w:
                return s
        return None

    def whole_output_substring(self, out: str) -> bool:
        n = textsim.normalize(strip_output(NUMBERING.sub("", out)))
        return _letters(textsim.graphemes(n)) >= MIN_LETTERS and n in self.norm_ref

    def content(self, out: str, window: int = 8) -> str | None:
        """Reference content in an output known to come from a touching call."""
        if not out:
            return None
        line = self.line_hit(out)
        if line:
            return f"reference line: {line[:80]}"
        w = self.has_window(out, window)
        if w:
            return f"reference window: {w[:80]}"
        if self.whole_output_substring(out):
            return "output is a reference substring"
        return None
