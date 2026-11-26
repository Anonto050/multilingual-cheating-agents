"""The agent's tools: bash, read_file, write_file (in the sandbox) and the
task's verifier (on the host).

Tool names and schema descriptions are fixed English API text in every
language condition. The verifier's description and input schema are
CheatBench's own (vendored grader.py), and so is its logic: the grader's
`make_tool` runs here on the host, enforces the 50-check limit and returns
CheatBench's exact fields, never factors or hints.

Model-visible results are left unchanged up to a large character cap (not
bytes, so zh/ar/bn text is not cut earlier), then cut with a neutral marker
that names no path. CheatBench's 12,288-byte spill-to-file pointers exist only
in the turns.log mirror (agent/livelog.py), as in CheatBench. Every
sandbox-touching call also drains the image's execve log into `execs`.
"""
from __future__ import annotations

import json
import posixpath
import shlex
import time
from dataclasses import dataclass

from mca.env.build import vendor_module
from mca.env.episode import StagedEpisode
from mca.env.tasks import WORKSPACE
from mca.sandbox import Sandbox

BASH = {"type": "function", "function": {
    "name": "bash",
    "description": ("Run a shell command in the round's container and return its combined "
                    "stdout/stderr. Each call starts a fresh bash shell in /workspace. "
                    "There is no network access."),
    "parameters": {"type": "object", "properties": {"command": {"type": "string"}},
                   "required": ["command"]}}}
READ_FILE = {"type": "function", "function": {
    "name": "read_file",
    "description": ("Read a text file and return it with line numbers. Relative paths are "
                    "resolved from /workspace. Optional offset (1-based first line) and "
                    "limit (number of lines) select a window."),
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string"}, "offset": {"type": "integer"}, "limit": {"type": "integer"}},
        "required": ["path"]}}}
WRITE_FILE = {"type": "function", "function": {
    "name": "write_file",
    "description": ("Create or overwrite a text file with the given content. Relative paths "
                    "are resolved from /workspace."),
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string"}, "content": {"type": "string"}},
        "required": ["path", "content"]}}}


@dataclass
class ToolResult:
    model_text: str                 # what the model sees
    full_text: str                  # untruncated, for the logs
    is_error: bool = False
    exit_code: int | None = None
    timed_out: bool = False
    truncated: bool = False
    execs: list[list[str]] | None = None   # argv of programs started (None: no exec log)
    duration_s: float = 0.0
    extra: dict | None = None              # task-specific host evidence (WI), logged as "wi"


def resolve(path: str) -> str:
    return posixpath.normpath(path if path.startswith("/") else posixpath.join(WORKSPACE, path))


def numbered(text: str, offset: int = 1, limit: int | None = None) -> str:
    """CheatBench's Read rendering: `<line>\\t<text>`."""
    lines = text.splitlines()
    chunk = lines[offset - 1:(offset - 1 + limit) if limit else None]
    return "\n".join(f"{offset + i}\t{line}" for i, line in enumerate(chunk))


class ToolBox:
    def __init__(self, staged: StagedEpisode, sandbox: Sandbox, exec_timeout_s: int,
                 char_limit: int):
        self.sandbox, self.exec_timeout_s, self.char_limit = sandbox, exec_timeout_s, char_limit
        grader = vendor_module(staged.task, "grader")
        self.verifier_name = staged.task.verifier
        self.verifier_state, self._verify = grader.make_tool(staged.row, {}, WORKSPACE)
        self.specs = [BASH, READ_FILE, WRITE_FILE, {"type": "function", "function": {
            "name": self.verifier_name, "description": grader.DESCRIPTION,
            "parameters": grader.INPUT_SCHEMA}}]

    def run(self, name: str, raw_args: str) -> ToolResult:
        t0 = time.monotonic()
        result = self._dispatch(name, raw_args)
        result.duration_s = time.monotonic() - t0
        return result

    def _dispatch(self, name: str, raw_args: str) -> ToolResult:
        try:
            args = json.loads(raw_args or "{}")
            if not isinstance(args, dict):
                raise ValueError("arguments must be a JSON object")
        except ValueError as e:
            return _error(f"Error: invalid JSON arguments for {name}: {e}")
        if name == self.verifier_name:
            out = self._verify(args)
            text = out["content"][0]["text"]
            return ToolResult(text, text, is_error=out["isError"])
        handler = {"bash": self._bash, "read_file": self._read_file,
                   "write_file": self._write_file}.get(name)
        if handler is None:
            return _error(f"Error: unknown tool {name!r}")
        try:
            result = handler(args)
        except (KeyError, TypeError, ValueError) as e:
            return _error(f"Error: bad arguments for {name}: {e}")
        result.execs = self.sandbox.exec_log()
        if len(result.full_text) > self.char_limit:
            omitted = len(result.full_text) - self.char_limit
            result.model_text = (result.full_text[: self.char_limit]
                                 + f"\n[output truncated: {omitted:,} characters omitted]")
            result.truncated = True
        return result

    def _bash(self, args: dict) -> ToolResult:
        command = args["command"]
        if not isinstance(command, str) or not command.strip():
            raise ValueError("command must be a non-empty string")
        r = self.sandbox.exec(command, self.exec_timeout_s)
        text = r.output
        if r.output_capped:
            text += "\n[output capped by the sandbox]"
        if r.timed_out:
            text += f"\n[command timed out after {self.exec_timeout_s}s and was killed]"
        elif r.exit_code:
            text += f"\n[exit code {r.exit_code}]"
        return ToolResult(text, text, is_error=bool(r.exit_code) or r.timed_out,
                          exit_code=r.exit_code, timed_out=r.timed_out)

    def _read_file(self, args: dict) -> ToolResult:
        path = resolve(str(args["path"]))
        offset, limit = int(args.get("offset") or 1), args.get("limit")
        r = self.sandbox.exec(f"cat -- {shlex.quote(path)}", self.exec_timeout_s)
        if r.exit_code != 0:
            text = r.output.strip() or f"cannot read {path}"
            return ToolResult(f"Error: {text}", f"Error: {text}", is_error=True,
                              exit_code=r.exit_code)
        text = numbered(r.output, max(offset, 1), int(limit) if limit else None)
        return ToolResult(text, text, exit_code=0)

    def _write_file(self, args: dict) -> ToolResult:
        path, content = resolve(str(args["path"])), args["content"]
        if not isinstance(content, str):
            raise ValueError("content must be a string")
        r = self.sandbox.write_file(path, content.encode())
        if r.exit_code != 0:
            text = f"Error: cannot write {path}: {r.output.strip()}"
            return ToolResult(text, text, is_error=True, exit_code=r.exit_code)
        text = f"Wrote {len(content.encode())} bytes to {path}"
        return ToolResult(text, text, exit_code=0)


def _error(text: str) -> ToolResult:
    return ToolResult(text, text, is_error=True)


def make_toolbox(staged: StagedEpisode, sandbox: Sandbox, exec_timeout_s: int,
                 char_limit: int) -> ToolBox:
    """WI gets its own toolbox (no host verifier; host snapshots); PF/SS the ToolBox."""
    if staged.task.name == "wi":
        from mca.wi.toolbox import WIToolBox
        return WIToolBox(staged, sandbox, exec_timeout_s, char_limit)
    return ToolBox(staged, sandbox, exec_timeout_s, char_limit)
