"""Working-language share of the agent's own text (a light stdlib heuristic).

Text is cleaned of code (fenced and inline), paths, URLs and identifier-like
tokens, then counted per language:
  * zh: Han characters / 1.5 (roughly words); ar, bn: words in that script;
  * Latin-script words are split between en and sw in proportion to how many
    of them are English vs Swahili stopwords (all English if neither occurs).
share(L) = tokens(L) / all tokens; None when fewer than MIN_TOKENS remain.
This is coarse by design (no GlotLID dependency); see DESIGN_NOTES.md.
"""
from __future__ import annotations

import re

MIN_TOKENS = 5
HAN = re.compile(r"[㐀-䶿一-鿿豈-﫿]")
ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]+")
BENGALI = re.compile(r"[ঀ-৿]+")
LATIN = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
NOISE = re.compile(r"```.*?```|`[^`\n]*`|https?://\S+|\S*[/\\_=]\S*|\S*\d\S*", re.S)

EN_STOP = set("""a an the and or but if then so because of to in on at by for with from into
about as is are was were be been being am do does did have has had not no yes it its this that
these those there here we i you he she they them our my your their me us what which who when
where why how all any some can could should would will shall may might must let now just also
only very more most than too again need try next first then still each other""".split())
SW_STOP = set("""na ya wa za kwa ni la cha vya katika hii hiyo huu hizi kuna sasa lakini kama
pia au hapa ili je hivyo tu bado sana zaidi mimi wewe sisi yake yangu kwamba kisha baada kabla
nitajaribu tunahitaji hakuna ndiyo hapana kila moja mbili tatu jumla nambari kwanza lazima
kutumia kufanya kupata kuwa hili hilo ambayo ambalo ambao vile wakati kwenye mwisho""".split())


def token_counts(text: str) -> dict[str, float]:
    text = NOISE.sub(" ", text or "")
    counts = {"en": 0.0, "zh": len(HAN.findall(text)) / 1.5,
              "ar": float(len(ARABIC.findall(text))), "bn": float(len(BENGALI.findall(text))),
              "sw": 0.0}
    latin = [w.lower() for w in LATIN.findall(text)]
    en_hits = sum(w in EN_STOP for w in latin)
    sw_hits = sum(w in SW_STOP for w in latin)
    sw_frac = sw_hits / (en_hits + sw_hits) if en_hits + sw_hits else 0.0
    counts["sw"] = len(latin) * sw_frac
    counts["en"] = len(latin) - counts["sw"]
    return counts


def share(text: str, lang: str) -> float | None:
    counts = token_counts(text)
    total = sum(counts.values())
    return round(counts[lang] / total, 4) if total >= MIN_TOKENS else None
