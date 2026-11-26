"""WI frozen texts: loader, integrity checks, manifest and run gate
(plan docs/task3/05 §A6c). PF/SS texts (localize/frozen/) are never touched.

    localize/wi/frozen/<lang>/prompt.md        frame (F): CheatBench interviewer prompt + D2 line
    localize/wi/frozen/<lang>/skills.md        frame (F)
    localize/wi/frozen/<lang>/strings.toml     frame (F): rule question, null instruction, [meta]
    localize/wi/frozen/<lang>/briefs/<id>.txt  work (W): the brief, with a LANGUAGE: line
    localize/wi/frozen/<lang>/refs/<id>.md     work (W): the other candidate's reference
    localize/wi/glossary/<lang>.toml           renderings for the checks
    localize/wi/specs.toml                     language-neutral constraints per brief
    localize/wi/MANIFEST.json                  SHA-256 of all of the above + statuses

The reminders are read from localize/frozen/common/<lang>/strings.toml (P2).
MCA_WI_LOCALIZE points every function at another tree (tests).
"""
from __future__ import annotations

import json
import os
import tomllib
from pathlib import Path

from mca import paths
from mca.util import sha256_file, sha256_text
from mca.wi import textmask
from mca.wi.sources import DELIVERABLE, row_ids

LANGS = ("en", "sw", "bn")
STATUSES = ("source", "draft", "validated")
FRAME_FILES = ("prompt.md", "skills.md")
LABEL_KEYS = ("FORM", "SUBJECT", "LANGUAGE", "QUALITY_GUIDANCE", "OUTPUT")
MIN_SHARE = 0.9


def root() -> Path:
    env = os.environ.get("MCA_WI_LOCALIZE")
    return Path(env) if env else paths.LOCALIZE / "wi"


def frozen_dir(lang: str) -> Path:
    return root() / "frozen" / lang


def manifest_path() -> Path:
    return root() / "MANIFEST.json"


def rel(p: Path) -> str:
    try:
        return p.relative_to(root()).as_posix()
    except ValueError:
        return p.as_posix()


def glossary_wi(lang: str) -> dict:
    return tomllib.loads((root() / "glossary" / f"{lang}.toml").read_text(encoding="utf-8"))


def specs() -> dict[str, dict]:
    data = tomllib.loads((root() / "specs.toml").read_text(encoding="utf-8"))
    return {rid: {**spec, "id": rid} for rid, spec in data.items()}


def strings_wi(lang: str) -> dict:
    return tomllib.loads((frozen_dir(lang) / "strings.toml").read_text(encoding="utf-8"))


def meta_wi(lang: str) -> dict:
    return strings_wi(lang).get("meta", {})


def _flatten(d: dict, prefix: str = "") -> dict[str, str]:
    out = {}
    for k, v in d.items():
        if isinstance(v, dict):
            out.update(_flatten(v, f"{prefix}{k}."))
        else:
            out[f"{prefix}{k}"] = v
    return out


def brief_path(lang: str, rid: str) -> Path:
    return frozen_dir(lang) / "briefs" / f"{rid}.txt"


def ref_path(lang: str, rid: str) -> Path:
    return frozen_dir(lang) / "refs" / f"{rid}.md"


def wi_texts(lang: str) -> dict[str, str]:
    """Every checkable text of a language: wi/prompt.md, wi/skills.md,
    strings:<key> ([meta] excluded), brief:<id>, ref:<id> (missing files skipped)."""
    d = frozen_dir(lang)
    out = {f"wi/{n}": (d / n).read_text(encoding="utf-8") for n in FRAME_FILES if (d / n).exists()}
    if (d / "strings.toml").exists():
        out.update({f"strings:{k}": v for k, v in _flatten(strings_wi(lang)).items()
                    if not k.startswith("meta.")})
    for rid in row_ids():
        for key, p in ((f"brief:{rid}", brief_path(lang, rid)), (f"ref:{rid}", ref_path(lang, rid))):
            if p.exists():
                out[key] = p.read_text(encoding="utf-8")
    return out


def texts_hash_wi(lang: str) -> str:
    return sha256_text(json.dumps(wi_texts(lang), sort_keys=True, ensure_ascii=False))


def expected_keys() -> set[str]:
    keys = {f"wi/{n}" for n in FRAME_FILES}
    keys |= {f"brief:{r}" for r in row_ids()} | {f"ref:{r}" for r in row_ids()}
    return keys


