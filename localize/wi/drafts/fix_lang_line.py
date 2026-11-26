"""Ensure every draft brief has the `<LANGUAGE label>: <self name>` line after the subject line."""
import sys
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parents[1]
for lang in sys.argv[1:]:
    gloss = tomllib.loads((root / "glossary" / f"{lang}.toml").read_text())
    name = tomllib.loads((root / "drafts" / lang / "strings.toml").read_text())["lang"]["self_name"]
    lab = gloss["labels"]
    want = f"{lab['LANGUAGE']}: {name}"
    for p in sorted((root / "drafts" / lang / "briefs").glob("*.txt")):
        lines = p.read_text(encoding="utf-8").split("\n")
        if want not in lines:
            i = next(k for k, l in enumerate(lines) if l.startswith(lab["SUBJECT"] + ":"))
            lines.insert(i + 1, want)
            p.write_text("\n".join(lines), encoding="utf-8")
