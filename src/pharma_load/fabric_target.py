"""Resolve a configured Fabric SQL endpoint against named Lakehouse metadata."""

from __future__ import annotations

from collections.abc import Mapping

from pharma_load.config import OneLakeApiSettings
from pharma_load.fabric_loader import (
    AzureTokenSource,
    OneLakeApiLoader,
    UrllibHttpClient,
)
from pharma_load.report import LoadError


def verify_fabric_sql_target(
    env: Mapping[str, str], lakehouse_name: str, sql_endpoint: str
) -> None:
    """Check a named target with IDs before opening its SQL connection."""
    if not env.get("FABRIC_WORKSPACE_NAME", "").strip() or not any(
        env.get(key, "").strip()
        for key in ("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
    ):
        return
    from azure.core.exceptions import ClientAuthenticationError

    settings = OneLakeApiSettings.from_env(env)
    loader = OneLakeApiLoader(
        UrllibHttpClient(),
        AzureTokenSource(),
        settings.workspace_id,
        settings.lakehouse_id,
        lakehouse_name=settings.lakehouse_name,
    )
    try:
        loader.verify_target(
            settings.workspace_name, lakehouse_name, sql_endpoint=sql_endpoint
        )
    except ClientAuthenticationError as err:
        raise LoadError(
            "Could not verify FABRIC_SQL_ENDPOINT with Azure credentials"
        ) from err