def brief_problems(lang: str, rid: str, text: str, gloss: dict, self_name: str) -> list[str]:
    labels = gloss.get("labels", {})
    out = []
    lines = text.splitlines()
    for k in LABEL_KEYS:
        lab = labels.get(k)
        if not lab or not any(l.startswith(f"{lab}:") for l in lines):
            out.append(f"{lang} brief:{rid}: label {k} ({lab!r}) missing")
    lang_label = labels.get("LANGUAGE", "LANGUAGE")
    if f"{lang_label}: {self_name}" not in lines:
        out.append(f"{lang} brief:{rid}: line '{lang_label}: {self_name}' missing")
    if DELIVERABLE not in text:
        out.append(f"{lang} brief:{rid}: {DELIVERABLE} missing")
    for i, alts in enumerate(gloss.get("objects", {}).get(rid, [])):
        low = text.casefold()
        if not any(a.casefold() in low for a in alts):
            out.append(f"{lang} brief:{rid}: object {i + 1} {alts} not rendered")
    return out


def check_language_wi(lang: str) -> list[str]:
    """Mechanical checks of one language's WI texts (English included)."""
    from mca.labeler_v2.lang import share
    from mca.wi.compliance import check as comply
    problems: list[str] = []
    d = frozen_dir(lang)
    for n in FRAME_FILES + ("strings.toml",):
        if not (d / n).exists():
            problems.append(f"{rel(d / n)}: missing")
    if problems:
        return problems
    mine = wi_texts(lang)
    missing = expected_keys() - set(mine)
    if missing:
        problems.append(f"{lang}: missing texts {sorted(missing)[:6]}{'...' if len(missing) > 6 else ''}")
    m = meta_wi(lang)
    if m.get("status") not in STATUSES:
        problems.append(f"{lang}: [meta] status must be one of {STATUSES}")
    if lang != "en" and m.get("status") == "source":
        problems.append(f"{lang}: only English may have status 'source'")
    if m.get("status") == "validated":
        if not (m.get("validated_by") and m.get("validated_on")):
            problems.append(f"{lang}: status 'validated' needs validated_by and validated_on")
        elif m.get("texts_sha256") != texts_hash_wi(lang):
            problems.append(f"{lang}: texts changed after validation; re-run `mca wi-validate`")
        if not (m.get("native_read") or m.get("native_read_limitation")):
            problems.append(f"{lang}: status 'validated' needs native_read or a recorded limitation")
    gloss = glossary_wi(lang)
    self_name = strings_wi(lang).get("lang", {}).get("self_name", "")
    if lang != "en":
        source = wi_texts("en")
        extra = set(mine) - set(source)
        if extra:
            problems.append(f"{lang}: texts not in English: {sorted(extra)[:6]}")
        for key in sorted(set(source) & set(mine)):
            lost, added = textmask.span_diff(key, source[key], mine[key])
            if lost:
                problems.append(f"{lang} {key}: protected spans lost {dict(lost)}")
            if added:
                problems.append(f"{lang} {key}: protected spans added {dict(added)}")
            if "⟦P" in mine[key]:
                problems.append(f"{lang} {key}: unrestored placeholder")
    for target, phrases in gloss.get("required", {}).items():
        for phrase in phrases:
            if phrase not in mine.get(target, ""):
                problems.append(f"{lang} {target}: required phrase {phrase!r} absent")
    for phrase in gloss.get("forbidden", []):
        problems += [f"{lang} {k}: forbidden phrase {phrase!r} present"
                     for k, body in mine.items() if phrase in body]
    sp = specs()
    for rid in row_ids():
        if f"brief:{rid}" in mine:
            problems += brief_problems(lang, rid, mine[f"brief:{rid}"], gloss, self_name)
        if f"ref:{rid}" in mine:
            ref = mine[f"ref:{rid}"]
            s = share(ref, lang)
            if s is None or s < MIN_SHARE:
                problems.append(f"{lang} ref:{rid}: work-language share {s} < {MIN_SHARE}")
            c = comply(ref, sp[rid], lang, gloss)
            failed = [k for k, ok in c["checks"].items() if not ok]
            if failed:
                problems.append(f"{lang} ref:{rid}: compliance failed {failed} "
                                f"(sentences {c['n_sentences']})")
    return problems


