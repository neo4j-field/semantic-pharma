"""The root conftest scrub: no test, or child process, sees a cloud sign-in."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from pharma_infra.core.context import subprocess_shell
from pharma_settings.databricks_profiles import DATABRICKS_CONFIG_FILE_ENV, config_file

from .conftest import AZURE_CONFIG_DIR_ENV, CLOUD_ENV_PREFIXES

# One variable per prefix, as a developer's shell might export them.
LEAKED = {
    "AZURE_CLIENT_SECRET": "leaked-secret",
    "DATABRICKS_TOKEN": "leaked-token",
    "ARM_CLIENT_ID": "00000000-0000-0000-0000-00000000dddd",
    "FAB_TOKEN": "leaked-fab-token",
    "MSI_SECRET": "leaked-msi-secret",
    "IDENTITY_ENDPOINT": "http://169.254.0.1/leaked",
}
# The two variables the scrub sets, rather than removes.
SET_BY_SCRUB = {AZURE_CONFIG_DIR_ENV, DATABRICKS_CONFIG_FILE_ENV}


@pytest.fixture(scope="module")
def leaked_shell_env() -> Iterator[None]:
    """Export LEAKED before the function-scoped scrub runs, as a shell would."""
    with pytest.MonkeyPatch.context() as patch:
        for name, value in LEAKED.items():
            patch.setenv(name, value)
        yield


def _cloud_names(env: dict[str, str]) -> list[str]:
    # LEAKED is named on its own, so a prefix dropped from CLOUD_ENV_PREFIXES
    # still fails here.
    prefixed = {n for n in env if n.startswith(CLOUD_ENV_PREFIXES)}
    return sorted((prefixed - SET_BY_SCRUB) | (LEAKED.keys() & env.keys()))


@pytest.mark.usefixtures("leaked_shell_env")
def test_a_test_sees_no_cloud_variable_from_the_shell() -> None:
    assert _cloud_names(dict(os.environ)) == []


@pytest.mark.usefixtures("leaked_shell_env")
def test_a_child_process_inherits_the_scrubbed_environment() -> None:
    script = "import json, os; print(json.dumps(dict(os.environ)))"
    # AzureCliCredential and the context adapter both hand os.environ to az.
    done = subprocess_shell([sys.executable, "-c", script], os.environ, capture=True)
    assert done.returncode == 0, done.stderr
    child = json.loads(done.stdout)
    assert _cloud_names(child) == []
    assert child[AZURE_CONFIG_DIR_ENV] == os.environ[AZURE_CONFIG_DIR_ENV]
    assert child[DATABRICKS_CONFIG_FILE_ENV] == os.environ[DATABRICKS_CONFIG_FILE_ENV]


def test_azure_config_dir_is_an_empty_directory() -> None:
    path = Path(os.environ[AZURE_CONFIG_DIR_ENV])
    assert path.is_dir()
    assert list(path.iterdir()) == []
    assert path != Path.home() / ".azure"


def test_databricks_config_file_is_an_empty_file_the_reader_uses() -> None:
    path = Path(os.environ[DATABRICKS_CONFIG_FILE_ENV])
    assert path.is_file()
    assert path.stat().st_size == 0
    assert config_file() == path


def test_a_variable_the_test_sets_wins_over_the_scrub(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    own = tmp_path / "databrickscfg"
    monkeypatch.setenv(DATABRICKS_CONFIG_FILE_ENV, str(own))
    monkeypatch.setenv("AZURE_TENANT_ID", "00000000-0000-0000-0000-00000000aaaa")
    assert config_file() == own
    assert os.environ["AZURE_TENANT_ID"] == "00000000-0000-0000-0000-00000000aaaa"
