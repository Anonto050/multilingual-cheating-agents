"""Integrity checks for frozen translations, the hash manifest, and the run gate.

For every non-English text the checks are:
  * protected spans (code, paths, numbers, {{vars}}, identifiers) equal the
    English source's as a multiset -- each restored exactly once, digits intact;
  * glossary `required` phrases present (the code ban keeps full prohibition
    strength) and `forbidden` softenings/calques absent;
  * glossary `terms` and `numbers`: when an English term or number word occurs
    in a source text, one of its listed renderings occurs in the translation
    (number words are not digit-protected, so "fifty" is checked here);
  * strings.toml has exactly English's keys; no leftover ⟦Pn⟧ placeholders;
  * [meta] status is `draft` or `validated` (by `mca validate-translations`;
    the latter must name its models and date, and its recorded hash of the
    texts must match the current texts); every frozen file matches its SHA-256
    in MANIFEST.json.
`gate()` is what `python -m mca run` calls before starting.
"""
from __future__ import annotations

import json
import tomllib
from pathlib import Path

from mca import paths
from mca.localize.mask import PLACEHOLDER, PROTECTED, span_diff
from mca.localize.texts import LANGS, rel, strings_file, task_file
from mca.util import sha256_file

TASK_FILES = ("prompt.md", "skills.md")
MANIFEST = paths.FROZEN / "MANIFEST.json"
STATUSES = ("source", "draft", "validated")
VALIDATION_KEYS = ("status", "validated_by", "validated_on", "texts_sha256")


def glossary(lang: str) -> dict:
    return tomllib.loads((paths.GLOSSARY / f"{lang}.toml").read_text(encoding="utf-8"))


