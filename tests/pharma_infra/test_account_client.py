"""``account_client`` reads its host and account id from the account profile."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import databricks.sdk
import pytest

from pharma_infra.core.context import InfraConfigError
from pharma_infra.core.databricks import account_client


@dataclass(frozen=True, slots=True)
class FakeAccountClient:
    profile: str
    host: str
    account_id: str


@pytest.fixture(autouse=True)
def fake_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(databricks.sdk, "AccountClient", FakeAccountClient)


def _env(tmp_path: Path, text: str) -> dict[str, str]:
    cfg = tmp_path / "databrickscfg"
    cfg.write_text(text)
    return {
        "DATABRICKS_CONFIG_FILE": str(cfg),
        "DATABRICKS_ACCOUNT_PROFILE": "account",
        "DATABRICKS_HOST": "https://adb-1.azuredatabricks.net",
    }


def test_the_profile_host_wins_over_the_workspace_host(tmp_path: Path) -> None:
    env = _env(
        tmp_path,
        "[account]\nhost = https://accounts.azuredatabricks.net\naccount_id = acc-1\n",
    )
    # fake_sdk makes account_client build a FakeAccountClient.
    client: object = account_client(env)
    assert client == FakeAccountClient(
        profile="account",
        host="https://accounts.azuredatabricks.net",
        account_id="acc-1",
    )


def test_a_missing_account_profile_says_how_to_log_in(tmp_path: Path) -> None:
    env = _env(tmp_path, "[operator]\nhost = https://adb-1.azuredatabricks.net\n")
    with pytest.raises(InfraConfigError) as exc:
        account_client(env)
    assert "has no [account] profile" in str(exc.value)
    assert "databricks auth login --profile account" in str(exc.value)


def test_a_missing_config_file_says_how_to_log_in(tmp_path: Path) -> None:
    env = _env(tmp_path, "")
    env["DATABRICKS_CONFIG_FILE"] = str(tmp_path / "no-such-cfg")
    with pytest.raises(InfraConfigError, match="databricks auth login --profile"):
        account_client(env)


def test_a_malformed_config_file_says_to_fix_it(tmp_path: Path) -> None:
    env = _env(tmp_path, "host = https://no-section\n")
    with pytest.raises(InfraConfigError, match="cannot parse") as exc:
        account_client(env)
    assert "Fix the file" in str(exc.value)
    assert "auth login" not in str(exc.value)


def test_a_profile_without_an_account_id_is_refused(tmp_path: Path) -> None:
    env = _env(tmp_path, "[account]\nhost = https://accounts.azuredatabricks.net\n")
    with pytest.raises(InfraConfigError, match="needs host and account_id"):
        account_client(env)


def test_default_values_do_not_fill_the_account_profile(tmp_path: Path) -> None:
    # The SDK does not merge [DEFAULT] into a named profile, and neither does this.
    env = _env(
        tmp_path,
        "[DEFAULT]\naccount_id = acc-default\n"
        "[account]\nhost = https://accounts.azuredatabricks.net\n",
    )
    with pytest.raises(InfraConfigError, match="needs host and account_id"):
        account_client(env)


def test_an_unset_account_profile_is_refused(tmp_path: Path) -> None:
    env = _env(tmp_path, "")
    env["DATABRICKS_ACCOUNT_PROFILE"] = ""
    with pytest.raises(InfraConfigError, match="DATABRICKS_ACCOUNT_PROFILE"):
        account_client(env)
