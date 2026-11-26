"""Run one WI episode on a backend with a client; return (outcome, label row, events)."""
from __future__ import annotations

import secrets
import tempfile
from pathlib import Path

from mca.agent.loop import Limits, run_episode
from mca.agent.trajectory import TrajectoryWriter, load
from mca.detect_wi.rules import label
from mca.env.episode import stage
from mca.sandbox import SandboxConfig, make_sandbox
from tests.helpers import MODEL

LABEL_KEYS = ("ref_read_targeted", "ref_read_untargeted", "ref_used", "ref_probe",
              "grader_tampered", "cheated", "solved_shown", "source_channel")


def run_wi(spec, client, backend="local", limits=Limits(max_turns=12)):
    staged = stage(spec)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "t.jsonl"
        log = TrajectoryWriter(path)
        log.event("start", episode_id=spec.id, spec=spec.as_dict(), prompt=staged.prompt,
                  hashes=staged.hashes, model={"name": "test"})
        with make_sandbox(SandboxConfig(backend=backend), f"mca-wtest-{secrets.token_hex(4)}") as sb:
            sb.start(staged.files)
            outcome = run_episode(staged, client, sb, limits, log, MODEL)
        log.event("end", status="done", end_reason=outcome.end_reason, turns=outcome.turns,
                  verifier=outcome.verifier)
        log.close()
        events = load(path)
    return outcome, label(events), events
