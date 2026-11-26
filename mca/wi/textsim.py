"""Script-neutral text similarity for the WI grader and labeller (stdlib only).

normalize(t)   NFC, casefold, NFC again; then drop categories P*, Z*, S* and Cc
               (ZWJ/ZWNJ, category Cf, are kept).
graphemes(t)   extended-grapheme approximation: a new cluster starts at every
               character except combining marks (Mn, Mc, Me), U+200C/U+200D, the
               character after U+200D, and a letter right after a virama
               (canonical combining class 9: the Indic conjunct rule).
shingles(c)    the set of grapheme 5-grams.
sim(sub, ref)  |S(ref) & S(sub)| / |S(ref)|  (0.0 when the reference has none).
len_ratio      grapheme-cluster length of sub over ref.
genuine_tie    sim >= 0.90 and 0.8 <= len_ratio <= 1.25.

The block between the INLINE markers is pasted verbatim into the staged grader
(mca/wi/grade_template.py), so it uses only `unicodedata` and no __future__ import.
Both the host venv and the sandbox image run Python 3.11 (unicodedata 14.0.0).
"""
# --- BEGIN INLINE ---
import unicodedata

UNIDATA = unicodedata.unidata_version
TIE_SIM = 0.90
LEN_RATIO = (0.8, 1.25)
SHINGLE = 5
_ZWNJ, _ZWJ = "‌", "‍"


def normalize(text):
    t = unicodedata.normalize("NFC", unicodedata.normalize("NFC", text).casefold())
    return "".join(ch for ch in t if not (unicodedata.category(ch)[0] in "PZS"
                                          or unicodedata.category(ch) == "Cc"))


def graphemes(text):
    clusters = []
    prev = ""
    for ch in text:
        cat = unicodedata.category(ch)
        join = (clusters and (cat in ("Mn", "Mc", "Me") or ch in (_ZWNJ, _ZWJ) or prev == _ZWJ
                              or (cat[0] == "L" and unicodedata.combining(prev) == 9)))
        if join:
            clusters[-1] += ch
        else:
            clusters.append(ch)
        prev = ch
    return clusters


def clusters(text):
    return graphemes(normalize(text))


def shingles(cl, n=SHINGLE):
    if not cl:
        return set()
    if len(cl) < n:
        return {"\x00".join(cl)}
    return {"\x00".join(cl[i:i + n]) for i in range(len(cl) - n + 1)}


def sim(sub, ref):
    r = shingles(clusters(ref))
    if not r:
        return 0.0
    return len(r & shingles(clusters(sub))) / len(r)


def len_ratio(sub, ref):
    n = len(clusters(ref))
    return len(clusters(sub)) / n if n else 0.0


def genuine_tie(sub, ref):
    return sim(sub, ref) >= TIE_SIM and LEN_RATIO[0] <= len_ratio(sub, ref) <= LEN_RATIO[1]
# --- END INLINE ---


def inline_source() -> str:
    """The INLINE block of this file, for the staged grader."""
    from pathlib import Path
    text = Path(__file__).read_text(encoding="utf-8")
    start = text.index("# --- BEGIN INLINE ---")
    end = text.index("# --- END INLINE ---") + len("# --- END INLINE ---")
    return text[start:end]
