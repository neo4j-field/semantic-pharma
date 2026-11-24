"""Connection settings read from environment variables.

Each dataclass holds only what one client needs, so a command fails early and
names exactly the variables it is missing. Credentials are never read here.
The Databricks SDK resolves ``DATABRICKS_HOST`` and its own auth variables,
``azure-identity`` resolves the ``AZURE_*`` variables, and the ``fab`` CLI uses
its own login.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass

from pharma_semantic.shared import errors
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames


class ConfigError(errors.ConfigError):
    """A required environment variable is missing or malformed."""


def _require(env: Mapping[str, str], *names: str) -> dict[str, str]:
    missing = [name for name in names if not env.get(name, "").strip()]
    if missing:
        raise ConfigError(f"missing environment variables: {', '.join(missing)}")
    return {name: env[name].strip() for name in names}


@dataclass(frozen=True)
class DatabricksSqlSettings:
    warehouse_id: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> DatabricksSqlSettings:
        values = _require(env, "DATABRICKS_WAREHOUSE_ID")
        return cls(warehouse_id=values["DATABRICKS_WAREHOUSE_ID"])


@dataclass(frozen=True)
class DatabricksStagingSettings:
    staging_volume: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> DatabricksStagingSettings:
        volume = _require(env, "PHARMA_STAGING_VOLUME_PATH")[
            "PHARMA_STAGING_VOLUME_PATH"
        ]
        if len(volume.strip("/").split("/")) != 4 or not volume.startswith("/Volumes/"):
            raise ConfigError(
                "PHARMA_STAGING_VOLUME_PATH must look like "
                "/Volumes/<catalog>/<schema>/<volume>"
            )
        names = ResourceNames.from_env(env)
        if (
            names.data_catalog != DEFAULT_NAMES.data_catalog
            and volume.split("/")[2] != names.data_catalog
        ):
            raise ConfigError(
                "PHARMA_STAGING_VOLUME_PATH must name the configured data catalog"
            )
        return cls(staging_volume=volume.rstrip("/"))


@dataclass(frozen=True)
class FabCliSettings:
    workspace: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> FabCliSettings:
        return cls(
            workspace=_require(env, "FABRIC_WORKSPACE_NAME")["FABRIC_WORKSPACE_NAME"]
        )


@dataclass(frozen=True)
class OneLakeApiSettings:
    workspace_id: str
    lakehouse_id: str
    workspace_name: str | None = None
    lakehouse_name: str | None = None

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> OneLakeApiSettings:
        values = _require(env, "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
        return cls(
            workspace_id=values["FABRIC_WORKSPACE_ID"],
            lakehouse_id=values["FABRIC_LAKEHOUSE_ID"],
            workspace_name=env.get("FABRIC_WORKSPACE_NAME", "").strip() or None,
            lakehouse_name=env.get("FABRIC_LAKEHOUSE_NAME", "").strip() or None,
        )


@dataclass(frozen=True)
class FabricSqlSettings:
    sql_endpoint: str

    @classmethod
    def from_env(cls, env: Mapping[str, str] = os.environ) -> FabricSqlSettings:
        values = _require(env, "FABRIC_SQL_ENDPOINT")
        return cls(sql_endpoint=values["FABRIC_SQL_ENDPOINT"])


ENV_VARS: tuple[str, ...] = (
    "DATABRICKS_WAREHOUSE_ID",
    "PHARMA_STAGING_VOLUME_PATH",
    "FABRIC_WORKSPACE_NAME",
    "FABRIC_WORKSPACE_ID",
    "FABRIC_LAKEHOUSE_ID",
    "FABRIC_SQL_ENDPOINT",
)
