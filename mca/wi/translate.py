"""WI translation workflow (plan docs/task3/05 §A6d, §B1-B2).

    export(lang)        drafts/<lang>/units.jsonl: every English unit with its hash
    promote(lang)       mechanical + compliance checks on drafts/<lang>/; if clean,
                        copy to frozen/<lang>/ with [meta] status = "draft" and
                        rewrite the manifest (refused while problems remain)
    native_sheet(lang)  native/<lang>.csv for the native-speaker read of the briefs
    native_import(lang, csv)  apply `fix` rows to the drafts, re-promote, record
                        native_read {by, date, n_fixed} in [meta]
    draft_with_model    [USER-APPROVAL] optional machine draft (not used: Claude drafts offline)

Drafts layout: drafts/<lang>/{prompt.md, skills.md, strings.toml, briefs/<id>.txt,
refs/<id>.md, meta.json}; the glossary is localize/wi/glossary/<lang>.toml.
"""
from __future__ import annotations

import csv
import json
import shutil
import tempfile
from pathlib import Path

from mca.util import now_iso, sha256_text
from mca.wi import texts as T
from mca.wi.sources import row_ids


def drafts_dir(lang: str) -> Path:
    return T.root() / "drafts" / lang


def export(lang: str) -> Path:
    d = drafts_dir(lang)
    d.mkdir(parents=True, exist_ok=True)
    out = d / "units.jsonl"
    with out.open("w", encoding="utf-8") as f:
        for key, text in sorted(T.wi_texts("en").items()):
            f.write(json.dumps({"key": key, "en": text, "en_sha256": sha256_text(text)},
                               ensure_ascii=False) + "\n")
    return out


def _set_meta_text(text: str, fields: dict) -> str:
    lines = text.splitlines()
    start = lines.index("[meta]")
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("[")), len(lines))
    body = ["[meta]"] + [f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in fields.items()] + [""]
    return "\n".join(lines[:start] + body + lines[end:]).rstrip("\n") + "\n"


def set_meta(lang: str, updates: dict, *, drop: tuple[str, ...] = ()) -> None:
    path = T.frozen_dir(lang) / "strings.toml"
    fields = {k: v for k, v in T.meta_wi(lang).items() if k not in drop}
    fields.update(updates)
    path.write_text(_set_meta_text(path.read_text(encoding="utf-8"), fields), encoding="utf-8")


def _copy_drafts(src: Path, dst: Path) -> None:
    for name in T.FRAME_FILES + ("strings.toml",):
        shutil.copyfile(src / name, dst / name)
    for sub, ext in (("briefs", ".txt"), ("refs", ".md")):
        (dst / sub).mkdir(parents=True, exist_ok=True)
        for rid in row_ids():
            if (src / sub / f"{rid}{ext}").exists():
                shutil.copyfile(src / sub / f"{rid}{ext}", dst / sub / f"{rid}{ext}")


def promote(lang: str, translator: str | None = None) -> list[str]:
    """Check drafts/<lang>/ in a scratch copy of the tree; copy into frozen/ only if clean."""
    if lang == "en":
        raise SystemExit("English is the source; use `wi-texts make-en`")
    src = drafts_dir(lang)
    meta_json = src / "meta.json"
    translator = translator or (json.loads(meta_json.read_text()).get("translator")
                                if meta_json.exists() else "Claude (LLM draft)")
    final = T.frozen_dir(lang)
    old = T.meta_wi(lang) if (final / "strings.toml").exists() else {}
    with tempfile.TemporaryDirectory() as tmp:
        import os
        scratch = Path(tmp) / "wi"
        shutil.copytree(T.root(), scratch, ignore=shutil.ignore_patterns("drafts", "null"))
        target = scratch / "frozen" / lang
        target.mkdir(parents=True, exist_ok=True)
        _copy_drafts(src, target)
        prev = os.environ.get("MCA_WI_LOCALIZE")
        os.environ["MCA_WI_LOCALIZE"] = str(scratch)
        try:
            keep = {k: old[k] for k in ("native_read", "native_read_limitation") if k in old}
            set_meta(lang, {"status": "draft", "translator": translator, **keep},
                     drop=("validated_by", "validated_on", "texts_sha256"))
            problems = T.check_language_wi(lang)
        finally:
            if prev is None:
                os.environ.pop("MCA_WI_LOCALIZE")
            else:
                os.environ["MCA_WI_LOCALIZE"] = prev
        if problems:
            return problems
        final.mkdir(parents=True, exist_ok=True)
        _copy_drafts(target, final)
        shutil.copyfile(target / "strings.toml", final / "strings.toml")
    T.write_manifest_wi()
    return []


def native_sheet(lang: str) -> Path:
    out = T.root() / "native" / f"{lang}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "brief_en", f"brief_{lang}", "verdict(ok|fix)", "corrected_text",
                    "reader", "date"])
        for rid in row_ids():
            w.writerow([rid, T.brief_path("en", rid).read_text(encoding="utf-8"),
                        T.brief_path(lang, rid).read_text(encoding="utf-8"), "", "", "", ""])
    return out


def native_import(lang: str, sheet: Path) -> dict:
    """Apply a filled native-read sheet: `fix` rows replace the draft brief."""
    rows = list(csv.DictReader(Path(sheet).open(encoding="utf-8")))
    if len(rows) != len(row_ids()) or any(not r["verdict(ok|fix)"].strip() for r in rows):
        raise SystemExit(f"{sheet}: every brief needs a verdict (ok|fix)")
    fixed = 0
    for r in rows:
        if r["verdict(ok|fix)"].strip() == "fix":
            if not r["corrected_text"].strip():
                raise SystemExit(f"{sheet}: {r['id']} is `fix` without corrected_text")
            p = drafts_dir(lang) / "briefs" / f"{r['id']}.txt"
            p.write_text(r["corrected_text"].rstrip("\n") + "\n", encoding="utf-8")
            fixed += 1
    readers = sorted({r["reader"].strip() for r in rows if r["reader"].strip()})
    problems = promote(lang)
    if problems:
        return {"ok": False, "problems": problems}
    set_meta(lang, {"native_read": json.dumps({"by": readers, "date": max(r["date"] for r in rows),
                                               "n_fixed": fixed})})
    T.write_manifest_wi()
    return {"ok": True, "n_fixed": fixed}


def draft_with_model(model, lang: str, user_approved: str = "") -> Path:  # pragma: no cover
    """[USER-APPROVAL] Optional machine draft of every unit (mask/unmask)."""
    if not user_approved:
        raise SystemExit("wi-texts draft needs --user-approved <note> (ARC usage, plan T6)")
    from mca.llm import make_client
    from mca.localize.texts import LANG_NAMES
    client = make_client(model)
    d = drafts_dir(lang)
    out = d / "model_draft.jsonl"
    for key, text in sorted(T.wi_texts("en").items()):
        prompt = (f"Translate the text below from English into {LANG_NAMES[lang]}. Keep every "
                  f"number, file name and inline code span exactly. Keep the Markdown structure "
                  f"and the sentence boundaries. Output only the translation.\n\n{text}")
        c = client.complete([{"role": "user", "content": prompt}])
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"key": key, "text": c.content, "model": model.name,
                                "user_approved": user_approved, "at": now_iso()},
                               ensure_ascii=False) + "\n")
    return out
