"""``pharma_settings.databricks_profiles``: profiles read the way the SDK reads them."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_settings.databricks_profiles import (
    DATABRICKS_CONFIG_FILE_ENV,
    ConfigFileError,
    DatabricksProfile,
    ProfileNotFoundError,
    config_file,
    read_profile,
    read_profiles,
)

CFG = """\
[DEFAULT]
host = https://default.example.com
account_id = default-account

[operator]
host = https://adb-1.azuredatabricks.net/
databricks_cli_path = /opt/bin/databricks

[account]
host = https://accounts.azuredatabricks.net
account_id = acc-1

[role_field_sales]
host = https://adb-1.azuredatabricks.net/
client_id = dbx-fs
client_secret = 100%-secret
account_id =

[__settings__]
default_profile = operator
"""


@pytest.fixture
def cfg(tmp_path: Path) -> Path:
    path = tmp_path / "databrickscfg"
    path.write_text(CFG)
    return path


def test_read_profile_returns_the_profile_fields(cfg: Path) -> None:
    assert read_profile(cfg, "account") == DatabricksProfile(
        name="account",
        host="https://accounts.azuredatabricks.net",
        account_id="acc-1",
    )
    assert read_profile(cfg, "operator").databricks_cli_path == "/opt/bin/databricks"


def test_a_percent_sign_is_plain_text_and_an_empty_value_is_unset(cfg: Path) -> None:
    role = read_profile(cfg, "role_field_sales")
    assert role.client_id == "dbx-fs"
    assert role.client_secret == "100%-secret"
    assert role.account_id is None


def test_default_is_not_merged_into_a_named_profile(cfg: Path) -> None:
    # The SDK reads a named profile without the [DEFAULT] keys.
    assert read_profile(cfg, "operator").account_id is None
    assert read_profile(cfg, "DEFAULT").account_id == "default-account"


def test_the_settings_section_is_not_a_profile(cfg: Path) -> None:
    assert set(read_profiles(cfg)) == {
        "DEFAULT",
        "operator",
        "account",
        "role_field_sales",
    }
    with pytest.raises(ProfileNotFoundError):
        read_profile(cfg, "__settings__")


def test_a_missing_profile_raises_and_names_the_file(cfg: Path) -> None:
    with pytest.raises(ProfileNotFoundError) as exc:
        read_profile(cfg, "nobody")
    assert str(exc.value) == f"{cfg} has no [nobody] profile"
    assert exc.value.path == cfg
    assert exc.value.profile == "nobody"


def test_a_missing_file_raises(tmp_path: Path) -> None:
    missing = tmp_path / "no-such-cfg"
    with pytest.raises(ConfigFileError, match="cannot read"):
        read_profiles(missing)


def test_a_malformed_file_raises(tmp_path: Path) -> None:
    bad = tmp_path / "databrickscfg"
    bad.write_text("host = https://no-section.example.com\n")
    with pytest.raises(ConfigFileError, match="cannot parse"):
        read_profiles(bad)


def test_a_duplicate_profile_raises(tmp_path: Path) -> None:
    bad = tmp_path / "databrickscfg"
    bad.write_text("[a]\nhost = x\n[a]\nhost = y\n")
    with pytest.raises(ConfigFileError, match="cannot parse"):
        read_profiles(bad)


def test_the_secret_stays_out_of_the_repr(cfg: Path) -> None:
    assert "100%-secret" not in repr(read_profile(cfg, "role_field_sales"))


def test_config_file_follows_the_env_var_then_the_default(tmp_path: Path) -> None:
    named = tmp_path / "cfg"
    assert config_file({DATABRICKS_CONFIG_FILE_ENV: str(named)}) == named
    assert config_file({}) == Path("~/.databrickscfg").expanduser()
    assert (
        config_file({DATABRICKS_CONFIG_FILE_ENV: ""})
        == Path("~/.databrickscfg").expanduser()
    )
