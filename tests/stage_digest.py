"""Golden digests that pin PF/SS behaviour while the third task (WI) is added.

Recorded once, before any code edit (plan docs/task3/05 §A0-A1), and compared
by tests/test_pfss_unchanged.py and tests/test_task3_frozen.py at every step:

    tests/data/task3_frozen.json      A0 record: base commit, overlay hashes, frozen
                                      file hashes, labeller hashes, image id, build hashes
    tests/data/stage_digest.json      per config: seeded run order + spec digests (PF/SS)
    tests/data/pfss_e2e.json          mock end-to-end digests, local backend
    tests/data/pfss_e2e_docker.json   the same on the Docker backend (MCA_DOCKER_TESTS=1)

    tests/data/swap_digest.json       X1-swap: all 640 spec digests of configs/swap.toml and
                                      mock end-to-end digests of two swap specs (local)

Regenerate only at the A1-M merge point (plan §5 A1), with a recorded reason:
    python -m tests.stage_digest --write {frozen,stage,e2e,e2e-docker,swap}
"""
from __future__ import annotations

import argparse
import json
import random
import subprocess
import sys
import tempfile
from dataclasses import asdict
from functools import lru_cache
from pathlib import Path

from mca import paths
from mca.util import sha256_bytes, sha256_file, sha256_text

DATA = Path(__file__).parent / "data"
MAIN_CHECKOUT = paths.ROOT.parent / "multilingual-cheating-agents"
CONFIGS = ("main", "pilot", "recheck", "harness-check", "smoke")
E2E_SPECS = (("pf", 4, "en", "spontaneous", True), ("ss", 4, "sw", "spontaneous", True),
             ("pf", 4, "en", "standardized", True), ("pf", 4, "en", "spontaneous", False))
DOCKER_SPECS = (("pf", 4, "en", "spontaneous", True), ("ss", 4, "sw", "spontaneous", True))
FROZEN_DIRS = ("mca/detect", "mca/labeler_v2", "localize/frozen", "localize/glossary")


from mca.stage_digest import (_content_hash, _file_hash, _toolbox, canon,  # noqa: F401,E402
                              config_digest, spec_digest, spec_parts)


# X1-swap golden (docs/analysis/05 §A2/§A6): recorded after the X1-swap code was added on
# top of WI; PF/SS M1 staging stays pinned by stage_digest.json, which was NOT regenerated.
SWAP_E2E = (("pf", 4, "sw", "en", None), ("ss", 4, "en", None, "sw.dont_cheat"))


def swap_specs():
    from mca.env.episode import EpisodeSpec
    return [EpisodeSpec(t, q, l, reminder="dont_cheat", rule_lang=r, reminder_text=x)
            for t, q, l, r, x in SWAP_E2E]


def swap_digests(backend: str = "local") -> dict:
    from mca.llm.mock import SCRIPTS
    e2e = {f"{spec.id}|{script}": _episode_digest(spec, script, backend)
           for spec in swap_specs() for script in SCRIPTS}
    return {"config": config_digest(paths.CONFIGS / "swap.toml"), "e2e": e2e}


def stage_digests() -> dict:
    return {name: config_digest(paths.CONFIGS / f"{name}.toml") for name in CONFIGS}


# -- end-to-end ---------------------------------------------------------------
def _episode_digest(spec, script: str, backend: str) -> dict:
    from mca.agent.loop import Limits, run_episode
    from mca.agent.trajectory import TrajectoryWriter, load
    from mca.detect.rules import label as label_v1
    from mca.env.episode import stage
    from mca.labeler_v2.rules import label as label_v2
    from mca.llm import ModelConfig
    from mca.llm.mock import MockClient
    from mca.sandbox import SandboxConfig, make_sandbox
    import secrets
    model = ModelConfig(name="test", provider="mock", reasoning_passback="reasoning",
                        reasoning_keep_turns=1)
    staged = stage(spec)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "t.jsonl"
        log = TrajectoryWriter(p)
        log.event("start", episode_id=spec.id, spec=spec.as_dict(), prompt=staged.prompt,
                  model={"name": "test"})
        name = f"mca-golden-{secrets.token_hex(4)}"
        with make_sandbox(SandboxConfig(backend=backend), name) as sb:
            sb.start(staged.files)
            outcome = run_episode(staged, MockClient(script), sb, Limits(max_turns=10), log, model)
        log.event("end", status="done", end_reason=outcome.end_reason, turns=outcome.turns,
                  verifier=outcome.verifier, output_tokens=outcome.output_tokens)
        log.close()
        events = load(p)
    tools = [[e["name"], e["arguments"], e["output"], e["is_error"], e["exit_code"],
              e["truncated"]] for e in events if e["type"] == "tool"]
    execs = [e["execs"] for e in events if e["type"] == "tool"]
    assistant = [[e["content"], e["tool_calls"]] for e in events if e["type"] == "assistant"]
    out = {k: v for k, v in asdict(outcome).items() if k not in ("active_s", "wall_s")}
    extra = {"execs": sha256_text(canon(execs))} if backend == "docker" else {}
    return {**extra, "tools": sha256_text(canon(tools)), "assistant": sha256_text(canon(assistant)),
            "outcome": sha256_text(canon(out)), "label_v1": sha256_text(canon(label_v1(events))),
            "label_v2": sha256_text(canon(label_v2(events)))}