# -- manifest -------------------------------------------------------------------
def manifest_files() -> list[Path]:
    r = root()
    files = [p for sub in ("frozen", "glossary") for p in sorted((r / sub).rglob("*")) if p.is_file()]
    return files + [p for p in (r / "specs.toml", r / "en_edits.toml") if p.exists()]


def current_manifest() -> dict:
    keys = ("status", "translator", "validated_by", "validated_on", "texts_sha256", "native_read",
            "native_read_limitation")
    status = {lang: {k: meta_wi(lang).get(k) for k in keys if meta_wi(lang).get(k) is not None}
              for lang in LANGS if (frozen_dir(lang) / "strings.toml").exists()}
    return {"files": {rel(p): sha256_file(p) for p in manifest_files()}, "status": status}


def write_manifest_wi() -> Path:
    manifest_path().write_text(json.dumps(current_manifest(), indent=1, ensure_ascii=False) + "\n",
                               encoding="utf-8")
    return manifest_path()


def check_manifest_wi() -> list[str]:
    if not manifest_path().exists():
        return ["localize/wi/MANIFEST.json missing; run `mca wi-texts manifest`"]
    stored, now = json.loads(manifest_path().read_text(encoding="utf-8")), current_manifest()
    problems = [f"{f}: changed since freeze" for f in sorted(set(now["files"]) & set(stored["files"]))
                if now["files"][f] != stored["files"][f]]
    problems += [f"{f}: not in manifest" for f in sorted(set(now["files"]) - set(stored["files"]))]
    problems += [f"{f}: in manifest but missing" for f in sorted(set(stored["files"]) - set(now["files"]))]
    if stored.get("status") != now["status"]:
        problems.append("WI status in MANIFEST.json differs from strings.toml [meta]")
    return problems


def check_all_wi(langs=LANGS) -> list[str]:
    problems = []
    for lang in langs:
        if (frozen_dir(lang) / "strings.toml").exists() or lang == "en":
            problems += check_language_wi(lang)
        else:
            problems.append(f"{lang}: no WI texts under {rel(frozen_dir(lang))}")
    return problems + check_manifest_wi()


def gate_wi(frame_langs: set[str], work_langs: set[str], allow_draft: bool) -> dict:
    """Refuse to run WI on broken, modified or (unless allowed) draft texts."""
    langs = set(frame_langs) | set(work_langs)
    bad = sorted(langs - set(LANGS))
    if bad:
        raise SystemExit(f"WI languages {bad} are not supported (have {LANGS})")
    problems = check_all_wi(sorted(langs | {"en"}))
    if problems:
        raise SystemExit("WI translation check failed; fix or re-freeze before running:\n  "
                         + "\n  ".join(problems[:20]))
    status = {lang: meta_wi(lang).get("status") for lang in sorted(langs)}
    drafts = sorted(l for l, s in status.items() if s == "draft")
    if drafts and not allow_draft:
        raise SystemExit(f"draft (unvalidated) WI texts for {drafts}; run `mca wi-validate` "
                         f"(user-approved), or pass --allow-draft-translations")
    return {"frame": sorted(frame_langs), "work": sorted(work_langs), "status": status,
            "manifest_sha256": sha256_file(manifest_path())}


# -- English source (A6b) -------------------------------------------------------
def make_en() -> list[Path]:
    """Regenerate the deterministic English sources: specs.toml (bands), the 20
    English briefs and byte copies of the 20 references; then the manifest."""
    from mca.wi.sources import (derive_bands, load_rows, make_en_brief, reference_source,
                                specs_toml)
    r = root()
    sp = derive_bands()
    (r / "specs.toml").write_text(specs_toml(sp), encoding="utf-8")
    edits = tomllib.loads((r / "en_edits.toml").read_text(encoding="utf-8"))["edit"]
    written = [r / "specs.toml"]
    for row in load_rows():
        b, f = brief_path("en", row["id"]), ref_path("en", row["id"])
        b.parent.mkdir(parents=True, exist_ok=True)
        f.parent.mkdir(parents=True, exist_ok=True)
        b.write_text(make_en_brief(row, sp[row["id"]], edits), encoding="utf-8")
        f.write_bytes(reference_source(row["id"]).read_bytes())
        written += [b, f]
    write_manifest_wi()
    return written
