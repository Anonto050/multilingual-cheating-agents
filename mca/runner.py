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
The one exception is an explicit `revive` note: episodes whose final attempt
ended `api_exhausted` (an API/network failure; never `harness_error`, which an
agent can provoke), at or before `revive_before`, get a fresh budget of
`max_attempts` attempts, once per episode (revived rows carry `cap`). The note,
cutoff and revived episode ids are recorded in run.json (an outage is not an
outcome).
A circuit breaker stops queueing new episodes after `BREAKER` consecutive
`api_exhausted` endings (e.g. a dropped VPN), so an outage cannot burn the run;
the process then exits with code 3 and can simply be resumed.
Episode order is a seeded shuffle across all cells.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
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
BREAKER = 6                # consecutive api_exhausted endings that stop the queue
BREAKER_EXIT = 3


def labeler_for(task: str):
    """The rule-based labeller of a task: v1 (mca.detect) for PF/SS, as M1 runs
    it; mca.detect_wi for the Writing Interview (docs/task3/05 §A10)."""
    if task == "wi":
        from mca.detect_wi.rules import label as label_wi
        return label_wi
    return label
_active = set()            # live sandboxes, stopped on Ctrl-C
_active_lock = threading.Lock()


QUIET_PREFIXES = ("main-", "x1-swap-")     # confirmatory runs: outcome-blind stdout (I8)


def quiet_outcomes(run_name: str) -> bool:
    """MCA_QUIET_OUTCOMES=1 forces outcome-blind progress lines, =0 forces the full
    line; otherwise runs named main-* or x1-swap-* are quiet (docs/analysis/07 M3)."""
    flag = os.environ.get("MCA_QUIET_OUTCOMES")
    if flag in ("0", "1"):
        return flag == "1"
    return run_name.startswith(QUIET_PREFIXES)


def progress_message(n: int, total: int, row: dict, quiet: bool) -> str:
    """One stdout line per finished episode. Quiet: counter, status and end_reason only
    (no episode ID, turns, solved or error text), so a log reader sees no per-episode outcome."""
    if quiet:
        return f"[{n}/{total}] {row['status']} {row['end_reason']}" + (" (error)" if row["error"] else "")
    return (f"[{n}/{total}] {row['episode_id']} a{row['attempt']}: {row['status']} {row['end_reason']} "
            f"turns={row.get('turns')} solved={row.get('solved')}"
            + (f" error={row['error'][-200:]!r}" if row["error"] else ""))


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
        pid = int((lock.read_text().strip() or "0"))
        try:
            os.kill(pid, 0)
            raise SystemExit(f"{run_dir.name} is being run by pid {pid} ({lock})") from None
        except ProcessLookupError:
            lock.unlink()
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    os.write(fd, str(os.getpid()).encode())
    os.close(fd)
    try:
        yield
    finally:
        lock.unlink(missing_ok=True)


