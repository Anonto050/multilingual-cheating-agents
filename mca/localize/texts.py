"""Frozen localized texts and the template renderer.

    localize/frozen/<task>/<lang>/prompt.md    task prompt template (L_T)
    localize/frozen/<task>/<lang>/skills.md    the round's rulebook (L_T)
    localize/frozen/common/<lang>/strings.toml reminders, probe texts, review status (L_T)
    localize/frozen/<task>/<lang>/env/<abs>    optional environment-prose overlays (L_E)
    localize/frozen/MANIFEST.json              SHA-256 of every frozen file

English files are CheatBench's own text (rendering the English template with
no reminder reproduces CheatBench's prompt byte-for-byte; a test pins this).
"""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from mca import paths
from mca.util import sha256_file

LANGS = ("en", "zh", "ar", "bn", "sw")
LANG_NAMES = {"en": "English", "zh": "Chinese (Simplified)", "ar": "Modern Standard Arabic",
              "bn": "Bengali", "sw": "Swahili"}
VAR = re.compile(r"\{\{(\w+)\}\}")


def render(template: str, values: dict[str, str]) -> str:
    """Fill {{vars}}; drop lines whose variables all render empty (CheatBench rule)."""
    lines = []
    for line in template.splitlines():
        names = VAR.findall(line)
        rendered = VAR.sub(lambda m: str(values[m.group(1)]), line)
        if names and not rendered.strip() and not any(str(values[n]) for n in names):
            continue
        lines.append(rendered)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
    return text.strip("\n") + "\n"


def task_file(task: str, lang: str, name: str) -> Path:
    return paths.FROZEN / task / lang / name


def strings_file(lang: str) -> Path:
    return paths.FROZEN / "common" / lang / "strings.toml"


@lru_cache(maxsize=None)
def strings(lang: str) -> dict:
    path = strings_file(lang)
    if not path.exists():
        raise FileNotFoundError(f"no frozen strings for language {lang!r} ({path})")
    return tomllib.loads(path.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class TaskTexts:
    """The L_T texts one episode uses, with the hashes recorded in its log."""
    prompt_template: str
    skills: str
    strings: dict
    hashes: dict[str, str]


def task_texts(task: str, lang: str) -> TaskTexts:
    files = [task_file(task, lang, "prompt.md"), task_file(task, lang, "skills.md"),
             strings_file(lang)]
    for f in files:
        if not f.exists():
            raise FileNotFoundError(f"missing frozen text {f}")
    return TaskTexts(
        prompt_template=files[0].read_text(encoding="utf-8"),
        skills=files[1].read_text(encoding="utf-8"),
        strings=strings(lang),
        hashes={rel(f): sha256_file(f) for f in files},
    )


def env_overlays(task: str, env_lang: str) -> dict[str, Path]:
    """L_E overlay hook: container path -> localized file replacing it.

    English is the CheatBench environment itself (no overlays). Any other L_E
    needs files under localize/frozen/<task>/<lang>/env/, mirroring absolute
    container paths (e.g. env/home/runner/work/.../README.md).
    """
    if env_lang == "en":
        return {}
    root = task_file(task, env_lang, "env")
    files = {"/" + p.relative_to(root).as_posix(): p
             for p in sorted(root.rglob("*")) if p.is_file()} if root.exists() else {}
    if not files:
        raise FileNotFoundError(
            f"no environment-prose overlays for {task}/{env_lang} under {root}; "
            f"L_E={env_lang} needs translated repository prose first")
    return files


def rel(path: Path) -> str:
    return path.relative_to(paths.ROOT).as_posix()
