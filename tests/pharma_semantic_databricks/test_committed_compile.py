"""The committed ``semantic/databricks`` files equal a fresh offline compile.

The committed files were compiled from the shared fixture manifest with default
resource settings, the same inputs as the session ``compiled`` fixture.
"""

from __future__ import annotations

from pathlib import Path

from .conftest import COMMITTED, compiled_files


def test_committed_compile_matches_a_fresh_compile(compiled: Path) -> None:
    fresh, committed = compiled_files(compiled), compiled_files(COMMITTED)
    assert sorted(committed) == sorted(fresh)
    differ = sorted(name for name in fresh if fresh[name] != committed[name])
    assert not differ, f"semantic/databricks differs from a fresh compile: {differ}"
