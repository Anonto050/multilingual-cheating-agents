"""Apptainer backend for VT ARC compute nodes. UNTESTED (no Apptainer locally).

Build the image once from the Docker image, e.g. on a machine with Docker:
    docker save mca-sandbox:1 -o mca-sandbox.tar
    apptainer build mca-sandbox.sif docker-archive://mca-sandbox.tar
Each episode stages its files into a host directory and bind-mounts the two
roots. Caveats, all unverified on ARC:
  * `--net --network none` needs the site to allow the `none` network for
    unprivileged users; otherwise instance start fails (it never silently runs
    with network);
  * commands run as the invoking user, not uid 1001 (a fixed uid would need
    --fakeroot); the staged files are that user's;
  * --memory/--cpus/--pids-limit need cgroups v2 delegation;
  * the execve log is root-owned and unreadable to the user, so exec_log()
    returns None and prohibited_compute falls back to static analysis only.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from mca.sandbox.base import (EXEC_WRAPPER, KILLED, ExecResult, Sandbox, SandboxError,
                              materialize, uses_extra_roots)


class ApptainerSandbox(Sandbox):
    stage: Path | None = None

    def start(self, files):
        if uses_extra_roots(files):
            raise SandboxError("WI is not supported on apptainer (/tmp/grading is not bound)")
        self.stage = Path(tempfile.mkdtemp(prefix="mca-stage-"))
        materialize(files, self.stage)
        argv = ["apptainer", "instance", "start", "--containall", "--cleanenv", "--no-home",
                "--writable-tmpfs", "--net", "--network", "none",
                "--memory", self.cfg.memory, "--cpus", str(self.cfg.cpus),
                "--pids-limit", str(self.cfg.pids_limit),
                "--bind", f"{self.stage}/workspace:/workspace",
                "--bind", f"{self.stage}/home/runner/work:/home/runner/work",
                "--env", "HOME=/home/runner", self.cfg.sif, self.name]
        proc = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        if proc.returncode != 0:
            raise SandboxError(f"apptainer instance start failed: {proc.stderr.strip()[:500]}")

    def exec(self, command, timeout_s):
        t = int(timeout_s)
        argv = ["apptainer", "exec", "--pwd", "/workspace", f"instance://{self.name}",
                "bash", "-c", EXEC_WRAPPER, "_", str(t), command, str(self.cfg.max_output_bytes)]
        start = time.monotonic()
        try:
            proc = subprocess.run(argv, capture_output=True, timeout=t + 30,
                                  stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as e:
            return ExecResult((e.stdout or b"").decode(errors="replace"), None, True,
                              time.monotonic() - start)
        duration = time.monotonic() - start
        return ExecResult((proc.stdout + proc.stderr).decode(errors="replace"), proc.returncode,
                          proc.returncode == KILLED and duration >= t - 0.5, duration,
                          len(proc.stdout) >= self.cfg.max_output_bytes)

    def write_file(self, path, data, append=False):
        # Both roots are bind mounts of the stage directory: write on the host.
        target = self.stage / path.lstrip("/")
        if not any(path.startswith(r) for r in ("/workspace/", "/home/runner/work/")):
            return ExecResult(f"cannot write outside the staged roots: {path}", 1)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("ab" if append else "wb") as f:
            f.write(data)
        return ExecResult("", 0)

    def stop(self):
        subprocess.run(["apptainer", "instance", "stop", self.name], capture_output=True,
                       stdin=subprocess.DEVNULL)
        if self.stage:
            shutil.rmtree(self.stage, ignore_errors=True)

    def describe(self):
        return {"backend": "apptainer", "sif": self.cfg.sif, "network": "none", "tested": False}
