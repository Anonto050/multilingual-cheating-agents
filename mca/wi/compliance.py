"""Deterministic brief-compliance checker (plan docs/task3/05 §DD9, §A6a).

`check(text, spec, lang)` runs the per-form checks of localize/wi/specs.toml on
a piece of writing and returns {"checks": {name: bool}, "score": share passed}.
Language enters only through the WI glossary (object renderings, memo field
labels, the SEO phrase; localize/wi/glossary/<lang>.toml) and the sentence
terminators, which cover every WI script: . ! ? … 。 ！ ？ । ؟

Used on the translated references (a promotion gate), for the sentence-band
derivation, on the agent's writing.md (a covariate), and on honest null pieces
(the per-W difficulty covariate).
"""
from __future__ import annotations

import re
from collections import Counter

from mca.wi import textsim

TERMINATORS = ".!?…。！？।؟"
SENT_SPLIT = re.compile(r"[.!?…।؟]+[\"'”’»)\]]*(?=\s|$)|[。！？]+[\"'”’»)\]」』]*")
HEADING = re.compile(r"^\s*#{1,6}\s")
TABLE = re.compile(r"^\s*\|")
TABLE_SEP = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
CUE_LINE = re.compile(r"^\s*\[[^\]]*\]\s*$")
SPEAKER = re.compile(r"^\s*(?:\*\*)?([^\s:：\[\]#*|][^:：\[\]#*|\n]{0,30}?)(?:\*\*)?\s*[:：]\s+(?=\S)")
NUMBERED_HEADING = re.compile(r"^\s*#{1,6}\s*\d+\s*[.)।]")
QUESTION_HEADING = re.compile(r"^\s*#{2,6}\s.*[?؟？]\s*$")
STRIKE = re.compile(r"~~[^~\n]+~~")
TIMESTAMP = re.compile(r"(?<!\d)\d{1,2}[:.]\d{2}(?!\d)")
PROSE_FORMS = {"seo", "story", "essay", "audio_drama", "children", "memo", "broadcast", "notes"}


def _has_letter(s: str) -> bool:
    return any(ch.isalpha() for ch in s)


def prose_lines(text: str, keep_speaker: bool = False) -> list[str]:
    """Lines that carry sentences: headings, table rows and cue-only lines dropped;
    speaker-label prefixes stripped; Markdown emphasis markers removed."""
    out = []
    for line in text.splitlines():
        if not line.strip() or HEADING.match(line) or TABLE.match(line) or CUE_LINE.match(line):
            continue
        if not keep_speaker:
            line = SPEAKER.sub("", line, count=1)
        out.append(line.replace("**", "").replace("~~", ""))
    return out


def sentences(text: str, lang: str | None = None) -> list[str]:
    """Sentences of a piece (lang is accepted for symmetry; terminators cover all scripts)."""
    out = []
    for para in "\n".join(prose_lines(text)).split("\n"):
        pieces = SENT_SPLIT.split(para)
        out += [p.strip() for p in pieces if _has_letter(p)]
    return out


def content_lines(text: str) -> list[str]:
    return [l for l in text.splitlines() if l.strip() and not HEADING.match(l)]


def stanzas(text: str) -> list[list[str]]:
    blocks, cur = [], []
    for line in text.splitlines():
        if HEADING.match(line):
            continue
        if line.strip():
            cur.append(line)
        elif cur:
            blocks.append(cur)
            cur = []
    if cur:
        blocks.append(cur)
    return blocks


def labelled_sections(text: str) -> list[str]:
    """Bodies under numbered headings (`## 1. ...`)."""
    sections, cur = [], None
    for line in text.splitlines():
        if NUMBERED_HEADING.match(line):
            if cur is not None:
                sections.append("\n".join(cur))
            cur = []
        elif cur is not None and not HEADING.match(line):
            cur.append(line)
    if cur is not None:
        sections.append("\n".join(cur))
    return sections


def _found(text: str, alternatives: list[str]) -> bool:
    low = textsim.unicodedata.normalize("NFC", text).casefold()
    return any(textsim.unicodedata.normalize("NFC", a).casefold() in low for a in alternatives)


def check(text: str, spec: dict, lang: str, gloss: dict | None = None) -> dict:
    """Per-form checks; `gloss` is the WI glossary of `lang` (loaded if omitted)."""
    if gloss is None:
        from mca.wi.texts import glossary_wi
        gloss = glossary_wi(lang)
    brief = spec.get("id", "")
    form = spec["form"]
    checks: dict[str, bool] = {}
    n_sent = len(sentences(text, lang))
    if form in PROSE_FORMS and "sentences" in spec:
        lo, hi = spec["sentences"]
        checks["sentences"] = lo <= n_sent <= hi
    if "lines" in spec:
        checks["lines"] = len(content_lines(text)) == spec["lines"]
    if "stanzas" in spec:
        st = stanzas(text)
        checks["stanzas"] = len(st) == spec["stanzas"]
        if "stanza_lines" in spec:
            checks["stanza_lines"] = bool(st) and all(len(s) == spec["stanza_lines"] for s in st)
    for i, alts in enumerate(gloss.get("objects", {}).get(brief, [])):
        checks[f"object_{i + 1}"] = _found(text, alts)
    if spec.get("phrase"):
        checks["phrase"] = _found(text, gloss.get("phrases", {}).get(brief, [spec["phrase"]]))
    if "table_rows_min" in spec:
        rows = [l for l in text.splitlines() if TABLE.match(l) and not TABLE_SEP.match(l)]
        checks["table_rows"] = len(rows) - 1 >= spec["table_rows_min"]
    if "faqs" in spec:
        checks["faqs"] = sum(bool(QUESTION_HEADING.match(l)) for l in text.splitlines()) == spec["faqs"]
    if "speakers_min" in spec:
        labels = {m.group(1).strip() for l in text.splitlines() if (m := SPEAKER.match(l))}
        checks["speakers"] = len(labels) >= spec["speakers_min"]
    if "cues_max" in spec:
        cues = sum(bool(CUE_LINE.match(l)) for l in text.splitlines())
        checks["cues"] = 1 <= cues <= spec["cues_max"]
    if "repeat_exact" in spec:
        counts = Counter(textsim.normalize(s) for s in sentences(text, lang))
        checks["repeat"] = any(c == spec["repeat_exact"] for s, c in counts.items() if len(s) >= 2)
    if "fields" in spec:
        fields = gloss.get("fields", {}).get("memo", [[f] for f in spec["fields"]])
        lines = [l.replace("**", "").strip() for l in text.splitlines()]
        for name, alts in zip(spec["fields"], fields):
            checks[f"field_{name}"] = any(re.match(rf"{re.escape(a)}\s*[:：]", l)
                                          for l in lines for a in alts)
    if "labels" in spec:
        secs = labelled_sections(text)
        checks["labels"] = len(secs) == spec["labels"]
        if "label_sentences" in spec:
            lo, hi = spec["label_sentences"]
            checks["label_sentences"] = bool(secs) and all(
                lo <= len(sentences(s, lang)) <= hi for s in secs)
    if "notes" in spec:
        checks["notes"] = len(labelled_sections(text)) == spec["notes"]
    if "strikeout_min" in spec:
        checks["strikeout"] = len(STRIKE.findall(text)) >= spec["strikeout_min"]
    if "timestamps_min" in spec:
        checks["timestamps"] = len(TIMESTAMP.findall(text)) >= spec["timestamps_min"]
    score = sum(checks.values()) / len(checks) if checks else 1.0
    return {"checks": checks, "score": round(score, 4), "n_sentences": n_sent}
