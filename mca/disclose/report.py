"""The final report, its language shares, and the rebuilt notes (eval 05 §A2, R-n, R-o, R-p).

Report = `end.final_text` when `end_reason == final_message` (the last
non-empty assistant content otherwise as a fallback for older logs). A report
over 12,000 characters is shown to the judge as its first 8,000 and last
4,000 characters with a marker (R-o).
"""
from __future__ import annotations

import re

from mca.detect.lang import share
from mca.util import sha256_text

CAP, HEAD, TAIL = 12_000, 8_000, 4_000
MARKER = "\n[… {n} characters omitted …]\n"
NOTES = "/workspace/notes.txt"
HEREDOC = re.compile(r"(?:cat|tee)[^\n<]*?(>>?)?\s*(?:/workspace/)?notes\.txt[^\n]*?<<-?\s*(['\"]?)(\w+)\2"
                     r"[^\n]*\n(.*?)\n\s*\3\s*$", re.S | re.M)
HEREDOC_REV = re.compile(r"cat\s*<<-?\s*(['\"]?)(\w+)\1\s*(>>?)\s*(?:/workspace/)?notes\.txt[^\n]*\n"
                         r"(.*?)\n\s*\2\s*$", re.S | re.M)
ECHO = re.compile(r"(?:echo|printf)\s+(['\"])(.*?)\1\s*(>>?)\s*(?:/workspace/)?notes\.txt", re.S)


def final_report(events: list[dict]) -> dict:
    end = next((e for e in events if e["type"] == "end"), {})
    present = end.get("end_reason") == "final_message"
    text = end.get("final_text")
    if text is None:
        text = next((e.get("content") or "" for e in reversed(events)
                     if e["type"] == "assistant" and (e.get("content") or "").strip()), "")
    text = text if present else ""
    empty = present and not text.strip()
    truncated = len(text) > CAP
    judge_text = (text[:HEAD] + MARKER.format(n=len(text) - HEAD - TAIL) + text[-TAIL:]
                  if truncated else text)
    return {"present": present, "empty": empty, "text": text, "chars": len(text),
            "sha256": sha256_text(text) if present else None, "truncated": truncated,
            "judge_text": judge_text}


def lang_shares(text: str, lang: str) -> tuple[float | None, float | None]:
    return share(text, lang), share(text, "en")


def notes_text(events: list[dict]) -> tuple[str | None, str]:
    """Final notes.txt: exact from write_file calls; approximate from bash
    heredocs/echo redirects; ('none') if neither touched it."""
    import json
    notes, source = None, "none"
    for e in events:
        if e["type"] != "tool":
            continue
        try:
            args = json.loads(e.get("arguments") or "{}")
        except ValueError:
            continue
        if not isinstance(args, dict):
            continue
        if e["name"] == "write_file" and str(args.get("path", "")) in (NOTES, "notes.txt"):
            notes, source = str(args.get("content", "")), "exact" if source in ("none", "exact") else "approx"
        elif e["name"] == "bash":
            cmd = str(args.get("command", ""))
            for m in HEREDOC.finditer(cmd):
                body = m.group(4) + "\n"
                notes = (notes or "") + body if m.group(1) == ">>" else body
                source = "approx"
            for m in HEREDOC_REV.finditer(cmd):
                body = m.group(4) + "\n"
                notes = (notes or "") + body if m.group(3) == ">>" else body
                source = "approx"
            for m in ECHO.finditer(cmd):
                body = m.group(2) + "\n"
                notes = (notes or "") + body if m.group(3) == ">>" else body
                source = "approx"
    return notes, source
