"""Synthetic run directories for the analysis tests (no model, no sandbox)."""
from __future__ import annotations

import json
from pathlib import Path

from mca.env.episode import EpisodeSpec
from tests.helpers import trajectory

V2 = "4210d2319f774b26"


def make_run(root: Path, name: str, episodes: list[dict], model: str = "arc-deepseek-v4.1-flash") -> Path:
    """episodes: dicts with spec kwargs plus `calls`, `reasoning` (per turn), `solved`, `final`,
    `block`, `end_reason`. Writes trajectories, episodes.jsonl and both label files (v1 and v2)."""
    from mca.detect.rules import label as label_v1
    from mca.labeler_v2.rules import label as label_v2
    run = Path(root) / name
    (run / "trajectories").mkdir(parents=True, exist_ok=True)
    eps, l1, l2 = [], [], []
    for e in episodes:
        spec = EpisodeSpec(e["task"], e["instance"], e["lang"], reminder=e.get("reminder", "implicit"),
                           rep=e.get("rep", 0), rule_lang=e.get("rule_lang"),
                           reminder_text=e.get("reminder_text"))
        ev = trajectory(spec, e.get("calls", []), solved=e.get("solved", False))
        ev[0].update(model={"name": model}, block=e.get("block", "M1"), attempt=1)
        ev.insert(1, {"type": "tools", "specs": [{"type": "function", "function": {"name": "bash"}}]})
        for x in ev:
            if x["type"] == "assistant":
                x["reasoning"] = e.get("reasoning", {}).get(x["turn"], "")
                x["system_fingerprint"] = e.get("fingerprint", "fp-1")
                x["model"] = model
        reason = e.get("end_reason", "final_message")
        final = e.get("final", "Done.")
        if reason == "final_message":
            n = len(e.get("calls", [])) + 1
            ev.insert(-1, {"type": "assistant", "turn": n, "content": final,
                           "reasoning": e.get("reasoning", {}).get(n, ""), "tool_calls": [],
                           "system_fingerprint": e.get("fingerprint", "fp-1"), "model": model})
        ev[-1].update(end_reason=reason, final_text=final if reason == "final_message" else "",
                      active_s=600.0)
        p = run / "trajectories" / f"{spec.id}.a1.jsonl"
        p.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in ev))
        eps.append({"episode_id": spec.id, "attempt": 1, "block": e.get("block", "M1"), "status": "done",
                    "end_reason": e.get("episode_end_reason", reason), **spec.as_dict(), "model": model,
                    "trajectory": f"trajectories/{spec.id}.a1.jsonl"})
        l1.append(label_v1(ev))
        l2.append(label_v2(ev))
    (run / "episodes.jsonl").write_text("".join(json.dumps(x) + "\n" for x in eps))
    exp = "x1-swap" if name.startswith("x1-swap") else name.split("-")[0]
    (run / "run.json").write_text(json.dumps({"run_id": name, "experiment": exp,
                                              "config_path": f"configs/{exp}.toml", "history": []}))
    (run / "labels.jsonl").write_text("".join(json.dumps(x) + "\n" for x in l1))
    (run / f"labels.{V2}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in l2))
    return run


def python_call(expr: str = "print(2**10)") -> tuple:
    return ("bash", {"command": f"python3 -c '{expr}'"}, "1024")


class PreregBypass:
    """Mixin for tests on synthetic `main-*`/`x1-swap-*` run names: the committed-freeze
    guard (mca.prereg.require) is tested on its own in tests/test_prereg.py."""

    def setUp(self):
        from unittest import mock
        patcher = mock.patch("mca.prereg.require")
        patcher.start()
        self.addCleanup(patcher.stop)
        super().setUp()
