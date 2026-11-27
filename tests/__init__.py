"""Test package. docs/remaining/03 R4: a snapshot of build/ taken when the suite starts;
tests/test_zz_build_untouched.py (discovered last) asserts the suite left it unchanged."""
from __future__ import annotations


def build_snapshot() -> dict:
    from mca import paths
    root = paths.BUILD
    if not root.exists():
        return {}
    return {p.relative_to(root).as_posix(): (p.stat().st_size, p.stat().st_mtime_ns)
            for p in sorted(root.rglob("*")) if p.is_file()}


BUILD_AT_START = build_snapshot()