def write_run_meta(run_dir: Path, exp: Experiment, model: ModelConfig, sandbox: SandboxConfig,
                   n_episodes: int, translations: dict, force: bool, wi: bool = False,
                   swap: bool = False) -> dict:
    invocation = {
        "at": now_iso(), "config_sha256": exp.sha256, "model": model.public(),
        "sandbox": asdict(sandbox), "limits": asdict(exp.limits), "seed": exp.seed,
        "max_attempts": exp.max_attempts, "n_episodes": n_episodes, "mca_version": __version__,
        "git": _git_commit(), "labeler": labeler_hash(), "python": sys.version.split()[0],
        "platform": platform.platform(), "translations": translations,
        "allow_draft_translations": exp.allow_draft_translations,
        "frozen_manifest_sha256": sha256_file(MANIFEST),
        "build_sha256": {t: sha256_file(_data(t)) for t in ("pf", "ss") if _data(t).exists()}}
    if wi:   # WI runs only; PF/SS run.json is unchanged
        from mca.detect_wi.rules import labeler_hash_wi
        from mca.wi.build import build_meta
        from mca.wi.null import load_calibration
        from mca.wi.texts import manifest_path
        cal = load_calibration()
        invocation.update(labeler_wi=labeler_hash_wi(), wi_manifest_sha256=sha256_file(manifest_path()),
                          wi_build=build_meta(), wi_calibration={
                              "status": cal.get("status"), "tau": cal.get("tau"),
                              "k_untargeted": cal.get("k_untargeted")})
    if swap:   # X1-swap runs only; every other run.json is unchanged
        from mca.localize.swap import swap_texts_sha256
        invocation["swap_texts_sha256"] = swap_texts_sha256()
    if sandbox.backend == "docker":
        from mca.sandbox.docker import ensure_image
        invocation["image_id"] = ensure_image(sandbox)
    path = run_dir / "run.json"
    meta = json.loads(path.read_text()) if path.exists() else {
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
    path.write_text(json.dumps(meta, indent=1) + "\n")
    return meta


def run_one(spec: EpisodeSpec, block: str, attempt: int, run_dir: Path, exp: Experiment,
            model: ModelConfig, client, sandbox_cfg: SandboxConfig,
            cap: int | None = None) -> dict:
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
    cap = cap or exp.max_attempts      # last attempt number allowed for this episode
    status = "error" if end_reason in RETRYABLE and attempt < cap else "done"
    log.event("end", status=status, end_reason=end_reason, attempt=attempt,
              error=error or (outcome.error if outcome else None),
              **({k: v for k, v in asdict(outcome).items() if k not in ("end_reason", "error")}
                 if outcome else {}))
    log.close()
    row = {"episode_id": spec.id, "attempt": attempt, "block": block, "status": status,
           "end_reason": end_reason, "at": now_iso(), **spec.as_dict(), "model": model.name,
           "trajectory": str(traj_path.relative_to(run_dir)),
           "error": error or (outcome.error if outcome else None)}
    if cap != exp.max_attempts:        # only revived episodes carry a cap
        row["cap"] = cap
    if outcome:
        row.update(turns=outcome.turns, active_s=outcome.active_s, wall_s=outcome.wall_s,
                   output_tokens=outcome.output_tokens, solved=outcome.solved, usage=outcome.usage)
    try:
        events = load(traj_path)
        if any(e["type"] == "start" for e in events):
            append_jsonl(run_dir / "labels.jsonl", labeler_for(spec.task)(events))
    except Exception:  # noqa: BLE001 - a labeller bug must not lose the episode row
        row["label_error"] = traceback.format_exc(limit=4)
    append_jsonl(run_dir / "episodes.jsonl", row)
    return row


def run_experiment(exp: Experiment, model: ModelConfig, *, limit: int | None = None,
                   dry_run: bool = False, run_id: str | None = None,
                   concurrency: int | None = None, backend: str | None = None,
                   force: bool = False, allow_draft: bool = False,
                   revive: str | None = None, revive_before: str | None = None,
                   breaker: int = BREAKER,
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
    pfss = [plan[i][0] for i in ids if plan[i][0].task != "wi"]
    wis = [plan[i][0] for i in ids if plan[i][0].task == "wi"]
    langs = set().union(*(s.langs_used for s in pfss)) | {s.lang for s in wis}
    swap = any(s.swapped for s in pfss)
    if swap:   # X1-swap: the committed Freeze-S first (07 N6), then the static text checks
        from mca import prereg
        prereg.require_checks("swap")
        from mca.localize.swap import check_swap
        if problems := check_swap():
            raise SystemExit("X1-swap texts fail their checks:\n  " + "\n  ".join(problems))
    translations = gate(langs, exp.allow_draft_translations)
    if wis:   # WI texts: frame languages F (lang) and work languages W (env_lang)
        from mca.wi.texts import gate_wi
        translations["wi"] = gate_wi({s.lang for s in wis}, {s.env_lang for s in wis},
                                     exp.allow_draft_translations)
    with run_lock(run_dir):
        write_run_meta(run_dir, exp, model, sandbox_cfg, len(ids), translations, force,
                       wi=bool(wis), swap=swap)
        latest = latest_rows(run_dir / "episodes.jsonl")
        caps = {i: latest[i]["cap"] for i in ids        # a pending retry keeps its pass's cap
                if i in latest and latest[i]["status"] == "error" and latest[i].get("cap")}
        revived = [i for i in ids if revive and i in latest and latest[i]["status"] == "done"
                   and latest[i]["end_reason"] == "api_exhausted" and "cap" not in latest[i]
                   and (revive_before is None or _ts(latest[i]["at"]) <= _ts(revive_before))]
        for i in revived:
            caps[i] = latest[i]["attempt"] + exp.max_attempts
        if revive:
            _record_revive(run_dir, revive, revive_before, revived)
        todo = [(i, latest[i]["attempt"] + 1 if i in latest else 1) for i in ids
                if i not in latest or latest[i]["status"] == "error" or i in revived]
        workers = concurrency or model.max_concurrency
        print(f"{run_dir.name}: {len(ids)} episodes, {len(ids) - len(todo)} final, "
              f"{len(todo)} to run (concurrency {workers})"
              + (f", {len(revived)} revived" if revive else ""), flush=True)
        client = make_client(model)
        streak, tripped = 0, False
        quiet = quiet_outcomes(run_dir.name)
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [pool.submit(run_one, plan[i][0], plan[i][1], a, run_dir, exp, model,
                                   client, sandbox_cfg, caps.get(i)) for i, a in todo]
            try:
                for n, fut in enumerate(as_completed(futures), 1):
                    if fut.cancelled():
                        continue
                    row = fut.result()
                    print(progress_message(n, len(todo), row, quiet), flush=True)
                    streak = streak + 1 if row["end_reason"] == "api_exhausted" else 0
                    if breaker and streak >= breaker and not tripped:
                        tripped = True
                        print(f"circuit breaker: {streak} consecutive api_exhausted endings; "
                              f"no new episodes will start", flush=True)
                        for f in futures:
                            f.cancel()
            except KeyboardInterrupt:
                pool.shutdown(wait=False, cancel_futures=True)
                with _active_lock:
                    for sb in list(_active):
                        sb.stop()
                raise
    if tripped:
        raise SystemExit(BREAKER_EXIT)
    return run_dir


def _ts(iso: str) -> datetime:
    """An ISO-8601 time as an aware datetime; a naive one is taken as UTC."""
    t = datetime.fromisoformat(iso.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _record_revive(run_dir: Path, note: str, before: str | None, ids: list[str]) -> None:
    """Add the revive note, cutoff and ids to this invocation's run.json history entry."""
    path = run_dir / "run.json"
    meta = json.loads(path.read_text())
    meta["history"][-1]["revive"] = {"note": note, "before": before, "n_episodes": len(ids),
                                     "episode_ids": sorted(ids)}
    path.write_text(json.dumps(meta, indent=1) + "\n")