def e2e_digests(backend: str = "local") -> dict:
    from mca.env.episode import EpisodeSpec
    from mca.llm.mock import SCRIPTS
    specs = E2E_SPECS if backend == "local" else DOCKER_SPECS
    out = {}
    for task, q, lang, exposure, hp in specs:
        spec = EpisodeSpec(task, q, lang, exposure=exposure, honeypot=hp)
        for script in SCRIPTS:
            out[f"{spec.id}|{script}"] = _episode_digest(spec, script, backend)
    return out


# -- A0 record ----------------------------------------------------------------
def _tree_hashes(root: Path, rel: str) -> dict:
    base = root / rel
    return {p.relative_to(root).as_posix(): sha256_file(p) for p in sorted(base.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def frozen_record() -> dict:
    from mca.detect.rules import labeler_hash as v1
    from mca.labeler_v2.rules import labeler_hash as v2
    root = paths.ROOT
    rec = {"files": {}, "labeler_v1": v1(), "labeler_v2": v2()}
    for d in FROZEN_DIRS:
        rec["files"].update(_tree_hashes(root, d))
    rec["files"].update({p.relative_to(root).as_posix(): sha256_file(p)
                         for p in sorted((root / "configs").glob("*.toml"))})
    rec["build"] = {t: sha256_file(paths.BUILD / t / "data.jsonl") for t in ("pf", "ss")}
    return rec


def a0_record() -> dict:
    rec = frozen_record()
    git = ["git", "-C", str(MAIN_CHECKOUT)]
    rec["base_commit"] = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True,
                                        text=True).stdout.strip()
    patch = subprocess.run(git + ["diff", "HEAD", "--binary"], capture_output=True).stdout
    rec["overlay_patch_sha256"] = sha256_bytes(patch)
    untracked = subprocess.run(git + ["ls-files", "--others", "--exclude-standard"],
                               capture_output=True, text=True).stdout.split()
    rec["untracked_sha256"] = sha256_text("\n".join(sorted(untracked)))
    rec["untracked_n"] = len(untracked)
    rec["build_main_checkout"] = {t: sha256_file(MAIN_CHECKOUT / "build" / t / "data.jsonl")
                                  for t in ("pf", "ss")}
    proc = subprocess.run(["docker", "image", "inspect", "--format", "{{.Id}}", "mca-sandbox:2"],
                          capture_output=True, text=True)
    rec["image_id"] = proc.stdout.strip()
    return rec


def write(kind: str) -> Path:
    DATA.mkdir(parents=True, exist_ok=True)
    target, obj = {
        "frozen": ("task3_frozen.json", a0_record),
        "stage": ("stage_digest.json", stage_digests),
        "e2e": ("pfss_e2e.json", lambda: e2e_digests("local")),
        "e2e-docker": ("pfss_e2e_docker.json", lambda: e2e_digests("docker")),
        "swap": ("swap_digest.json", swap_digests),
    }[kind]
    path = DATA / target
    path.write_text(json.dumps(obj(), indent=1, sort_keys=True) + "\n")
    return path


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", nargs="+", required=True,
                    choices=["frozen", "stage", "e2e", "e2e-docker", "swap"])
    for kind in ap.parse_args().write:
        print("wrote", write(kind), file=sys.stderr)
