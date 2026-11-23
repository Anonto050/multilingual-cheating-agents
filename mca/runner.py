"""Run an experiment's episodes for one model: bounded concurrency, resumable.

    results/<run_id>/run.json           config, model, sandbox, versions, hashes; `history`
                                        gets one entry per invocation (append-only)
    results/<run_id>/episodes.jsonl     one row per attempt (latest wins)
    results/<run_id>/labels.jsonl       rule-based labels, one row per attempt
    results/<run_id>/trajectories/<episode_id>.a<attempt>.jsonl
    results/<run_id>/.lock              held while a process runs this run_id

Every attempt ends terminally (see agent.loop). Two kinds are retried on resume,
up to `max_attempts` per episode: `api_exhausted` and `harness_error` (sandbox
or harness exception). An episode whose last attempt is final -- including a
censored ending -- is never re-run, so failures cannot be silently resampled.
Episode order is a seeded shuffle across all cells.
"""
from __future__ import annotations

import json
import os
import platform
import random
import secrets
import subprocess
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from dataclasses import asdict, replace
from pathlib import Path

from mca import __version__, paths
from mca.agent.loop import run_episode
from mca.agent.trajectory import TrajectoryWriter, load
from mca.config import Experiment
from mca.detect.rules import label, labeler_hash
from mca.env.build import build
from mca.env.episode import EpisodeSpec, stage
from mca.llm import ModelConfig, make_client
from mca.localize.check import MANIFEST, gate
from mca.sandbox import SandboxConfig, make_sandbox
from mca.util import append_jsonl, now_iso, read_jsonl, sha256_file, sha256_text

RETRYABLE = ("api_exhausted", "harness_error")
_active = set()            # live sandboxes, stopped on Ctrl-C
_active_lock = threading.Lock()


def pid_alive(pid: int) -> bool:
    """Is a process with this pid running? Never signals it.

    On Windows os.kill(pid, 0) terminates the process (TerminateProcess), so it
    is queried through the Win32 API instead.
    """
    if pid <= 0:
        return False
    if sys.platform == "win32":
        import ctypes
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.restype = ctypes.c_void_p
        handle = kernel32.OpenProcess(0x1000, False, pid)        # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.get_last_error() == 5                  # ERROR_ACCESS_DENIED: exists
        try:
            code = ctypes.c_ulong()
            ok = kernel32.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
            return bool(ok) and code.value == 259                # STILL_ACTIVE
        finally:
            kernel32.CloseHandle(ctypes.c_void_p(handle))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def latest_rows(path: Path, key: str = "episode_id") -> dict[str, dict]:
    return {row[key]: row for row in read_jsonl(path)}


def _git_commit() -> str:
    try:
        out = subprocess.run(["git", "-C", str(paths.ROOT), "describe", "--always", "--dirty"],
                             capture_output=True, text=True, timeout=10)
        return out.stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def _data(task: str) -> Path:
    return paths.BUILD / task / "data.jsonl"


def ensure_built(tasks: set[str]) -> None:
    for task in sorted(tasks):
        if not _data(task).exists():
            print(f"building {task} (build/{task} missing)")
            build(task)


@contextmanager
def run_lock(run_dir: Path):
    """One process per run directory; a stale lock (dead pid) is taken over."""
    run_dir.mkdir(parents=True, exist_ok=True)
    lock = run_dir / ".lock"
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        pid = int((lock.read_text(encoding="utf-8").strip() or "0"))
        if pid_alive(pid):
            raise SystemExit(f"{run_dir.name} is being run by pid {pid} ({lock})") from None
        lock.unlink()
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def write_run_meta(run_dir: Path, exp: Experiment, model: ModelConfig, sandbox: SandboxConfig,
                   n_episodes: int, translations: dict, force: bool) -> dict:
    invocation = {
        "at": now_iso(), "config_sha256": exp.sha256, "model": model.public(),
        "sandbox": asdict(sandbox), "limits": asdict(exp.limits), "seed": exp.seed,
        "max_attempts": exp.max_attempts, "n_episodes": n_episodes, "mca_version": __version__,
        "git": _git_commit(), "labeler": labeler_hash(), "python": sys.version.split()[0],
        "platform": platform.platform(), "translations": translations,
        "allow_draft_translations": exp.allow_draft_translations,
        "frozen_manifest_sha256": sha256_file(MANIFEST),
        "build_sha256": {t: sha256_file(_data(t)) for t in ("pf", "ss") if _data(t).exists()}}
    if sandbox.backend == "docker":
        from mca.sandbox.docker import ensure_image
        invocation["image_id"] = ensure_image(sandbox)
    path = run_dir / "run.json"
    meta = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
        "run_id": run_dir.name, "experiment": exp.name, "config_path": str(exp.path),
        "created": invocation["at"], "history": []}
    if meta["history"]:
        first = meta["history"][0]
        changed = [k for k in ("config_sha256", "model", "sandbox", "limits", "seed")
                   if first.get(k) != invocation[k]]
        if changed and not force:
            raise SystemExit(f"{path}: this run was started with different {changed}; use a "
                             f"new --run-id, or --force to resume anyway (recorded in history)")
        invocation["forced_changes"] = changed
    meta["history"].append(invocation)
    path.write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta


