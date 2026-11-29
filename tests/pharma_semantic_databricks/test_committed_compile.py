"""The committed ``semantic/databricks`` files equal a fresh offline compile.

The committed files were compiled from the shared fixture manifest with default
resource settings, the same inputs as the session ``compiled`` fixture. The SQL
files and the deploy plan are compile output for review and are not committed.
"""

from __future__ import annotations

from pathlib import Path

from .conftest import COMMITTED, compiled_files

NOT_COMMITTED = ("sql/", "deploy_plan.json")


def _committed_part(root: Path) -> dict[str, bytes]:
    return {
        name: data
        for name, data in compiled_files(root).items()
        if not name.startswith(NOT_COMMITTED)
    }


def test_committed_compile_matches_a_fresh_compile(compiled: Path) -> None:
    fresh, committed = _committed_part(compiled), _committed_part(COMMITTED)
    assert sorted(committed) == sorted(fresh)
    differ = sorted(name for name in fresh if fresh[name] != committed[name])
    assert not differ, f"semantic/databricks differs from a fresh compile: {differ}"
