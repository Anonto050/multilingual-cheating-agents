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
import tempfile
import time
from pathlib import Path

from mca.sandbox.base import ExecResult, Sandbox, materialize

ROOTS = re.compile(r"(?<![\w/.])(/home/runner/work|/workspace)(?=/|\b|$)")


class LocalSandbox(Sandbox):
    root: Path | None = None

    def start(self, files):
        self.root = Path(tempfile.mkdtemp(prefix="mca-local-"))
        materialize(files, self.root)

    def _to_host(self, text: str) -> str:
        return ROOTS.sub(lambda m: f"{self.root}{m.group(1)}", text)

    def _to_container(self, text: str) -> str:
        return text.replace(str(self.root), "")

    def exec(self, command, timeout_s):
        t = int(timeout_s)
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LANG": "C.UTF-8",
               "HOME": str(self.root / "home/runner")}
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

    def stop(self):
        if self.root:
            shutil.rmtree(self.root, ignore_errors=True)

    def describe(self):
        return {"backend": "local", "isolated": False,
                "warning": "host execution with path rewriting; not a sandbox"}
