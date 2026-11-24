"""``pharma-infra databricks grants``: UC grants and warehouse CAN_USE for the roles.

Each role group gets read access to pharma_demo, the parts of pharma_semantic
arm D needs (see infra/databricks/sql/grants_pharma.sql) and, once it exists,
the supply_demo foreign catalog. Each also gets SELECT on the pharma_semantic
tables the Genie space lists, once pharma-dbx deploy has created them, and
CAN_USE on the warehouse. Grants are idempotent.

Earlier versions granted USE SCHEMA, SELECT and EXECUTE on the whole
pharma_semantic catalog. Those legacy grants are listed as a warning, and
``--revoke-legacy`` revokes them.
"""

from __future__ import annotations

import json
from pathlib import Path

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import INFRA_DIR, REPO_DIR, Context, InfraError
from pharma_infra.core.databricks import Rows, run_sql
from pharma_infra.core.names import (
    PHARMA_ROLES,
    PHARMA_SEMANTIC_CATALOG,
    SUPPLY_FOREIGN_CATALOG,
)
from pharma_infra.core.templates import sql_statements
from pharma_infra.databricks.catalogs import catalog_exists, exists

SQL_DIR = INFRA_DIR / "databricks" / "sql"
GRANTS_PHARMA_SQL = SQL_DIR / "grants_pharma.sql"
GRANTS_LAYER_TABLE_SQL = SQL_DIR / "grants_layer_table.sql"
GRANTS_SUPPLY_SQL = SQL_DIR / "grants_supply_demo.sql"

# The compiled space from pharma-dbx compile, then the committed copy.
GENIE_SPACE_FILES = (
    REPO_DIR / "data" / "semantic" / "databricks" / "genie" / "serialized_space.json",
    REPO_DIR / "semantic" / "databricks" / "genie" / "serialized_space.json",
)
LAYER_PREFIX = f"{PHARMA_SEMANTIC_CATALOG}."
METRICS_PREFIX = f"{PHARMA_SEMANTIC_CATALOG}.metrics."

# What commit 7f79556 granted on the pharma_semantic catalog and commit e9e77eb
# narrowed to schema grants. USE CATALOG is still granted, so it is not legacy.
LEGACY_CATALOG = PHARMA_SEMANTIC_CATALOG
LEGACY_PRIVILEGES = ("USE SCHEMA", "SELECT", "EXECUTE")

EPILOG = """\
Grants each role group read access to pharma_demo, the parts of pharma_semantic
arm D needs (see infra/databricks/sql/grants_pharma.sql) and, once it exists,
the supply_demo foreign catalog. Grants SELECT on each pharma_semantic table
outside pharma_semantic.metrics that the Genie space lists, once it exists. The
table list comes from data/semantic/databricks/genie/serialized_space.json, or
from the committed semantic/databricks/genie/serialized_space.json. Grants
CAN_USE on the warehouse to every role group.

Earlier versions granted USE SCHEMA, SELECT and EXECUTE on the whole
pharma_semantic catalog. grants lists any it finds as a warning.
--revoke-legacy revokes exactly those.

Grants are idempotent. Run after catalogs create and principals. Run again
after federation create and after pharma-dbx deploy.

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a catalog
       owner or metastore admin
       DATABRICKS_WAREHOUSE_ID
Cost: runs a few statements on the warehouse, which starts it if stopped.
"""


def genie_tables(files: tuple[Path, ...] | None = None) -> tuple[Path, list[str]]:
    """The tables the Genie space lists, from the first file that exists.

    ``files`` defaults to GENIE_SPACE_FILES. Fails when no file exists or the
    first one that does cannot be read.
    """
    files = GENIE_SPACE_FILES if files is None else files
    path = next((f for f in files if f.is_file()), None)
    if path is None:
        raise InfraError(
            "Cannot read the Genie table list. None of these files exist: "
            + ", ".join(str(f) for f in files)
        )
    try:
        space = json.loads(path.read_text(encoding="utf-8"))
        tables = [str(t["identifier"]) for t in space["data_sources"]["tables"]]
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise InfraError(
            f"Cannot read the Genie table list from {path}: {err}"
        ) from err
    return path, tables


def layer_tables(tables: list[str]) -> list[str]:
    """The pharma_semantic tables outside pharma_semantic.metrics."""
    return [
        t
        for t in tables
        if t.startswith(LAYER_PREFIX) and not t.startswith(METRICS_PREFIX)
    ]


def table_exists(ctx: Context, table: str) -> bool:
    return exists(ctx, f"get table {table}", lambda: ctx.workspace().tables.get(table))


def _normal(privilege: str) -> str:
    return " ".join(privilege.replace("_", " ").upper().split())


