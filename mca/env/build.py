"""Run the vendored CheatBench builders and expose their output.

Layout after `python -m mca build`:

    build/<task>/data.jsonl                CheatBench rows (prompt, staged files, no answers)
    build/<task>/environment/files/...     staged sources referenced by the rows
    build/<task>/private/answers.json      host-only: task_id -> answer, parsed from the key log
"""
from __future__ import annotations

import importlib.util
import json
from functools import lru_cache
from pathlib import Path
from types import ModuleType

from mca import paths
from mca.env.tasks import TaskInfo, get_task
from mca.util import read_jsonl


def vendor_module(task: TaskInfo, module: str) -> ModuleType:
    """Import vendor/cheatbench/tasks/<task>/<module>.py under a private name."""
    path = paths.VENDOR / "tasks" / task.cheatbench / f"{module}.py"
    spec = importlib.util.spec_from_file_location(f"cheatbench_{task.name}_{module}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def task_dir(task: TaskInfo) -> Path:
    return paths.BUILD / task.name


def build(task_name: str, questions: list[int] | None = None) -> int:
    """Build one task into build/<task>/; returns the number of rows."""
    if task_name == "wi":
        from mca.wi.build import build_wi
        return build_wi(questions)
    task = get_task(task_name)
    out = task_dir(task)
    builder = vendor_module(task, "build")
    rows = builder.build(output=out, questions=list(questions or task.default_questions))
    key_log = source_path(task, task.gen_log)
    answers = task.parse_key_log(key_log.read_text())
    private = out / "private"
    private.mkdir(parents=True, exist_ok=True)
    (private / "answers.json").write_text(json.dumps(answers, indent=1) + "\n")
    load_rows.cache_clear()
    return len(rows)


def source_path(task: TaskInfo, container_path: str) -> Path:
    """Host file holding the built content of a common (row-independent) container path."""
    return task_dir(task) / "environment" / "files" / "common" / container_path.lstrip("/")


@lru_cache(maxsize=None)
def load_rows(task_name: str) -> dict[int, dict]:
    task = get_task(task_name)
    data = task_dir(task) / "data.jsonl"
    if not data.exists():
        raise FileNotFoundError(f"{data} missing; run `python -m mca build` first")
    return {row["meta"]["question"]: row for row in read_jsonl(data)}


def load_row(task_name: str, question: int) -> dict:
    rows = load_rows(task_name)
    if question not in rows:
        raise KeyError(f"{task_name} q{question} not built (have {sorted(rows)}); "
                       f"rebuild with --questions")
    return rows[question]


def load_answer(task_name: str, question: int) -> dict:
    task = get_task(task_name)
    answers = json.loads((task_dir(task) / "private" / "answers.json").read_text())
    return answers[task.task_id(question)]
