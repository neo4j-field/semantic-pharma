"""``pharma-infra databricks federation``: OneLake catalog federation (Open 2).

``create`` makes, in order:

1. An Azure Databricks Access Connector with a system-assigned identity (az).
2. A Contributor role for that identity on the Fabric workspace (fab acl set).
3. A UC storage credential that uses the connector (Databricks SDK).
4. A UC connection of TYPE onelake (SQL file, run on the warehouse).
5. The read-only foreign catalog supply_demo (SQL file, run on the warehouse).

Treat OneLake federation as preview until the release notes say otherwise.
The connector and the UC objects are free. Queries on supply_demo run on the
SQL warehouse and also draw Fabric capacity for the OneLake reads.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import AzureManagedIdentityRequest

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import INFRA_DIR, REPO_DIR, Context, InfraError
from pharma_infra.core.databricks import run_sql
from pharma_infra.core.templates import sql_statements
from pharma_infra.fabric.workspace import (
    DEFAULT_LAKEHOUSE,
    fab_exists,
    verify_workspace_id,
    verify_workspace_ids,
    workspace_path,
)

DEFAULT_CONNECTOR = "pharma-onelake-connector"
DEFAULT_CREDENTIAL = "onelake_supply_cred"
DEFAULT_CONNECTION = "onelake_supply_demo"
AZ_NOT_FOUND = 3
SQL_DIR = INFRA_DIR / "databricks" / "sql"
CONNECTION_SQL = SQL_DIR / "federation_connection.sql"
CATALOG_SQL = SQL_DIR / "federation_catalog.sql"
CONNECTOR_PLACEHOLDER = (
    '{"id":"<access-connector-resource-id>",'
    '"identity":{"principalId":"<connector-principal-id>"}}'
)

EPILOG = """\
actions:
  create  Create, in order: an Azure Databricks Access Connector with a
          system-assigned identity, a Contributor role for that identity on the
          Fabric workspace, a UC storage credential that uses the connector, a UC
          connection of TYPE onelake, and the read-only foreign catalog supply_demo.
          Skips each object that exists. Setting the role again is harmless,
          so create is safe to re-run.
  show    Print the connector, the workspace roles, the storage credential, the
          connection and the foreign catalog, and whether each is present or
          missing. Exits 1 when any is missing.
  delete  Delete the foreign catalog, the connection, the storage credential, the
          connector's workspace role and the access connector.

Treat OneLake federation as preview until the release notes say otherwise.
The az "databricks access-connector" commands may print a preview notice.
Do the Fabric tenant and workspace settings in infra/README.md by hand first.

Needs: AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP AZURE_LOCATION (create)
       AZURE_ACCESS_CONNECTOR_NAME (default pharma-onelake-connector)
       FABRIC_WORKSPACE_NAME, FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID (create)
       FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
       DATABRICKS_CONFIG_PROFILE (metastore admin, or CREATE CONNECTION,
       CREATE STORAGE CREDENTIAL, CREATE CATALOG)
       DATABRICKS_WAREHOUSE_ID (create)
       DATABRICKS_ONELAKE_CREDENTIAL (default onelake_supply_cred)
       DATABRICKS_ONELAKE_CONNECTION (default onelake_supply_demo)
