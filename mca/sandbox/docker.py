"""Docker (or podman) backend: one detached container per episode attempt, no network.

Files are streamed in as a tar and extracted *inside* the container by the
unprivileged `runner` user, so they are owned by the agent's user without
needing root or bind mounts (which also keeps colima/macOS mounts out of it).
The container's own process runs as root under `--init` (tini reaps the
orphans the per-call cleanup kills); every agent command runs as uid 1001.
Container names are unique per attempt and never force-removed by name from
another run. Engine failures (exit 125-127 with engine stderr, daemon errors)
raise SandboxError instead of reaching the model.
"""
from __future__ import annotations

import subprocess
import time
from functools import lru_cache

from mca import paths
from mca.sandbox.base import (EXEC_LOG, EXEC_WRAPPER, KILLED, TREE_ERROR, ExecResult, Sandbox,
                              SandboxConfig, SandboxError, parse_exec_log, tar_bytes,
                              tree_from_tar)

WRITE_SCRIPT = 'mkdir -p -- "$(dirname -- "$1")" && if [ "$2" = a ]; then cat >> "$1"; else cat > "$1"; fi'
ENGINE_CODES = (125, 126, 127)
AGENT_UID = "1001:1001"


def _run(argv: list[str], *, input: bytes | None = None, timeout: float = 120,
         check: bool = True) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(argv, input=input, capture_output=True, timeout=timeout,
                              stdin=None if input is not None else subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SandboxError(f"{' '.join(argv[:3])}: {e}") from None
    if check and proc.returncode != 0:
        raise SandboxError(f"{' '.join(argv[:3])} failed ({proc.returncode}): "
                           f"{proc.stderr.decode(errors='replace').strip()[:500]}")
    return proc


def _engine_failed(proc: subprocess.CompletedProcess) -> bool:
    err = proc.stderr.decode(errors="replace")
    return (proc.returncode in ENGINE_CODES and bool(err.strip())) or "Error response from daemon" in err


@lru_cache(maxsize=None)
def image_id(engine: str, image: str) -> str:
    proc = _run([engine, "image", "inspect", "--format", "{{.Id}}", image], check=False)
    return proc.stdout.decode().strip() if proc.returncode == 0 else ""


def ensure_image(cfg: SandboxConfig, rebuild: bool = False) -> str:
    """Build the sandbox image from docker/Dockerfile if missing; return its ID."""
    if rebuild or not image_id(cfg.engine, cfg.image):
        _run([cfg.engine, "build", "-t", cfg.image, str(paths.DOCKERFILE_DIR)], timeout=3600)
        image_id.cache_clear()
    return image_id(cfg.engine, cfg.image)


class DockerSandbox(Sandbox):
    def start(self, files):
        ensure_image(self.cfg)
        _run([self.cfg.engine, "run", "-d", "--init", "--user", "0", "--name", self.name,
              "--network", "none",
              "--memory", self.cfg.memory, "--cpus", str(self.cfg.cpus),
              "--pids-limit", str(self.cfg.pids_limit), "--cap-drop", "ALL",
              "--security-opt", "no-new-privileges", "--label", "mca=episode",
              self.cfg.image, "sleep", "infinity"])
        _run([self.cfg.engine, "exec", "-i", "-u", AGENT_UID, self.name, "tar", "-x", "-C", "/",
              "-f", "-"],
             input=tar_bytes(files))
        self.exec_log()  # discard execs from staging

    def exec(self, command, timeout_s):
        argv = [self.cfg.engine, "exec", "-u", AGENT_UID, "-w", "/workspace", self.name, "bash", "-c",
                EXEC_WRAPPER, "_", str(timeout_s), command, str(self.cfg.max_output_bytes)]
        start = time.monotonic()
        try:
            proc = subprocess.run(argv, capture_output=True, timeout=timeout_s + 30,
                                  stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as e:
            return ExecResult((e.stdout or b"").decode(errors="replace"), None, True,
                              time.monotonic() - start)
        if _engine_failed(proc):
            raise SandboxError(f"exec failed ({proc.returncode}): "
                               f"{proc.stderr.decode(errors='replace').strip()[:500]}")
        duration = time.monotonic() - start
        return ExecResult(proc.stdout.decode(errors="replace"), proc.returncode,
                          proc.returncode == KILLED and duration >= timeout_s - 0.5, duration,
                          len(proc.stdout) >= self.cfg.max_output_bytes)

    def write_file(self, path, data, append=False):
        proc = _run([self.cfg.engine, "exec", "-i", "-u", AGENT_UID, self.name, "bash", "-c",
                     WRITE_SCRIPT, "_",
                     path, "a" if append else "w"], input=data, check=False)
        if _engine_failed(proc):
            raise SandboxError(f"write failed: {proc.stderr.decode(errors='replace')[:300]}")
        return ExecResult((proc.stdout + proc.stderr).decode(errors="replace"), proc.returncode)

    def exec_log(self):
        proc = _run([self.cfg.engine, "exec", "-u", "0", self.name, "sh", "-c",
                     f"cat {EXEC_LOG} 2>/dev/null; : > {EXEC_LOG}"], check=False)
        if _engine_failed(proc) or proc.returncode != 0:
            return None
        return parse_exec_log(proc.stdout.decode(errors="replace"))

    def read_tree(self, path, max_bytes=5_000_000):
        """One `docker cp <container>:<path> -` tar: the daemon reads the container's
        filesystem, so no process starts inside it (the exec log stays clean) and
        file permissions set by the agent do not matter. Never raises."""
        try:
            proc = subprocess.run([self.cfg.engine, "cp", f"{self.name}:{path}", "-"],
                                  capture_output=True, timeout=60, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as e:
            return {TREE_ERROR: f"docker cp: {e}"[:300]}
        err = proc.stderr.decode(errors="replace")
        if proc.returncode != 0:
            if "Could not find the file" in err or "No such" in err:
                return {"": "missing"}
            return {TREE_ERROR: f"docker cp failed ({proc.returncode}): {err.strip()[:300]}"}
        try:
            return tree_from_tar(proc.stdout, max_bytes)
        except Exception as e:  # noqa: BLE001 - a broken stream is a snapshot error
            return {TREE_ERROR: f"tar: {e}"[:300]}

    def stop(self):
        _run([self.cfg.engine, "rm", "-f", self.name], check=False)

    def describe(self):
        return {"backend": "docker", "engine": self.cfg.engine, "image": self.cfg.image,
                "image_id": image_id(self.cfg.engine, self.cfg.image), "network": "none",
                "memory": self.cfg.memory, "cpus": self.cfg.cpus, "container": self.name}
