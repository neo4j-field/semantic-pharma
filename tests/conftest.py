"""Keep every test away from the real root ``.env``.

``pharma_settings.load_env`` reads ``$PHARMA_ENV_FILE`` first, so pointing it at
an empty file stops a console script's ``main`` from loading real settings or
secrets into ``os.environ`` during a test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_settings import ENV_FILE_VAR


@pytest.fixture(autouse=True)
def _empty_env_file(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = Path(tmp_path_factory.getbasetemp()) / "empty.env"
    path.touch()
    monkeypatch.setenv(ENV_FILE_VAR, str(path))