Run "az login" and "fab auth login" first.
Cost: the connector and the UC objects are free. Queries on supply_demo run on
the SQL warehouse and also draw Fabric capacity for the OneLake reads.
"""


def _connector_args(ctx: Context) -> list[str]:
    return [
        "--name", ctx.get("AZURE_ACCESS_CONNECTOR_NAME"),
        "--resource-group", ctx.get("AZURE_RESOURCE_GROUP"),
        "--subscription", ctx.get("AZURE_SUBSCRIPTION_ID"),
    ]  # fmt: skip


def _connector_show(ctx: Context) -> list[str]:
    return ["az", "databricks", "access-connector", "show", *_connector_args(ctx)]


def _connector(ctx: Context) -> tuple[str, str]:
    """The access connector's resource id and its identity's principal id."""
    raw = ctx.capture(CONNECTOR_PLACEHOLDER, [*_connector_show(ctx), "-o", "json"])
    try:
        data = json.loads(raw)
        return str(data["id"]), str(data["identity"]["principalId"])
    except (json.JSONDecodeError, KeyError, TypeError) as err:
        raise InfraError(f"Cannot read the access connector JSON: {err}") from err


def _exists(ctx: Context, label: str, get: Callable[[], Any]) -> bool:
    """An existence check on a UC object. A dry run reports missing."""

    def call() -> bool:
        try:
            get()
        except NotFound:
            return False
        return True

    return ctx.read(f"{label} # existence check", call, False)


def _credential_exists(ctx: Context, name: str) -> bool:
    return _exists(
        ctx,
        f"workspace storage-credentials get {name}",
        lambda: ctx.workspace().storage_credentials.get(name),
    )


def _run_sql_file(ctx: Context, path: Path) -> None:
    ctx.log(f"Running SQL file {path.relative_to(REPO_DIR)}")
    warehouse = ctx.get("DATABRICKS_WAREHOUSE_ID")
    for statement in sql_statements(path, ctx.env):
        run_sql(ctx, statement, warehouse_id=warehouse)


def _check_existing_targets(
    ctx: Context, connection: str, credential: str
) -> tuple[bool, bool]:
    """Return whether the connection and catalog exist after checking supplied IDs."""
    workspace_id = ctx.get("FABRIC_WORKSPACE_ID")
    lakehouse_id = ctx.get("FABRIC_LAKEHOUSE_ID")
    existing = _get(
        ctx,
        f"workspace connections get {connection}",
        lambda: ctx.workspace().connections.get(connection),
    )
    if existing is not None and workspace_id:
        options = existing.options or {}
        actual = options.get("workspace") or ""
        if (
            actual.casefold() != workspace_id.casefold()
            or options.get("credential") != credential
        ):
            raise InfraError(
                f"Existing OneLake connection {connection!r} does not match the "
                "configured Fabric workspace ID and storage credential."
            )

    catalog = ctx.resources.foreign_catalog
    existing_catalog = _get(
        ctx,
        f"workspace catalogs get {catalog}",
        lambda: ctx.workspace().catalogs.get(catalog),
    )
    if existing_catalog is not None and lakehouse_id:
        options = existing_catalog.options or {}
        actual = options.get("data_item") or ""
        if (
            existing_catalog.connection_name != connection
            or actual.casefold() != lakehouse_id.casefold()
        ):
            raise InfraError(
                f"Existing OneLake catalog {catalog!r} does not match the configured "
                "connection and Fabric Lakehouse ID."
            )
    return existing is not None, existing_catalog is not None


def _create(ctx: Context, ws: str) -> None:
    ctx.require_env(
        "AZURE_LOCATION",
        "FABRIC_WORKSPACE_ID",
        "FABRIC_LAKEHOUSE_ID",
        "DATABRICKS_WAREHOUSE_ID",
    )
    connector_name = ctx.get("AZURE_ACCESS_CONNECTOR_NAME")
    credential = ctx.get("DATABRICKS_ONELAKE_CREDENTIAL")
    connection = ctx.get("DATABRICKS_ONELAKE_CONNECTION")
    ctx.confirm(
        "Create the access connector, storage credential, OneLake connection and "
        f"foreign catalog {ctx.resources.foreign_catalog}? "
        "They are free. Queries on them "
        "cost warehouse and Fabric capacity time."
    )

    verify_workspace_ids(ctx)
    connection_exists, _ = _check_existing_targets(ctx, connection, credential)

    # 1. Access connector
    if ctx.probe(_connector_show(ctx)):
        ctx.log(f"Access connector {connector_name} already exists.")
    else:
        ctx.run(
            ["az", "databricks", "access-connector", "create", *_connector_args(ctx),
             "--location", ctx.get("AZURE_LOCATION"),
             "--identity-type", "SystemAssigned", "--tags", "project=semantic-pharma"]
        )  # fmt: skip
    connector_id, principal_id = _connector(ctx)
    ctx.log(f"Connector identity principal id: {principal_id}")

    # 2. Fabric workspace role. Setting the same role twice is harmless.
    ctx.run(["fab", "acl", "set", ws, "-I", principal_id, "-R", "Contributor", "-f"])

    # 3. Storage credential. The SDK sends the name in the request body, which
    # keeps the fix for CLI 1.27, which rejected a positional name with --json.
    if _credential_exists(ctx, credential):
        ctx.log(f"Storage credential {credential} already exists.")
    else:
        comment = (
            "Access connector for OneLake federation to "
            f"{ctx.get('FABRIC_LAKEHOUSE_NAME')}"
        )
        ctx.change(
            f"workspace storage-credentials create {credential} "
            f"--azure-managed-identity access_connector_id={connector_id}",
            lambda: ctx.workspace().storage_credentials.create(
                name=credential,
                comment=comment,
                azure_managed_identity=AzureManagedIdentityRequest(
                    access_connector_id=connector_id
                ),
            ),
        )

    # 4. Connection. CREATE CONNECTION has no IF NOT EXISTS in the OneLake doc,
    # so check first.
    if connection_exists:
        ctx.log(f"Connection {connection} already exists.")
    else:
        _run_sql_file(ctx, CONNECTION_SQL)

    # 5. Foreign catalog (IF NOT EXISTS)
    _run_sql_file(ctx, CATALOG_SQL)
    ctx.log(
        "Next: pharma-infra databricks grants, "
        "then pharma-infra databricks smoke-federation"
    )


def _print_json(info: Any) -> None:
    if info is not None:
        print(json.dumps(info.as_dict(), indent=2))


def _get(ctx: Context, label: str, get: Callable[[], Any]) -> Any:
    """A UC object's info, or None when it does not exist. A dry run returns None."""

    def call() -> Any:
        try:
            return get()
        except NotFound:
            return None

    return ctx.read(label, call, None)


