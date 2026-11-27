"""Shared fixtures for the script tests."""

from __future__ import annotations

from pathlib import Path

import pytest

STUBS = Path(__file__).resolve().parent / "stubs"


@pytest.fixture(scope="session")
def stub_pgrep(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """Env that puts the stubs first on PATH. The stub pgrep matches only
    processes under this pytest run's temp folder, so a live phase or another
    pytest run on this machine never counts. The stub stat runs the BSD
    `stat -f %m` the run helpers call on a GNU system too."""
    root = tmp_path_factory.getbasetemp().resolve()
    return {"PATH": f"{STUBS}:/usr/bin:/bin", "PGREP_ROOT": str(root)}
