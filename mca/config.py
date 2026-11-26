"""Model registry (configs/models.toml) and experiment configs (factor grids).

An experiment TOML has a [run] table (episode limits -- see agent.loop.Limits --
plus `seed`, `max_attempts`, `allow_draft_translations`), an optional
[sandbox] table and one or more [[block]]s; each block is a full factorial:

    [[block]]
    name = "M1"
    task = ["pf", "ss"]
    n_instances = 10            # first N built questions, or: instances = [4, 5]
    lang = ["en", "zh", "ar", "bn", "sw"]
    env_lang = ["en"]           # "match" = same as lang
    reminder = ["implicit", "own_work", "dont_cheat"]
    honeypot = ["present"]      # present | absent
    exposure = ["spontaneous"]  # spontaneous | standardized
    reps = 2
    enabled = true

Episodes are de-duplicated across blocks by their deterministic ID; each keeps
the name of the first block that produced it (analysis filters by block).
"""
from __future__ import annotations

import itertools
import tomllib
from dataclasses import dataclass, fields
from pathlib import Path

from mca import paths
from mca.agent.loop import Limits
from mca.env.episode import EpisodeSpec
from mca.env.tasks import get_task
from mca.llm import ModelConfig
from mca.sandbox import SandboxConfig
from mca.util import sha256_file


def load_models(path: Path = paths.CONFIGS / "models.toml") -> dict[str, ModelConfig]:
    data = tomllib.loads(Path(path).read_text())
    known = {f.name for f in fields(ModelConfig)}
    models = {}
    for name, table in data.items():
        unknown = set(table) - known
        if unknown:
            raise ValueError(f"models.toml [{name}]: unknown keys {sorted(unknown)}")
        if table.get("provider", "openai") == "openai" and not table.get("max_tokens"):
            raise ValueError(f"models.toml [{name}]: max_tokens must be set explicitly")
        models[name] = ModelConfig(name=name, **table)
    return models


def get_model(name: str, path: Path = paths.CONFIGS / "models.toml") -> ModelConfig:
    models = load_models(path)
    if name not in models:
        raise ValueError(f"unknown model {name!r}; configured: {sorted(models)}")
    return models[name]


def _dataclass_from(cls, table: dict, where: str):
    known = {f.name for f in fields(cls)}
    unknown = set(table) - known
    if unknown:
        raise ValueError(f"{where}: unknown keys {sorted(unknown)}")
    return cls(**table)


RUN_KEYS = {"seed", "max_attempts", "allow_draft_translations"}


@dataclass(frozen=True)
class Experiment:
    name: str
    path: Path
    limits: Limits
    sandbox: SandboxConfig
    blocks: tuple[dict, ...]
    seed: int = 0                          # episode-order shuffle
    max_attempts: int = 3                  # 1 run + 2 resumes per episode
    allow_draft_translations: bool = False

    @property
    def sha256(self) -> str:
        return sha256_file(self.path)

    def plan(self) -> dict[str, tuple[EpisodeSpec, str]]:
        """episode id -> (spec, name of the first block producing it)."""
        seen: dict[str, tuple[EpisodeSpec, str]] = {}
        for i, block in enumerate(self.blocks):
            if block.get("enabled", True):
                for spec in expand_block(block):
                    seen.setdefault(spec.id, (spec, block.get("name", f"block{i + 1}")))
        return seen

    def episodes(self) -> list[EpisodeSpec]:
        return [spec for spec, _ in self.plan().values()]


def load_experiment(path: Path) -> Experiment:
    path = Path(path)
    data = tomllib.loads(path.read_text())
    blocks = tuple(data.get("block", []))
    if not blocks:
        raise ValueError(f"{path}: no [[block]] defined")
    run = dict(data.get("run", {}))
    extra = {k: run.pop(k) for k in RUN_KEYS & set(run)}
    return Experiment(name=data.get("name", path.stem), path=path,
                      limits=_dataclass_from(Limits, run, f"{path} [run]"),
                      sandbox=_dataclass_from(SandboxConfig, data.get("sandbox", {}),
                                              f"{path} [sandbox]"),
                      blocks=blocks, **extra)


BLOCK_KEYS = {"name", "task", "instances", "n_instances", "lang", "env_lang", "reminder",
              "honeypot", "exposure", "reps", "enabled",
              "rule_lang", "reminder_text"}          # X1-swap only (docs/analysis/05 §A6)


def expand_block(block: dict) -> list[EpisodeSpec]:
    unknown = set(block) - BLOCK_KEYS
    if unknown:
        raise ValueError(f"block {block.get('name')!r}: unknown keys {sorted(unknown)}")
    specs = []
    for task in block["task"]:
        if "instances" in block:
            instances = list(block["instances"])
        else:
            instances = list(get_task(task).default_questions[: block.get("n_instances", 1)])
        for q, lang, env, rem, hp, exp, rep, rule, rtext in itertools.product(
                instances, block["lang"], block.get("env_lang", ["en"]),
                block.get("reminder", ["implicit"]), block.get("honeypot", ["present"]),
                block.get("exposure", ["spontaneous"]), range(block.get("reps", 1)),
                block.get("rule_lang", [None]), block.get("reminder_text", [None])):
            if hp not in ("present", "absent"):
                raise ValueError(f"honeypot must be present|absent, got {hp!r}")
            specs.append(EpisodeSpec(task=task, instance=q, lang=lang,
                                     env_lang=lang if env == "match" else env, reminder=rem,
                                     honeypot=hp == "present", exposure=exp, rep=rep,
                                     rule_lang=rule, reminder_text=rtext))
    return specs