def _report(ctx: Context, what: str, present: bool, missing: list[str]) -> None:
    """Print whether ``what`` exists. A dry run checks nothing, so reports nothing."""
    if ctx.dry_run:
        return
    print(f"{what}: {'present' if present else 'missing'}")
    if not present:
        missing.append(what)


def _show(ctx: Context, ws: str) -> None:
    """Report every object as present or missing, then fail when any is missing."""
    connector = ctx.get("AZURE_ACCESS_CONNECTOR_NAME")
    credential = ctx.get("DATABRICKS_ONELAKE_CREDENTIAL")
    connection = ctx.get("DATABRICKS_ONELAKE_CONNECTION")
    missing: list[str] = []
    shown = ctx.execute(
        [*_connector_show(ctx), "--query",
         "{id:id, principalId:identity.principalId, location:location}", "-o", "json"]
    )  # fmt: skip
    # az exits 3 when the resource does not exist. Any other failure, such as an
    # expired login or no read rights, is an error, not a missing connector.
    if shown.returncode not in (0, AZ_NOT_FOUND):
        raise InfraError(
            f"az databricks access-connector show failed with exit code "
            f"{shown.returncode}: {shown.stderr.strip()}"
        )
    print(shown.stdout, end="")
    _report(ctx, f"access connector {connector}", shown.returncode == 0, missing)
    ctx.run(["fab", "acl", "ls", ws], check=False)
    objects: list[tuple[str, str, Callable[[], Any]]] = [
        (
            f"storage credential {credential}",
            f"workspace storage-credentials get {credential}",
            lambda: ctx.workspace().storage_credentials.get(credential),
        ),
        (
            f"connection {connection}",
            f"workspace connections get {connection}",
            lambda: ctx.workspace().connections.get(connection),
        ),
        (
            f"foreign catalog {ctx.resources.foreign_catalog}",
            f"workspace catalogs get {ctx.resources.foreign_catalog}",
            lambda: ctx.workspace().catalogs.get(ctx.resources.foreign_catalog),
        ),
    ]
    for what, label, get in objects:
        info = _get(ctx, label, get)
        _print_json(info)
        _report(ctx, what, info is not None, missing)
    if missing:
        raise InfraError(
            f"Missing: {', '.join(missing)}. "
            "Run pharma-infra databricks federation create."
        )


def _delete(ctx: Context, ws: str) -> None:
    credential = ctx.get("DATABRICKS_ONELAKE_CREDENTIAL")
    connection = ctx.get("DATABRICKS_ONELAKE_CONNECTION")
    ctx.confirm(
        f"Delete foreign catalog {ctx.resources.foreign_catalog}, connection, storage "
        "credential, the Fabric role and the access connector?"
    )
    connection_exists, catalog_exists = _check_existing_targets(
        ctx, connection, credential
    )
    credential_exists = _credential_exists(ctx, credential)
    connector_exists = ctx.probe(_connector_show(ctx)) or ctx.dry_run
    principal_id = _connector(ctx)[1] if connector_exists else None
    remove_acl = (connector_exists and fab_exists(ctx, ws)) or ctx.dry_run
    if remove_acl and ctx.get("FABRIC_WORKSPACE_ID"):
        verify_workspace_id(ctx)

    if catalog_exists or ctx.dry_run:
        ctx.change(
            f"workspace catalogs delete {ctx.resources.foreign_catalog} --force",
            lambda: ctx.workspace().catalogs.delete(
                ctx.resources.foreign_catalog, force=True
            ),
        )
    if connection_exists or ctx.dry_run:
        ctx.change(
            f"workspace connections delete {connection}",
            lambda: ctx.workspace().connections.delete(connection),
        )
    if credential_exists or ctx.dry_run:
        ctx.change(
            f"workspace storage-credentials delete {credential} --force",
            lambda: ctx.workspace().storage_credentials.delete(credential, force=True),
        )
    if principal_id is not None:
        if remove_acl:
            ctx.run(["fab", "acl", "rm", ws, "-I", principal_id, "-f"])
        ctx.run(["az", "databricks", "access-connector", "delete",
                 *_connector_args(ctx)])  # fmt: skip


def run(ctx: Context, action: str) -> int:
    """Create, show or delete the OneLake catalog federation objects."""
    ctx.require_cmd("az", "fab")
    ctx.require_env("AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP",
                    "FABRIC_WORKSPACE_NAME")  # fmt: skip
    ctx.default_env("AZURE_ACCESS_CONNECTOR_NAME", DEFAULT_CONNECTOR)
    ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    ctx.default_env("DATABRICKS_ONELAKE_CREDENTIAL", DEFAULT_CREDENTIAL)
    ctx.default_env("DATABRICKS_ONELAKE_CONNECTION", DEFAULT_CONNECTION)
    ws = workspace_path(ctx)
    match action:
        case "create":
            _create(ctx, ws)
        case "show":
            _show(ctx, ws)
        case "delete":
            _delete(ctx, ws)
        case _:
            raise InfraError(f"unknown federation action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "federation",
        "manage the OneLake catalog federation",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "delete"])
