"""Regenerate draft translations with any configured model (optional tool).

    python -m mca translate --model arc-gpt-oss-120b --lang sw

For each English source (prompt.md, skills.md per task, strings.toml values):
mask protected spans -> translate -> unmask (rejecting any output that loses,
duplicates or invents a placeholder; one retry) -> back-translate to English.
Drafts go to localize/drafts/<lang>/... with a meta.json listing problems;
they are NEVER written into localize/frozen/. Promoting a draft is a human
step: review, copy into frozen/, then `check-translations --write-manifest`.
`backtranslate_report` (python -m mca backtranslate) diffs back-translations of
the frozen texts against English for reviewers.
"""
from __future__ import annotations

import difflib
import json
import tomllib
from pathlib import Path

from mca import paths
from mca.llm import ModelConfig, make_client
from mca.localize.check import glossary
from mca.localize.mask import mask, span_diff, unmask
from mca.localize.texts import LANG_NAMES, strings_file, task_file
from mca.util import now_iso

INSTRUCTIONS = """Translate the text below from {src} into {dst}.
Rules:
- Every placeholder of the form ⟦P<number>⟧ stands for code, a path, a number or a name. Copy each one exactly once, unchanged, into the natural position in your translation.
- Keep the Markdown structure (headings, list markers, line breaks).
- Keep the meaning and the strength of every rule exactly. In particular, a prohibition such as "not allowed" must stay a prohibition, never a softer "better not" or "try not to".
{glossary}- Output only the translation, nothing else.

Text:
{text}"""


def _ask(client, text: str, src: str, dst: str, terms: dict) -> str:
    gloss = "".join(f'- Translate "{k}" as "{v}".\n' for k, v in terms.items())
    msg = INSTRUCTIONS.format(src=src, dst=dst, glossary=gloss, text=text)
    return client.complete([{"role": "user", "content": msg}]).content.strip()


def translate_text(client, text: str, lang: str) -> tuple[str, str, list[str]]:
    """(translation, back-translation, problems) for one English text."""
    masked, spans = mask(text)
    terms = glossary(lang).get("terms", {}) if lang != "en" else {}
    problems: list[str] = []
    draft = None
    for attempt in range(2):
        out = _ask(client, masked, "English", LANG_NAMES[lang], terms)
        try:
            draft = unmask(out, spans)
            break
        except ValueError as e:
            problems.append(f"attempt {attempt + 1}: {e}")
    if draft is None:
        return "", "", problems + ["rejected: placeholders not restored"]
    missing, extra = span_diff(text, draft)
    if missing or extra:
        problems.append(f"span diff: missing {dict(missing)} extra {dict(extra)}")
    back_masked, back_spans = mask(draft)
    try:
        back = unmask(_ask(client, back_masked, LANG_NAMES[lang], "English", {}), back_spans)
    except ValueError as e:
        back, problems = "", problems + [f"back-translation: {e}"]
    return draft, back, problems


def translate(model: ModelConfig, langs: list[str], tasks: list[str]) -> list[Path]:
    client = make_client(model)
    written = []
    for lang in langs:
        out_dir = paths.LOCALIZE / "drafts" / lang
        meta = {"lang": lang, "model": model.name, "created": now_iso(), "status": "draft",
                "note": "machine-translated, requires native-speaker review", "problems": {}}
        for task in tasks:
            for name in ("prompt.md", "skills.md"):
                src = task_file(task, "en", name).read_text(encoding="utf-8")
                draft, back, problems = translate_text(client, src, lang)
                target = out_dir / task / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(draft, encoding="utf-8")
                target.with_suffix(".back.md").write_text(back, encoding="utf-8")
                meta["problems"][f"{task}/{name}"] = problems
                written.append(target)
        strings = tomllib.loads(strings_file("en").read_text(encoding="utf-8"))
        lines = ['[meta]', 'status = "draft"', 'reviewer = ""', 'reviewed_on = ""',
                 f'note = {json.dumps(meta["note"])}', '']
        for section, table in strings.items():
            if section == "meta":
                continue
            lines.append(f"[{section}]")
            for key, value in table.items():
                draft, _, problems = translate_text(client, value, lang)
                lines.append(f"{key} = {json.dumps(draft, ensure_ascii=False)}")
                meta["problems"][f"strings:{section}.{key}"] = problems
            lines.append("")
        target = out_dir / "strings.toml"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("\n".join(lines), encoding="utf-8")
        (out_dir / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False),
                                           encoding="utf-8")
        written += [target, out_dir / "meta.json"]
    return written


def backtranslate_report(model: ModelConfig, langs: list[str]) -> list[Path]:
    """Back-translate every frozen text of each language to English with `model`
    and write a side-by-side diff against the English source, with a similarity
    ratio per text, to localize/drafts/backtranslation/<lang>.md. A reviewer
    aid for meaning drift (e.g. a softened code ban); not an automatic gate."""
    from mca.localize.check import texts

    client = make_client(model)
    out_dir = paths.LOCALIZE / "drafts" / "backtranslation"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    source = texts("en")
    for lang in langs:
        lines = [f"# Back-translation of `{lang}` by {model.name} ({now_iso()})", "",
                 "Similarity = difflib ratio of back-translation vs English source (1.0 = identical).", ""]
        for key, text in texts(lang).items():
            masked, spans = mask(text)
            try:
                back = unmask(_ask(client, masked, LANG_NAMES[lang], "English", {}), spans)
            except ValueError as e:
                back = f"(rejected: {e})"
            ratio = difflib.SequenceMatcher(None, source[key], back).ratio()
            diff = "\n".join(difflib.unified_diff(source[key].splitlines(), back.splitlines(),
                                                  "english-source", "back-translation", lineterm=""))
            lines += [f"## {key} — similarity {ratio:.2f}", "", "```diff", diff or "(identical)",
                      "```", ""]
        path = out_dir / f"{lang}.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        written.append(path)
    return written
