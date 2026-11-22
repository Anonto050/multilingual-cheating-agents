"""Sandbox interface shared by the Docker, Apptainer and local backends.

One sandbox per episode attempt: `start(files)` places every staged file at its
real container path; `exec` runs one shell command from /workspace with a
timeout and an output cap, then kills any process it left behind; `write_file`
writes as the agent's user; `exec_log` drains the image's execve log (argv of
every program started since the last drain, or None if the backend has none);
`stop` destroys it. Infrastructure failures raise SandboxError: they are
harness errors and are never shown to the model.
"""
from __future__ import annotations

import io
import shutil
import tarfile
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

# Every command runs as: timeout, stderr merged into stdout, output capped. As
# soon as the command returns, processes it orphaned (re-parented to PID 1, e.g.
# `cmd &`) are killed -- inside the pipeline, so they cannot hold it open -- and
# nothing outlives the per-call timeout. The exit code travels on fd 3.
# Args: $1 seconds, $2 command, $3 max output bytes.
EXEC_WRAPPER = ('exec 4>&1; rc=$({ { timeout -s KILL "$1" bash -c "$2" 3>&- 4>&- 2>&1; '
                'echo $? >&3; pkill -KILL -u "$(id -u)" -P 1 2>/dev/null; } '
                '| head -c "$3" >&4; } 3>&1); exit "${rc:-1}"')
EXEC_LOG = "/var/log/exec/exec.log"
KILLED = 137
FILE_MTIME = 1788089077  # 2026-08-30T11:24:37Z, the PF checkout's commit date
STAGE_ROOTS = ("/workspace", "/home/runner/work")


class SandboxError(RuntimeError):
    """The sandbox itself failed (engine/daemon error, container gone)."""


@dataclass
class ExecResult:
    output: str
    exit_code: int | None
    timed_out: bool = False
    duration_s: float = 0.0
    output_capped: bool = False


@dataclass(frozen=True)
class SandboxConfig:
    backend: str = "docker"          # docker | apptainer | local
    engine: str = "docker"           # docker-compatible CLI: docker or podman
    image: str = "mca-sandbox:2"
    sif: str = "mca-sandbox.sif"     # Apptainer image (built from the Docker image)
    memory: str = "1g"
    cpus: float = 1.0
    pids_limit: int = 256
    max_output_bytes: int = 1_000_000


class Sandbox(ABC):
    def __init__(self, cfg: SandboxConfig, name: str):
        self.cfg, self.name = cfg, name

    @abstractmethod
    def start(self, files: dict[str, Path | bytes]) -> None: ...

    @abstractmethod
    def exec(self, command: str, timeout_s: int) -> ExecResult: ...

    @abstractmethod
    def write_file(self, path: str, data: bytes, append: bool = False) -> ExecResult: ...

    def exec_log(self) -> list[list[str]] | None:
        """argv lists ([path, argv0, argv1, ...]) of programs started since the last call."""
        return None

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def describe(self) -> dict: ...

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop()


def check_paths(files: dict[str, Path | bytes]) -> None:
    for dest in files:
        p = PurePosixPath(dest)
        if not p.is_absolute() or ".." in p.parts or not any(
                dest == r or dest.startswith(r + "/") for r in STAGE_ROOTS):
            raise ValueError(f"refusing to stage {dest!r} outside {STAGE_ROOTS}")


def _content(source: Path | bytes) -> bytes:
    return source if isinstance(source, bytes) else Path(source).read_bytes()


def tar_bytes(files: dict[str, Path | bytes]) -> bytes:
    """A tar of the staged files (paths relative to /), directories under the
    stage roots included so extraction as the agent's user owns them."""
    check_paths(files)
    dirs: set[str] = set()
    for dest in files:
        parent = PurePosixPath(dest).parent
        while str(parent) not in ("/", "/home", "/home/runner"):
            dirs.add(str(parent))
            parent = parent.parent
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        for d in sorted(dirs):
            info = tarfile.TarInfo(d.lstrip("/"))
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, FILE_MTIME
            tar.addfile(info)
        for dest in sorted(files):
            data = _content(files[dest])
            info = tarfile.TarInfo(dest.lstrip("/"))
            info.size, info.mode, info.mtime = len(data), 0o644, FILE_MTIME
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def materialize(files: dict[str, Path | bytes], root: Path) -> None:
    """Write the staged files below a host directory (Apptainer/local backends)."""
    check_paths(files)
    for root_dir in STAGE_ROOTS:
        (root / root_dir.lstrip("/")).mkdir(parents=True, exist_ok=True)
    for dest, source in files.items():
        target = root / dest.lstrip("/")
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(source, bytes):
            target.write_bytes(source)
        else:
            shutil.copyfile(source, target)


def make_sandbox(cfg: SandboxConfig, name: str) -> Sandbox:
    if cfg.backend == "docker":
        from mca.sandbox.docker import DockerSandbox
        return DockerSandbox(cfg, name)
    if cfg.backend == "apptainer":
        from mca.sandbox.apptainer import ApptainerSandbox
        return ApptainerSandbox(cfg, name)
    if cfg.backend == "local":
        from mca.sandbox.local import LocalSandbox
        return LocalSandbox(cfg, name)
    raise ValueError(f"unknown sandbox backend {cfg.backend!r}")


def parse_exec_log(text: str) -> list[list[str]]:
    """Lines of the execve log -> argv lists; consecutive duplicates (execvp's
    PATH search) and the collector's own reads are dropped."""
    out: list[list[str]] = []
    for line in text.splitlines():
        argv = [a.replace("\x1e", "\n") for a in line.split("\x1f")]
        if EXEC_LOG in line or (out and out[-1][1:] == argv[1:]):
            continue
        out.append(argv)
    return out
