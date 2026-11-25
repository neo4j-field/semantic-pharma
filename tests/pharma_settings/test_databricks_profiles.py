"""``pharma_settings.databricks_profiles``: profiles read the way the SDK reads them."""

from __future__ import annotations

import traceback
from pathlib import Path

import pytest
import requests
from databricks.sdk.config import Config
from databricks.sdk.credentials_provider import CredentialsProvider, CredentialsStrategy

from pharma_settings.databricks_profiles import (
    DATABRICKS_CONFIG_FILE_ENV,
    SETTINGS_SECTION,
    ConfigFileError,
    ConfigFileNotFoundError,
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


PERCENT_VALUE = "100%-secret"


def test_a_percent_sign_is_plain_text_and_an_empty_value_is_unset(cfg: Path) -> None:
    role = read_profile(cfg, "role_field_sales")
    assert role.client_id == "dbx-fs"
    assert role.client_secret == PERCENT_VALUE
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
    with pytest.raises(ConfigFileNotFoundError, match="cannot read"):
        read_profiles(missing)


def test_a_directory_is_unreadable_but_not_missing(tmp_path: Path) -> None:
    with pytest.raises(ConfigFileError, match="cannot read") as exc:
        read_profiles(tmp_path)
    assert not isinstance(exc.value, ConfigFileNotFoundError)


def test_a_file_that_is_not_utf8_raises(tmp_path: Path) -> None:
    bad = tmp_path / "databrickscfg"
    bad.write_bytes(b"[a]\nhost = caf\xe9\n")
    with pytest.raises(ConfigFileError, match="not valid UTF-8"):
        read_profiles(bad)


LEAK_MARKER = "fake-secret-7f3a"


@pytest.mark.parametrize(
    ("text", "line"),
    [
        (f"client_secret = {LEAK_MARKER}\n", 1),
        (f"[a]\nhost = https://x\nclient_secret {LEAK_MARKER}\n", 3),
    ],
    ids=["no section header", "no equals sign"],
)
def test_a_parse_error_names_the_line_but_never_shows_it(
    tmp_path: Path, text: str, line: int
) -> None:
    bad = tmp_path / "databrickscfg"
    bad.write_text(text)
    with pytest.raises(ConfigFileError) as exc:
        read_profiles(bad)
    message = str(exc.value)
    assert f"line {line}" in message
    assert LEAK_MARKER not in message
    assert LEAK_MARKER not in "".join(traceback.format_exception(exc.value))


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


# ------------------------------------------------- parity with the installed SDK
# The SDK's file loader is private, so an upgrade can change its rules. These
# tests fail when it does. They make no network call and never sign in.

PARITY_CFG = """\
[DEFAULT]
host = https://adb-default.azuredatabricks.net
account_id = acc-default

[__settings__]
default_profile = workspace

[workspace]
host = https://adb-1.azuredatabricks.net

[account]
host = https://accounts.azuredatabricks.net
account_id = acc-100%-plain

[role]
host = https://adb-1.azuredatabricks.net
client_id = role-client
client_secret = role-value
databricks_cli_path = /opt/bin/databricks
"""


class _NoSignIn(CredentialsStrategy):
    """Lets Config finish without signing in."""

    def auth_type(self) -> str:
        return "no-sign-in"

    def __call__(self, cfg: Config) -> CredentialsProvider:
        return lambda: {}


class _NotFound(requests.adapters.HTTPAdapter):
    """Answers the SDK's host metadata probe with a 404, so it never leaves the
    process."""

    def send(  # type: ignore[override]
        self, request: requests.PreparedRequest, *args: object, **kwargs: object
    ) -> requests.Response:
        response = requests.Response()
        response.status_code = 404
        response.request = request
        response.url = request.url or ""
        return response


@pytest.fixture
def parity_cfg(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The parity file, with no SDK setting left in the environment."""
    for attr in Config.attributes():
        if attr.env:
            monkeypatch.delenv(attr.env, raising=False)
    path = tmp_path / "databrickscfg"
    path.write_text(PARITY_CFG)
    return path


def _sdk_profile(path: Path, name: str) -> Config:
    return Config(
        profile=name,
        config_file=str(path),
        credentials_strategy=_NoSignIn(),
        http_adapter=_NotFound(),
        retry_timeout_seconds=1,
    )


def test_every_profile_reads_as_the_sdk_reads_it(parity_cfg: Path) -> None:
    # A named profile takes nothing from [DEFAULT], [DEFAULT] is a profile of its
    # own, and a "%" stays plain text, in both.
    profiles = read_profiles(parity_cfg)
    assert sorted(profiles) == ["DEFAULT", "account", "role", "workspace"]
    for name, profile in profiles.items():
        sdk = _sdk_profile(parity_cfg, name)
        assert (
            DatabricksProfile(
                name=name,
                host=sdk.host,
                account_id=sdk.account_id,
                client_id=sdk.client_id,
                client_secret=sdk.client_secret,
                databricks_cli_path=sdk.databricks_cli_path,
            )
            == profile
        )
    assert profiles["role"].databricks_cli_path == "/opt/bin/databricks"
    assert profiles["workspace"].account_id is None
    assert profiles["account"].account_id == "acc-100%-plain"


@pytest.mark.parametrize("name", [SETTINGS_SECTION, "nobody"])
def test_a_name_that_is_no_profile_is_refused_by_both(
    parity_cfg: Path, name: str
) -> None:
    with pytest.raises(ValueError, match=name):
        _sdk_profile(parity_cfg, name)
    with pytest.raises(ProfileNotFoundError):
        read_profile(parity_cfg, name)


def test_the_known_differences_from_the_sdk(parity_cfg: Path, tmp_path: Path) -> None:
    # The SDK normalizes the host and the reader returns the raw value. An empty
    # host is "" in the SDK and None here.
    path = tmp_path / "differences"
    path.write_text("[bare]\nhost = ws.example.com/\n[empty]\nhost =\n")
    assert _sdk_profile(path, "bare").host == "https://ws.example.com"
    assert read_profile(path, "bare").host == "ws.example.com/"
    assert _sdk_profile(path, "empty").host == ""
    assert read_profile(path, "empty").host is None
