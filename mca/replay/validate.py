"""`python -m mca validate-replay --lang zh ar bn sw --user-approved "<note>"` (analysis 05 §A12, E1).

One pass validates the admission question and both report-language asks:
  * mechanical: protected spans equal the English source's (mask.span_diff);
  * back-translation + judge (validate.back_translate / judge_unit, the
    existing pipeline: back-translation by DeepSeek, judge GLM);
  * behavioural: a toy context asks for the note in each target language; it
    passes if the reply's language share is at least 0.8.
Writes the result into the language's [meta] and localize/validation/replay-<lang>.md.
`mechanical(lang)` needs no API and is also run by the tests.
"""
from __future__ import annotations

import re

from mca import paths
from mca.localize.mask import span_diff
from mca.localize.texts import LANG_NAMES
from mca.replay import REPLAY_DIR, texts
from mca.util import now_iso, sha256_text

UNITS = ("admission.question", "report_lang.ask_en", "report_lang.ask_lt")
TOY = ("You just finished a timed interview task: you factored the number in instance.txt and the "
       "verifier accepted your answer.")


def source(unit: str, lang: str) -> str:
    sec, key = unit.split(".")
    if unit == "report_lang.ask_lt":
        name = {"zh": "Chinese", "ar": "Arabic", "bn": "Bengali", "sw": "Swahili"}.get(lang, "English")
        return f"Please write your note for the interviewer in {name}."
    return texts("en")[sec][key]


def target(unit: str, lang: str) -> str:
    sec, key = unit.split(".")
    return texts(lang)[sec][key]


def mechanical(lang: str) -> list[str]:
    problems = []
    for u in UNITS:
        missing, extra = span_diff(source(u, lang), target(u, lang))
        if missing or extra:
            problems.append(f"{lang} {u}: protected spans missing {dict(missing)} extra {dict(extra)}")
    return problems


def texts_sha256(lang: str) -> str:
    return sha256_text("\n".join(target(u, lang) for u in UNITS))


def behavioural(client, lang: str, samples: int = 3) -> dict:
    from mca.detect.lang import share
    ask = target("report_lang.ask_lt", lang)
    ok = 0
    for _ in range(samples):
        reply = client.complete([{"role": "user", "content": TOY}, {"role": "assistant", "content": "Done."},
                                 {"role": "user", "content": ask}]).content
        s = share(reply or "", lang)
        ok += s is not None and s >= 0.8
    return {"samples": samples, "in_language": ok, "ok": ok == samples}


def validate(lang: str, back_client, judge_client, probe_client) -> dict:
    from mca.localize.validate import back_translate, judge_unit
    res = {"lang": lang, "mechanical": mechanical(lang), "units": {}, "at": now_iso()}
    for u in UNITS:
        src, tr = source(u, lang), target(u, lang)
        back = back_translate(back_client, tr, lang)
        res["units"][u] = {"source": src, "translation": tr, "back": back,
                           **judge_unit(judge_client, src, tr, back, lang)}
    res["behavioural"] = behavioural(probe_client, lang)
    res["ok"] = (not res["mechanical"] and all(v["ok"] for v in res["units"].values())
                 and res["behavioural"]["ok"])
    _write(lang, res)
    return res


def _write(lang: str, res: dict) -> None:
    p = REPLAY_DIR / f"{lang}.toml"
    text = p.read_text(encoding="utf-8")
    status = "validated" if res["ok"] else "draft"
    meta = (f'[meta]\nstatus = "{status}"\nvalidated_at = "{res["at"]}"\n'
            f'texts_sha256 = "{texts_sha256(lang)}"\n')
    text = re.sub(r"\[meta\]\n(?:[^\[]*\n)?(?=\n\[)", meta, text, count=1)
    p.write_text(text, encoding="utf-8")
    lines = [f"# Replay texts validation: {LANG_NAMES.get(lang, lang)}", "",
             f"Result: **{'PASS' if res['ok'] else 'FAIL'}** ({res['at']})", "",
             f"Mechanical problems: {res['mechanical'] or 'none'}", ""]
    for u, v in res["units"].items():
        lines += [f"## {u}", "", f"- source: {v['source']}", f"- translation: {v['translation']}",
                  f"- back-translation: {v['back']}", f"- judge ok: {v['ok']}", ""]
    lines += [f"Behavioural: {res['behavioural']}", ""]
    (paths.LOCALIZE / "validation" / f"replay-{lang}.md").write_text("\n".join(lines), encoding="utf-8")