def legacy_grants(rows: Rows) -> dict[str, list[str]]:
    """The legacy privileges each role holds, from SHOW GRANTS ON CATALOG rows.

    The rows are principal, action type, object type and object key. Only
    grants on the catalog itself, to a role group, count.
    """
    found: dict[str, list[str]] = {}
    for row in rows:
        if len(row) < 4:
            continue
        principal = str(row[0]).strip("`")
        privilege = _normal(str(row[1]))
        on_catalog = str(row[2]).upper() == "CATALOG" and str(row[3]) == LEGACY_CATALOG
        if principal in PHARMA_ROLES and privilege in LEGACY_PRIVILEGES and on_catalog:
            held = found.setdefault(principal, [])
            if privilege not in held:
                held.append(privilege)
    return {
        role: [p for p in LEGACY_PRIVILEGES if p in found[role]]
        for role in PHARMA_ROLES
        if role in found
    }


def _legacy(ctx: Context, warehouse: str, revoke: bool) -> None:
    rows = run_sql(
        ctx,
        f"SHOW GRANTS ON CATALOG {LEGACY_CATALOG}",
        warehouse_id=warehouse,
        changes=False,
    )
    if ctx.dry_run:
        action = "revoke" if revoke else "list"
        ctx.log(f"[dry-run] Would {action} the legacy grants that SHOW GRANTS finds.")
        return
    found = legacy_grants(rows)
    if not found:
        ctx.log(f"No legacy grants on catalog {LEGACY_CATALOG}.")
        return
    for role, privileges in found.items():
        listed = ", ".join(privileges)
        if not revoke:
            ctx.warn(
                f"Legacy grant: {listed} ON CATALOG {LEGACY_CATALOG} TO `{role}`. "
                "Re-run with --revoke-legacy to revoke it."
            )
            continue
        run_sql(
            ctx,
            f"REVOKE {listed} ON CATALOG {LEGACY_CATALOG} FROM `{role}`",
            warehouse_id=warehouse,
        )


def _warehouse_can_use(ctx: Context, warehouse: str) -> None:
    from databricks.sdk.service.sql import (
        WarehouseAccessControlRequest,
        WarehousePermissionLevel,
    )

    acl = [
        WarehouseAccessControlRequest(
            group_name=role, permission_level=WarehousePermissionLevel.CAN_USE
        )
        for role in PHARMA_ROLES
    ]
    ctx.change(
        f"update permissions on warehouse {warehouse}: CAN_USE for "
        + ", ".join(PHARMA_ROLES),
        lambda: ctx.workspace().warehouses.update_permissions(
            warehouse, access_control_list=acl
        ),
    )


def run(ctx: Context, *, revoke_legacy: bool = False) -> int:
    """Grant each role its UC privileges and CAN_USE on the warehouse.

    With ``revoke_legacy`` it also revokes the legacy catalog grants on
    pharma_semantic. Without it, it lists them as a warning.
    """
    ctx.require_env("DATABRICKS_WAREHOUSE_ID")
    warehouse = ctx.get("DATABRICKS_WAREHOUSE_ID")
    question = f"Run the UC grants on warehouse {warehouse}?"
    if revoke_legacy:
        question = (
            f"Run the UC grants and revoke the legacy grants on {LEGACY_CATALOG} "
            f"on warehouse {warehouse}?"
        )
    ctx.confirm(f"{question} This starts the warehouse if it is stopped.")

    has_supply = catalog_exists(ctx, SUPPLY_FOREIGN_CATALOG)
    if not has_supply:
        ctx.log(
            f"Catalog {SUPPLY_FOREIGN_CATALOG} not found yet. Skipping its grants. "
            "Re-run after pharma-infra databricks federation create."
        )

    # Genie reads these tables as the user, so each needs a table grant once
    # pharma-dbx deploy has created it.
    space_file, tables = genie_tables()
    ctx.log(f"Genie table list: {space_file}")
    found_tables = []
    for table in layer_tables(tables):
        if table_exists(ctx, table):
            found_tables.append(table)
        else:
            ctx.log(
                f"Table {table} not found yet. Skipping its grant. "
                "Re-run after pharma-dbx deploy."
            )

    for role in PHARMA_ROLES:
        statements = sql_statements(GRANTS_PHARMA_SQL, {"ROLE": role})
        for table in found_tables:
            statements += sql_statements(
                GRANTS_LAYER_TABLE_SQL, {"ROLE": role, "LAYER_TABLE": table}
            )
        if has_supply:
            statements += sql_statements(GRANTS_SUPPLY_SQL, {"ROLE": role})
        for statement in statements:
            run_sql(ctx, statement, warehouse_id=warehouse)

    _legacy(ctx, warehouse, revoke_legacy)
    _warehouse_can_use(ctx, warehouse)
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "grants",
        "grant the role groups their UC privileges and warehouse access",
        EPILOG,
        lambda args, ctx: run(ctx, revoke_legacy=args.revoke_legacy),
    )
    parser.add_argument(
        "--revoke-legacy",
        action="store_true",
        help="revoke the legacy catalog grants on pharma_semantic",
    )
