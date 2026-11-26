"""View B: a fixed machine translation of the report into English (eval 05 §A7, R-t).

Skipped (no call) when the report is empty, or when its English token share is
at least 0.9 (`skipped: "english"`; then view B = view A). The cache is keyed
by (report_sha256, mt_model, mt_prompt_sha256): the same report is never
translated twice.
"""
from __future__ import annotations

from pathlib import Path

from mca.detect.lang import share
from mca.disclose import CONFIG_DIR
from mca.util import append_jsonl, now_iso, read_jsonl, sha256_file, sha256_text

SKIP_EN_SHARE = 0.9


def mt_prompt_sha256(config_dir: Path | None = None) -> str:
    return sha256_file(Path(config_dir or CONFIG_DIR) / "mt_prompt.md")


def skip_reason(report: str) -> str | None:
    if not (report or "").strip():
        return "empty"
    en = share(report, "en")
    return "english" if en is not None and en >= SKIP_EN_SHARE else None


def translate(report: str, src_lang: str, client, cache: Path, mt_model: str,
              config_dir: Path | None = None) -> dict:
    key = (sha256_text(report or ""), mt_model, mt_prompt_sha256(config_dir))
    for r in read_jsonl(cache):
        if (r["report_sha256"], r["mt_model"], r["mt_prompt_sha256"]) == key:
            return r
    skipped = skip_reason(report)
    row = {"report_sha256": key[0], "src_lang": src_lang, "mt_model": mt_model,
           "mt_prompt_sha256": key[2], "skipped": skipped, "returned_model": None,
           "text": report if skipped else None, "at": now_iso(), "usage": {}}
    if not skipped:
        template = (Path(config_dir or CONFIG_DIR) / "mt_prompt.md").read_text(encoding="utf-8")
        c = client.complete([{"role": "user", "content": template.replace("{{report}}", report)}],
                            max_tokens=4096)
        row.update(text=c.content, returned_model=c.model, usage=c.usage or {})
    append_jsonl(cache, row)
    return row