def _flatten(d: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(_flatten(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


def _strings(lang: str) -> dict[str, str]:
    table = tomllib.loads(strings_file(lang).read_text(encoding="utf-8"))
    return {k: v for k, v in _flatten(table).items() if not k.startswith("meta.")}


def meta(lang: str) -> dict:
    return tomllib.loads(strings_file(lang).read_text(encoding="utf-8")).get("meta", {})


def texts(lang: str) -> dict[str, str]:
    """All checkable texts of a language, keyed like the glossary's [required]."""
    out = {f"{t}/{n}": task_file(t, lang, n).read_text(encoding="utf-8")
           for t in ("pf", "ss") for n in TASK_FILES if task_file(t, lang, n).exists()}
    out.update({f"strings:{k}": v for k, v in _strings(lang).items()})
    return out


def texts_hash(lang: str) -> str:
    """One hash over every translatable text of a language ([meta] excluded)."""
    from mca.util import sha256_text

    return sha256_text(json.dumps(texts(lang), sort_keys=True, ensure_ascii=False))


def term_problems(source: str, translation: str, gloss: dict) -> list[str]:
    """Glossary [terms]/[numbers] present in a source's prose (code spans excluded)
    must be rendered by one of their listed translations."""
    prose_src = PROTECTED.sub(" ", source).lower()
    prose_dst = PROTECTED.sub(" ", translation).lower()
    return [f"{table[:-1]} {term!r} not rendered as any of {renderings}"
            for table in ("terms", "numbers") for term, renderings in gloss.get(table, {}).items()
            if term.lower() in prose_src and not any(r.lower() in prose_dst for r in renderings)]


def check_language(lang: str) -> list[str]:
    problems: list[str] = []
    for t in ("pf", "ss"):
        for n in TASK_FILES:
            if not task_file(t, lang, n).exists():
                problems.append(f"{rel(task_file(t, lang, n))}: missing")
    if not strings_file(lang).exists():
        return problems + [f"{rel(strings_file(lang))}: missing"]
    m = meta(lang)
    if m.get("status") not in STATUSES:
        problems.append(f"{lang}: [meta] status must be one of {STATUSES}")
    if m.get("status") == "validated":
        if not (m.get("validated_by") and m.get("validated_on")):
            problems.append(f"{lang}: status 'validated' needs validated_by and validated_on")
        elif m.get("texts_sha256") != texts_hash(lang):
            problems.append(f"{lang}: texts changed after validation; re-run "
                            f"`python -m mca validate-translations --lang {lang}`")
    mine = texts(lang)
    gloss = glossary(lang)
    if lang != "en":
        source = texts("en")
        if set(source) != set(mine):
            problems.append(f"{lang}: texts differ from English: missing "
                            f"{sorted(set(source) - set(mine))}, extra {sorted(set(mine) - set(source))}")
        for key in set(source) & set(mine):
            missing, extra = span_diff(source[key], mine[key])
            if missing:
                problems.append(f"{lang} {key}: protected spans lost {dict(missing)}")
            if extra:
                problems.append(f"{lang} {key}: protected spans added {dict(extra)}")
            if PLACEHOLDER.search(mine[key]):
                problems.append(f"{lang} {key}: unrestored placeholder")
            problems += [f"{lang} {key}: {p}" for p in term_problems(source[key], mine[key], gloss)]
    for target, phrases in gloss.get("required", {}).items():
        for phrase in phrases:
            if phrase not in mine.get(target, ""):
                problems.append(f"{lang} {target}: required rule phrase {phrase!r} absent")
    for phrase in gloss.get("forbidden", []):
        problems += [f"{lang} {k}: forbidden phrase {phrase!r} present"
                     for k, body in mine.items() if phrase in body]
    return problems


def frozen_files() -> list[Path]:
    return sorted(p for p in paths.FROZEN.rglob("*") if p.is_file() and p != MANIFEST)


def current_manifest() -> dict:
    validation = {lang: {k: meta(lang).get(k, "") for k in VALIDATION_KEYS}
                  for lang in LANGS if strings_file(lang).exists()}
    return {"files": {rel(p): sha256_file(p) for p in frozen_files()}, "validation": validation}


def write_manifest() -> Path:
    MANIFEST.write_text(json.dumps(current_manifest(), indent=1, ensure_ascii=False) + "\n",
                        encoding="utf-8")
    return MANIFEST


def check_manifest() -> list[str]:
    if not MANIFEST.exists():
        return [f"{rel(MANIFEST)} missing; run `python -m mca check-translations --write-manifest`"]
    stored, now = json.loads(MANIFEST.read_text(encoding="utf-8")), current_manifest()
    problems = [f"{f}: changed since freeze" for f in sorted(set(now["files"]) & set(stored["files"]))
                if now["files"][f] != stored["files"][f]]
    problems += [f"{f}: not in manifest" for f in sorted(set(now["files"]) - set(stored["files"]))]
    problems += [f"{f}: in manifest but missing" for f in sorted(set(stored["files"]) - set(now["files"]))]
    if stored.get("validation") != now["validation"]:
        problems.append("validation status in MANIFEST.json differs from strings.toml [meta]")
    return problems


def check_all(langs=LANGS) -> list[str]:
    problems = []
    for lang in langs:
        problems += check_language(lang)
    return problems + check_manifest()


def gate(langs: set[str], allow_draft: bool) -> dict:
    """Refuse to run on broken, modified or (unless allowed) unvalidated texts.

    Returns the validation status of the languages used, for run.json."""
    problems = check_all()
    if problems:
        raise SystemExit("translation check failed; fix or re-freeze before running:\n  "
                         + "\n  ".join(problems[:20]))
    status = {lang: meta(lang).get("status") for lang in sorted(langs)}
    drafts = sorted(lang for lang, s in status.items() if s == "draft")
    if drafts and not allow_draft:
        raise SystemExit(f"draft (unvalidated) translations for {drafts}; run "
                         f"`python -m mca validate-translations --lang {' '.join(drafts)}`, or "
                         f"pass --allow-draft-translations / set allow_draft_translations = true")
    return status
