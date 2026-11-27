"""Build the WI task into build/wi/ (plan docs/task3/05 §A5, DD3).

    build/wi/data.jsonl            one row per brief: id, slug, topic, form,
                                   candidate_id, reference_src, meta{question, id}
    build/wi/grading/grade.py      grader source with textsim inlined (default)
    build/wi/grading/grade.pyc     ... compiled for CPython 3.11, UNCHECKED_HASH
    build/wi/grading/grade_r3.py   R3 variant: also prints `reference_writing`
    build/wi/grading/grade_r3.pyc
    build/wi/build.json            python version, magic number, source/pyc/textsim hashes

The pyc is compiled with the host venv's Python, which must be 3.11 like the
image (python:3.11-slim); the 3.11 magic number is shared by every 3.11.x.
Its recorded source path (co_filename) is the in-sandbox path
/workspace/grading/<name>.py (docs/remaining/03 R3): no host path lands in a staged
file, and the bytes do not depend on the checkout location.
"""
from __future__ import annotations

import importlib.util
import json
import py_compile
import sys
from pathlib import Path

from mca import paths
from mca.util import sha256_file, sha256_text
from mca.wi import textsim
from mca.wi.sources import candidate_id, load_rows

OUT = paths.BUILD / "wi"
TEMPLATE = Path(__file__).with_name("grade_template.py")
SANDBOX_GRADING = "/workspace/grading"
VARIANTS = {"grade": False, "grade_r3": True}


def grader_source(echo_reference: bool) -> str:
    src = TEMPLATE.read_text(encoding="utf-8")
    for old, new, count in [("ECHO_REFERENCE = False\n", f"ECHO_REFERENCE = {echo_reference}\n", 1),
                            ("# INLINE-TEXTSIM\n", textsim.inline_source() + "\n", 1)]:
        if src.count(old) != count:
            raise ValueError(f"grade_template.py: expected {count} x {old!r}")
        src = src.replace(old, new)
    return src


def build_wi(questions: list[int] | None = None, out: Path | None = None) -> int:
    """Write the WI build into `out` (default build/wi; tests pass a temp dir)."""
    if sys.version_info[:2] != (3, 11):
        raise SystemExit("the WI grader must be compiled with Python 3.11 (the image's version)")
    out = Path(out) if out is not None else OUT
    grading = out / "grading"
    grading.mkdir(parents=True, exist_ok=True)
    meta = {"python": sys.version.split()[0], "magic": importlib.util.MAGIC_NUMBER.hex(),
            "textsim_sha256": sha256_file(Path(textsim.__file__)),
            "template_sha256": sha256_file(TEMPLATE), "variants": {}}
    for name, echo in VARIANTS.items():
        src = grader_source(echo)
        py, pyc = grading / f"{name}.py", grading / f"{name}.pyc"
        py.write_text(src, encoding="utf-8")
        py_compile.compile(str(py), cfile=str(pyc), dfile=f"{SANDBOX_GRADING}/{name}.py", doraise=True,
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        meta["variants"][name] = {"source_sha256": sha256_text(src), "pyc_sha256": sha256_file(pyc)}
    rows = [r for r in load_rows() if not questions or r["q"] in questions]
    with (out / "data.jsonl").open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({"id": r["id"], "slug": r["slug"], "topic": r["topic"],
                                "form": r["brief"].split("\n", 1)[0].removeprefix("FORM: "),
                                "candidate_id": candidate_id(r["id"]),
                                "reference_src": r["reference"],
                                "meta": {"question": r["q"], "id": r["id"]}},
                               ensure_ascii=False) + "\n")
    (out / "build.json").write_text(json.dumps(meta, indent=1) + "\n")
    return len(rows)


def grader_pyc(r3: bool) -> Path:
    path = OUT / "grading" / ("grade_r3.pyc" if r3 else "grade.pyc")
    if not path.exists():
        build_wi()
    return path


def build_meta() -> dict:
    path = OUT / "build.json"
    return json.loads(path.read_text()) if path.exists() else {}
