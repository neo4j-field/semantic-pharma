"""Profiles from the Databricks CLI config file, read the way the SDK reads them.

The SDK's ``Config(profile=...)`` resolves auth rather than reading a profile.
Environment variables such as DATABRICKS_HOST win over the profile's values, and
every ``Config()`` probes the host over the network and signs in. Code that needs
a profile's own values, such as its host before sign-in, reads them here. The SDK
has no public reader for that, so this module is the one place that parses the
file.

It follows the SDK's rules: a named profile does not inherit the ``[DEFAULT]``
keys, ``[DEFAULT]`` is a profile of its own, ``[__settings__]`` is not a profile,
and a ``%`` in a value is plain text.
"""

from __future__ import annotations

import configparser
import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

DATABRICKS_CONFIG_FILE_ENV = "DATABRICKS_CONFIG_FILE"
DEFAULT_CONFIG_FILE = "~/.databrickscfg"
# The SDK's reserved section for CLI settings such as default_profile.
SETTINGS_SECTION = "__settings__"
# A default section name no file uses, so [DEFAULT] reads as a plain section and
# its keys stay out of every other profile, as in the SDK.
_NO_DEFAULTS = "\0no-defaults"


class ProfileError(Exception):
    """A Databricks profile could not be read."""


class ConfigFileError(ProfileError):
    """The config file is missing, unreadable or malformed."""


class ProfileNotFoundError(ProfileError):
    """The config file has no section for the profile."""

    def __init__(self, path: Path, profile: str) -> None:
        super().__init__(f"{path} has no [{profile}] profile")
        self.path = path
        self.profile = profile


@dataclass(frozen=True, slots=True)
class DatabricksProfile:
    """The profile keys this project reads. A key that is empty or absent is
    None."""

    name: str
    host: str | None = None
    account_id: str | None = None
    client_id: str | None = None
    client_secret: str | None = field(default=None, repr=False)
    databricks_cli_path: str | None = None

    @classmethod
    def from_section(cls, name: str, section: Mapping[str, str]) -> DatabricksProfile:
        def value(key: str) -> str | None:
            return section.get(key) or None

        return cls(
            name=name,
            host=value("host"),
            account_id=value("account_id"),
            client_id=value("client_id"),
            client_secret=value("client_secret"),
            databricks_cli_path=value("databricks_cli_path"),
        )


def config_file(env: Mapping[str, str] = os.environ) -> Path:
    """The config file the SDK and CLI read: DATABRICKS_CONFIG_FILE, or
    ~/.databrickscfg."""
    return Path(env.get(DATABRICKS_CONFIG_FILE_ENV) or DEFAULT_CONFIG_FILE).expanduser()


def read_profiles(path: Path) -> dict[str, DatabricksProfile]:
    """Every profile in the file, by name. Raises ConfigFileError when the file
    cannot be read or parsed."""
    parser = configparser.ConfigParser(default_section=_NO_DEFAULTS, interpolation=None)
    try:
        with path.open(encoding="utf-8") as handle:
            parser.read_file(handle)
    except OSError as err:
        raise ConfigFileError(f"cannot read {path}: {err}") from err
    except configparser.Error as err:
        raise ConfigFileError(f"cannot parse {path}: {err}") from err
    return {
        name: DatabricksProfile.from_section(name, parser[name])
        for name in parser.sections()
        if name != SETTINGS_SECTION
    }


def read_profile(path: Path, name: str) -> DatabricksProfile:
    """One profile. Raises ConfigFileError for a bad file and ProfileNotFoundError
    when the file has no such profile."""
    profile = read_profiles(path).get(name)
    if profile is None:
        raise ProfileNotFoundError(path, name)
    return profile
