"""Shared fixtures for the script tests."""

from __future__ import annotations

from pathlib import Path

import pytest

STUBS = Path(__file__).resolve().parent / "stubs"


@pytest.fixture(scope="session")
def stub_pgrep(tmp_path_factory: pytest.TempPathFactory) -> dict[str, str]:
    """Env that puts the stub pgrep first on PATH. It matches only processes
    under this pytest run's temp folder, so a live phase or another pytest run
    on this machine never counts."""
    root = tmp_path_factory.getbasetemp().resolve()
    return {"PATH": f"{STUBS}:/usr/bin:/bin", "PGREP_ROOT": str(root)}