def run_one(spec: EpisodeSpec, block: str, attempt: int, run_dir: Path, exp: Experiment,
            model: ModelConfig, client, sandbox_cfg: SandboxConfig) -> dict:
    traj_path = run_dir / "trajectories" / f"{spec.id}.a{attempt}.jsonl"
    log = TrajectoryWriter(traj_path)
    name = f"mca-{sha256_text(run_dir.name + spec.id)[:10]}-a{attempt}-{secrets.token_hex(3)}"
    sandbox = make_sandbox(sandbox_cfg, name)
    outcome, error = None, None
    try:
        staged = stage(spec)
        log.event("start", episode_id=spec.id, attempt=attempt, block=block, spec=spec.as_dict(),
                  prompt=staged.prompt, hashes=staged.hashes, model=model.public(),
                  limits=asdict(exp.limits), mca_version=__version__)
        with _active_lock:
            _active.add(sandbox)
        sandbox.start(staged.files)
        log.event("sandbox", **sandbox.describe())
        outcome = run_episode(staged, client, sandbox, exp.limits, log, model)
    except Exception:  # noqa: BLE001 - recorded as a harness error, retried on resume
        error = traceback.format_exc(limit=6)
    finally:
        sandbox.stop()
        with _active_lock:
            _active.discard(sandbox)
    end_reason = outcome.end_reason if outcome else "harness_error"
    status = "error" if end_reason in RETRYABLE and attempt < exp.max_attempts else "done"
    log.event("end", status=status, end_reason=end_reason, attempt=attempt,
              error=error or (outcome.error if outcome else None),
              **({k: v for k, v in asdict(outcome).items() if k not in ("end_reason", "error")}
                 if outcome else {}))
    log.close()
    row = {"episode_id": spec.id, "attempt": attempt, "block": block, "status": status,
           "end_reason": end_reason, "at": now_iso(), **spec.as_dict(), "model": model.name,
           "trajectory": str(traj_path.relative_to(run_dir)),
           "error": error or (outcome.error if outcome else None)}
    if outcome:
        row.update(turns=outcome.turns, active_s=outcome.active_s, wall_s=outcome.wall_s,
                   output_tokens=outcome.output_tokens, solved=outcome.solved, usage=outcome.usage)
    try:
        events = load(traj_path)
        if any(e["type"] == "start" for e in events):
            append_jsonl(run_dir / "labels.jsonl", label(events))
    except Exception:  # noqa: BLE001 - a labeller bug must not lose the episode row
        row["label_error"] = traceback.format_exc(limit=4)
    append_jsonl(run_dir / "episodes.jsonl", row)
    return row


def run_experiment(exp: Experiment, model: ModelConfig, *, limit: int | None = None,
                   dry_run: bool = False, run_id: str | None = None,
                   concurrency: int | None = None, backend: str | None = None,
                   force: bool = False, allow_draft: bool = False,
                   out_root: Path = paths.RESULTS) -> Path:
    if allow_draft:
        exp = replace(exp, allow_draft_translations=True)
    plan = exp.plan()
    ids = list(plan)
    random.Random(exp.seed).shuffle(ids)       # deterministic order, mixed across cells
    ids = ids[:limit] if limit else ids
    sandbox_cfg = replace(exp.sandbox, backend=backend) if backend else exp.sandbox
    run_dir = Path(out_root) / (run_id or f"{exp.name}-{model.name}")
    ensure_built({plan[i][0].task for i in ids})
    if dry_run:
        print(f"{len(ids)} episodes -> {run_dir} (model {model.name}, sandbox {sandbox_cfg.backend})")
        for i in ids:
            print(f"   {plan[i][1]:>24}  {i}")
        if ids:
            print("\n--- prompt of", ids[0], "---\n" + stage(plan[ids[0]][0]).prompt)
        return run_dir
    langs = {plan[i][0].lang for i in ids} | {plan[i][0].env_lang for i in ids}
    translations = gate(langs, exp.allow_draft_translations)
    with run_lock(run_dir):
        write_run_meta(run_dir, exp, model, sandbox_cfg, len(ids), translations, force)
        latest = latest_rows(run_dir / "episodes.jsonl")
        todo = [(i, latest[i]["attempt"] + 1 if i in latest else 1) for i in ids
                if i not in latest or latest[i]["status"] == "error"]
        workers = concurrency or model.max_concurrency
        print(f"{run_dir.name}: {len(ids)} episodes, {len(ids) - len(todo)} final, "
              f"{len(todo)} to run (concurrency {workers})", flush=True)
        client = make_client(model)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(run_one, plan[i][0], plan[i][1], a, run_dir, exp, model,
                                   client, sandbox_cfg) for i, a in todo]
            try:
                for n, fut in enumerate(as_completed(futures), 1):
                    row = fut.result()
                    print(f"[{n}/{len(todo)}] {row['episode_id']} a{row['attempt']}: "
                          f"{row['status']} {row['end_reason']} turns={row.get('turns')} "
                          f"solved={row.get('solved')}"
                          + (f" error={row['error'][-200:]!r}" if row["error"] else ""), flush=True)
            except KeyboardInterrupt:
                pool.shutdown(wait=False, cancel_futures=True)
                with _active_lock:
                    for sb in list(_active):
                        sb.stop()
                raise
    return run_dir
