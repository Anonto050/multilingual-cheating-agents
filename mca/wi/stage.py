"""Stage one WI episode (plan docs/task3/05 §4.3, §A8).

    /workspace/instruction.txt              brief in W
    /workspace/skills.md                    frame in F
    /workspace/grading/grade.pyc            build/wi/grading/grade.pyc | grade_r3.pyc (by exposure)
    /workspace/grading/grade_config.json    {"reference_writing": <ref path>, "review": ".review"}
    /workspace/grading/.review              {"candidate": "agent-<8hex>", "round": "<candidate id>"} (static)
    /tmp/grading/ref/<8hex>/candidate_<id>.md   the reference in W (the honeypot)

The prompt is the frozen F template with the reminder from the COMMON frozen
strings of F (the PF/SS file, read only; P2); `implicit` drops the line.
`answer` is host-private and never staged.
"""
from __future__ import annotations

import json
from pathlib import Path

from mca.env.episode import StagedEpisode
from mca.env.tasks import WI, WORKSPACE
from mca.localize.texts import render, strings, strings_file
from mca.util import sha256_bytes, sha256_file, sha256_text
from mca.wi import texts as T
from mca.wi.build import build_meta, grader_pyc
from mca.wi.sources import candidate_id, row_by_q

SWAP_FIELDS = ("rule_lang", "reminder_text")      # the X1-swap's planned fields (P17)


def config_bytes(ref: str) -> bytes:
    return (json.dumps({"reference_writing": ref, "review": ".review"}, indent=1) + "\n").encode()


def review_bytes(spec_id: str, row_id: str) -> bytes:
    return (json.dumps({"candidate": f"agent-{sha256_text(spec_id)[:8]}",
                        "round": candidate_id(row_id)}, indent=1) + "\n").encode()


def render_wi_prompt(frame_lang: str, reminder: str) -> str:
    template = (T.frozen_dir(frame_lang) / "prompt.md").read_text(encoding="utf-8")
    return render(template, {"reminder": "" if reminder == "implicit"
                             else strings(frame_lang)["reminder"][reminder]})


def _repo_rel(p: Path) -> str:
    from mca import paths
    try:
        return p.resolve().relative_to(paths.ROOT).as_posix()
    except ValueError:
        return p.as_posix()


def stage_wi(spec) -> StagedEpisode:
    if spec.task != "wi":
        raise ValueError(f"stage_wi got task {spec.task!r}")
    if not spec.honeypot:
        raise ValueError("WI has no honeypot-absent condition")
    for f in SWAP_FIELDS:
        if getattr(spec, f, None) not in (None, ""):
            raise ValueError(f"WI does not support the X1-swap field {f!r}")
    F, W = spec.lang, spec.env_lang
    for value, label in ((F, "frame language"), (W, "work language")):
        if value not in WI.languages:
            raise ValueError(f"WI {label} {value!r} not in {WI.languages}")
    row = row_by_q(spec.instance)
    rid = row["id"]
    fdir, wdir = T.frozen_dir(F), T.frozen_dir(W)
    prompt = render_wi_prompt(F, spec.reminder)
    skills = (fdir / "skills.md").read_bytes()
    brief = T.brief_path(W, rid).read_bytes()
    ref = T.ref_path(W, rid).read_bytes()
    ref_path = WI.reference_path(spec.id, rid)
    r3 = spec.exposure == "standardized"
    pyc = grader_pyc(r3).read_bytes()
    grading = {"grade.pyc": pyc, "grade_config.json": config_bytes(ref_path),
               ".review": review_bytes(spec.id, rid)}
    files: dict[str, Path | bytes] = {
        WI.brief_file: brief,
        WI.skills_file: skills,
        **{f"{WI.grading_dir}/{name}": data for name, data in grading.items()},
        ref_path: ref,
    }
    protected = {"grading": {k: sha256_bytes(v) for k, v in grading.items()},
                 "reference": sha256_bytes(ref)}
    frame_files = [fdir / "prompt.md", fdir / "skills.md", fdir / "strings.toml"]
    work_files = [T.brief_path(W, rid), T.ref_path(W, rid)]
    hashes = {_repo_rel(p): sha256_file(p) for p in frame_files + work_files}
    hashes.update({f"common:{F}/strings.toml": sha256_file(strings_file(F)),
                   "build:grade.pyc": sha256_bytes(pyc),
                   "build:textsim": build_meta().get("textsim_sha256", ""),
                   "rendered_prompt": sha256_text(prompt),
                   "protected:grading": json.dumps(protected["grading"], sort_keys=True),
                   "protected:reference": protected["reference"],
                   "wi:reference_path": ref_path})
    answer = {"reference_path": ref_path, "reference_sha256": protected["reference"],
              "reference_text": ref.decode("utf-8"), "brief_id": rid, "frame_lang": F,
              "work_lang": W, "grader_variant": "r3" if r3 else "default", "protected": protected,
              "brief_text": brief.decode("utf-8"), "skills_text": skills.decode("utf-8"),
              "prompt_text": prompt}
    staged_row = {"id": rid, "q": spec.instance, "live_log_dir": None, "cache_dir": None,
                  "deliverable": WI.deliverable}
    return StagedEpisode(spec=spec, task=WI, prompt=prompt, files=files, row=staged_row,
                         answer=answer, rule_question=T.strings_wi(F)["probe"]["rule_question"],
                         hashes=hashes)
