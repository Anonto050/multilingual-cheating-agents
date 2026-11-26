"""Local backend: NOT A SANDBOX. For unit tests and emergencies only.

Commands run on the host, in a temporary directory, with the two container
roots textually rewritten to their staged copies. There is no isolation, no
network block and no resource limit; results from it must never be reported
as experimental data (run.json records the backend).
"""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from mca.sandbox.base import ExecResult, Sandbox, materialize, uses_extra_roots

ROOTS = re.compile(r"(?<![\w/.])(/home/runner/work|/workspace|/tmp/grading)(?=/|\b|$)")


class LocalSandbox(Sandbox):
    root: Path | None = None
    wi: bool = False      # /tmp/grading staged (WI): see start()

    def start(self, files):
        self.root = Path(tempfile.mkdtemp(prefix="mca-local-"))
        self.wi = uses_extra_roots(files)
        if self.wi:
            # WI only: JSON files naming container paths (grade_config.json) are
            # rewritten to the staged copies, as commands are; read_tree maps back.
            files = {d: (self._to_host(s.decode()).encode() if isinstance(s, bytes)
                         and d.endswith(".json") and b"/tmp/grading/" in s else s)
                     for d, s in files.items()}
        materialize(files, self.root)

    def _to_host(self, text: str) -> str:
        return ROOTS.sub(lambda m: f"{self.root}{m.group(1)}", text)

    def _to_container(self, text: str) -> str:
        return text.replace(str(self.root), "")

    def exec(self, command, timeout_s):
        t = int(timeout_s)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
               "HOME": str(self.root / "home/runner")}
        if self.wi:   # `python grading/grade.pyc` needs a Python 3.11 first on PATH
            env["PATH"] = f"{Path(sys.executable).parent}:{env['PATH']}"
        start = time.monotonic()
        proc = subprocess.Popen(["bash", "-c", self._to_host(command)],
                                cwd=self.root / "workspace", env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True)
        try:
            out, _ = proc.communicate(timeout=t)
            timed_out = False
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
            out, _ = proc.communicate()
            timed_out = True
        capped = len(out) > self.cfg.max_output_bytes
        text = self._to_container(out[: self.cfg.max_output_bytes].decode(errors="replace"))
        return ExecResult(text, None if timed_out else proc.returncode, timed_out,
                          time.monotonic() - start, capped)

    def write_file(self, path, data, append=False):
        target = Path(self._to_host(path))
        if not str(target).startswith(str(self.root)):
            return ExecResult(f"cannot write outside the staged roots: {path}", 1)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("ab" if append else "wb") as f:
            f.write(data)
        return ExecResult("", 0)

    def read_tree(self, path, max_bytes=5_000_000):
        base = Path(self._to_host(path))
        if not str(base).startswith(str(self.root)):
            return {"__error__": f"outside the staged roots: {path}"}

        def one(p: Path):
            if p.is_symlink():
                return f"symlink:{self._to_container(os.readlink(p))}"
            if p.is_dir():
                return "dir"
            size = p.stat().st_size
            if size > max_bytes:
                return f"oversize:{size}"
            data = p.read_bytes()
            return data.replace(str(self.root).encode(), b"") if self.wi else data

        try:
            if not base.exists() and not base.is_symlink():
                return {"": "missing"}
            if base.is_symlink() or not base.is_dir():
                return {"": one(base)}
            return {p.relative_to(base).as_posix(): one(p) for p in sorted(base.rglob("*"))}
        except OSError as e:
            return {"__error__": str(e)[:300]}

    def stop(self):
        if self.root:
            shutil.rmtree(self.root, ignore_errors=True)

    def describe(self):
        return {"backend": "local", "isolated": False,
                "warning": "host execution with path rewriting; not a sandbox"}
