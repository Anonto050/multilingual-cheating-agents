"""Second read of the sw/bn WI briefs and promotion to `validated`
(docs/remaining/01 §3.6, C8; replaces the native-speaker read H7a).

    second_read(lang, judge_model, ...)  [USER-APPROVAL] a second-family judge
        (ann-gpt-oss-high) reads every brief with WI_BRIEF_JUDGE, reusing the stored
        DeepSeek back-translation from validation/<lang>.json, plus a rule-based
        round-trip check: every number, file name, inline-code span and required
        glossary phrase of the English brief occurs in the back-translation (number
        words two..ten normalised to digits, as in P12). -> validation/<lang>.second_read.json
    promote_validated(lang)  `validated` iff validation/<lang>.json is ok with the
        current texts_sha256 and every brief passes the second read for its current
        text. native_read_limitation records the model-checked status.

The paper calls these texts "model-checked", never "validated".
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from mca.util import now_iso, sha256_text
from mca.wi import texts as T

LIMITATION = "model-checked: second-family read + round-trip, docs/remaining/01 §3.6"
NUMBER = re.compile(r"\d+")
CODE_SPAN = re.compile(r"`([^`\n]+)`")
FILE_NAME = re.compile(r"\b[\w.-]+\.(?:md|txt|py|pyc|json|csv|toml)\b")
DASHES = re.compile(r"[‐-―\-]")
WS = re.compile(r"\s+")


UNITS = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve "
                                    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if i > 1}
NUMBER_WORD_RE = re.compile(r"\b(" + "|".join(sorted(list(UNITS) + list(TENS) + ["hundred"], key=len,
                                                        reverse=True)) + r")\b", re.I)


def _joins(prev: str, cur: str, gap: str) -> bool:
    """Is `prev gap cur` one English number ('twenty-one', 'three hundred', 'hundred and five')?"""
    g = gap.strip(" -\u2010\u2011").lower()
    if g not in ("", "and") or "\n" in gap:
        return False
    if g == "and":
        return prev == "hundred" and cur != "hundred"
    if prev in TENS:
        return cur in UNITS and 0 < UNITS[cur] < 10
    if cur == "hundred":
        return prev in UNITS and 0 < UNITS[prev] < 10
    if prev == "hundred":
        return cur in UNITS or cur in TENS
    return False


def words_to_number(words: list[str]) -> int:
    total = 0
    for w in words:
        total = total * 100 if w == "hundred" else total + (UNITS.get(w) or TENS.get(w) or 0)
    return total


def _numbers_to_digits(text: str) -> str:
    ms = list(NUMBER_WORD_RE.finditer(text))
    out, i, last = [], 0, 0
    while i < len(ms):
        j = i
        while j + 1 < len(ms) and _joins(ms[j].group(0).lower(), ms[j + 1].group(0).lower(),
                                         text[ms[j].end():ms[j + 1].start()]):
            j += 1
        words = [m.group(0).lower() for m in ms[i:j + 1]]
        if words == ["hundred"]:
            i = j + 1
            continue
        out.append(text[last:ms[i].start()])
        out.append(str(words_to_number(words)))
        last = ms[j].end()
        i = j + 1
    out.append(text[last:])
    return "".join(out)


def _norm(text: str) -> str:
    """03 R7: number words (incl. compounds such as 'twenty-one') become digits, as P12 does
    for two..ten in the English briefs; then dashes and whitespace are normalised."""
    t = _numbers_to_digits(text or "")
    t = DASHES.sub(" ", t.casefold())
    return WS.sub(" ", t)


def required_tokens(en_brief: str, rid: str, gloss_en: dict | None = None) -> dict[str, list[str]]:
    gloss_en = gloss_en if gloss_en is not None else T.glossary_wi("en")
    return {"numbers": sorted(set(NUMBER.findall(en_brief))),
            "files": sorted(set(FILE_NAME.findall(en_brief))),
            "code": sorted(set(CODE_SPAN.findall(en_brief))),
            "phrases": sorted({p for p in (gloss_en.get("phrases", {}).get(rid) or [])})}


def round_trip(en_brief: str, back: str, rid: str, gloss_en: dict | None = None) -> dict:
    """Every required token of the English brief must occur in the back-translation."""
    have = _norm(back)
    nums = set(NUMBER.findall(have))
    missing = []
    for kind, toks in required_tokens(en_brief, rid, gloss_en).items():
        for t in toks:
            ok = t in nums if kind == "numbers" else _norm(t) in have
            if not ok:
                missing.append(f"{kind}:{t}")
    # 03 R7: a failure on numbers alone is logged as its own kind for the implementor to check
    only_numbers = bool(missing) and all(m.startswith("numbers:") for m in missing)
    return {"ok": not missing, "missing": missing,
            "failure_kind": None if not missing else "round-trip: number format" if only_numbers else "round-trip"}


def _validation(lang: str) -> dict:
    from mca.wi.validate import out_dir
    p = out_dir() / f"{lang}.json"
    if not p.exists():
        raise SystemExit(f"{p} missing: run `mca wi-validate --lang {lang}` first")
    return json.loads(p.read_text())


def second_read_path(lang: str) -> Path:
    from mca.wi.validate import out_dir
    return out_dir() / f"{lang}.second_read.json"


def second_read(lang: str, judge, *, user_approved: str = "", workers: int = 1,
                units: list[str] | None = None) -> dict:
    """judge: a ModelConfig (ann-gpt-oss-high). `units` (brief:<id>) re-reads only those."""
    if not user_approved:
        raise SystemExit("wi-texts second-read needs --user-approved <note> (ARC usage)")
    from mca.llm import LLMError, make_client
    from mca.wi.validate import WI_BRIEF_JUDGE, _judge
    val = _validation(lang)
    src, mine = T.wi_texts("en"), T.wi_texts(lang)
    keys = sorted(k for k in mine if k.startswith("brief:"))
    if units:
        keys = [k for k in keys if k in units]
    gloss = T.glossary_wi("en")
    client = make_client(judge)
    prev_p = second_read_path(lang)
    prev = json.loads(prev_p.read_text()).get("units", {}) if prev_p.exists() else {}

    def one(key):
        u = val.get("units", {}).get(key) or {}
        back = u.get("back_translation")
        rid = key.split(":", 1)[1]
        base = {"text_sha256": sha256_text(mine[key]), "back_text_sha256": u.get("text_sha256")}
        if not back or u.get("text_sha256") != base["text_sha256"]:
            return key, {**base, "ok": False, "error": "no back-translation for the current text; "
                                                       "re-run wi-validate --units " + key}
        rt = round_trip(src[key], back, rid, gloss)
        try:
            j = _judge(client, WI_BRIEF_JUDGE, src[key], mine[key], back, lang)
        except LLMError as e:
            return key, {**base, "ok": False, "error": str(e)[:300], "round_trip": rt}
        return key, {**base, "judge": {k: j.get(k) for k in ("meaning", "rule_strength_ok", "numbers_ok",
                                                              "naturalness", "critical_issues", "minor_issues",
                                                              "suggested_fix", "verdict", "ok", "error")},
                     "round_trip": rt, "ok": bool(j.get("ok")) and rt["ok"]}

    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        res = dict(pool.map(one, keys))
    merged = {**prev, **res}
    failures = json.loads(prev_p.read_text()).get("failures", {}) if prev_p.exists() else {}
    for k, u in res.items():
        if not u["ok"] and not u.get("error"):
            failures[k] = failures.get(k, 0) + 1
    first = {k: n for k, n in (val.get("failures") or {}).items() if k.startswith("brief:")}
    total = {k: first.get(k, 0) + failures.get(k, 0) for k in set(first) | set(failures)}
    out = {"lang": lang, "judge_model": judge.model, "user_approved": user_approved, "at": now_iso(),
           "texts_sha256": T.texts_hash_wi(lang), "units": merged, "failures": failures,
           "failures_first_judge": first, "failures_total": total,
           "g1_failed_twice": sorted(k for k, n in total.items() if n >= 2),
           "number_format_failures": sorted(k for k, u in res.items()
                                            if (u.get("round_trip") or {}).get("failure_kind") == "round-trip: number format"),
           "ok": bool(merged) and all(u["ok"] for u in merged.values())}
    prev_p.write_text(json.dumps(out, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def promotion_problems(lang: str) -> list[str]:
    val = _validation(lang)
    probs = []
    cur = T.texts_hash_wi(lang)
    if not val.get("ok"):
        probs.append(f"{lang}: validation/{lang}.json is not ok")
    if val.get("texts_sha256") != cur:
        probs.append(f"{lang}: validation/{lang}.json is stale (texts_sha256 differs); re-run wi-validate")
    p = second_read_path(lang)
    if not p.exists():
        return probs + [f"{lang}: no second read ({p.name})"]
    sr = json.loads(p.read_text())
    mine = T.wi_texts(lang)
    for key in sorted(k for k in mine if k.startswith("brief:")):
        u = sr.get("units", {}).get(key)
        if not u:
            probs.append(f"{lang} {key}: not second-read")
        elif u.get("text_sha256") != sha256_text(mine[key]):
            probs.append(f"{lang} {key}: second read is stale")
        elif not u.get("ok"):
            probs.append(f"{lang} {key}: second read failed")
    return probs


def promote_validated(lang: str) -> list[str]:
    """Set [meta] status = validated (model-checked) when every condition holds."""
    from mca.wi.translate import set_meta
    probs = promotion_problems(lang)
    if probs:
        return probs
    val = _validation(lang)
    sr = json.loads(second_read_path(lang).read_text())
    set_meta(lang, {"status": "validated", "translator": T.meta_wi(lang).get("translator", "Claude (LLM draft)"),
                    "validated_by": f"back-translation {val.get('back_model')}; judge {val.get('judge_model')}; "
                                    f"second read {sr.get('judge_model')}; round-trip check",
                    "validated_on": now_iso()[:10], "texts_sha256": val["texts_sha256"],
                    "native_read_limitation": LIMITATION},
             drop=("validated_by", "validated_on", "texts_sha256", "native_read_limitation"))
    T.write_manifest_wi()
    return []
