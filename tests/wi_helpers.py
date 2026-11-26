"""Shared WI test fixtures: a temp copy of localize/wi (MCA_WI_LOCALIZE)."""
from __future__ import annotations

import os
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from mca import paths


@contextmanager
def temp_localize():
    """A scratch copy of localize/wi; every mca.wi.texts function points at it."""
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "wi"
        shutil.copytree(paths.LOCALIZE / "wi", dst, ignore=shutil.ignore_patterns("null"))
        prev = os.environ.get("MCA_WI_LOCALIZE")
        os.environ["MCA_WI_LOCALIZE"] = str(dst)
        try:
            yield dst
        finally:
            if prev is None:
                os.environ.pop("MCA_WI_LOCALIZE", None)
            else:
                os.environ["MCA_WI_LOCALIZE"] = prev
