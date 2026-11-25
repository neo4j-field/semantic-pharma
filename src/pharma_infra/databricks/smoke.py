"""``pharma-infra databricks smoke-*``: the Databricks smoke tests.

``smoke-federation`` reads the Lakehouse through OneLake federation.
``smoke-genie`` asks a Genie space one question as a role service principal.
``smoke-cte`` runs a recursive CTE on the SQL warehouse.
"""

from __future__ import annotations

import json
from typing import Any

from databricks.sdk.errors.base import DatabricksError

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import (
    Context,
    InfraError,
)
from pharma_infra.core.databricks import (
    run_sql,
)
from pharma_infra.core.sql import Connect, databricks_sql, fabric_sql, scalar
from pharma_infra.core.templates import sql_statements
from pharma_infra.databricks.smoke_genie import DBX_SQL_DIR as DBX_SQL_DIR
from pharma_infra.databricks.smoke_genie import GENIE_DESCRIPTION as GENIE_DESCRIPTION
from pharma_infra.databricks.smoke_genie import (
    GENIE_DRY_RUN_ANSWER as GENIE_DRY_RUN_ANSWER,
)
from pharma_infra.databricks.smoke_genie import GENIE_FED_TABLE as GENIE_FED_TABLE
from pharma_infra.databricks.smoke_genie import GENIE_QUESTION as GENIE_QUESTION
from pharma_infra.databricks.smoke_genie import GENIE_ROLE as GENIE_ROLE
from pharma_infra.databricks.smoke_genie import GENIE_SETUP_SQL as GENIE_SETUP_SQL
from pharma_infra.databricks.smoke_genie import (
    GENIE_TIMEOUT_MINUTES as GENIE_TIMEOUT_MINUTES,
)
from pharma_infra.databricks.smoke_genie import GENIE_UC_TABLE as GENIE_UC_TABLE
from pharma_infra.databricks.smoke_genie import SMOKE_GENIE_EPILOG as SMOKE_GENIE_EPILOG
from pharma_infra.databricks.smoke_genie import genie_sql as genie_sql
from pharma_infra.databricks.smoke_genie import genie_status as genie_status
from pharma_infra.databricks.smoke_genie import genie_text as genie_text
from pharma_infra.databricks.smoke_genie import run_sql_file as run_sql_file
from pharma_infra.databricks.smoke_genie import smoke_genie as smoke_genie
from pharma_infra.databricks.smoke_genie import smoke_space_ids as smoke_space_ids
from pharma_infra.fabric.smoke import SMOKE_TABLE, expected_smoke_rows
from pharma_infra.fabric.workspace import DEFAULT_LAKEHOUSE
from pharma_load.engines import EngineError

DASHED_NDC = "'_____-____-__'"

SMOKE_FEDERATION_EPILOG = """\
Checks that supply_demo.dbo.<table> reads through OneLake federation:
  1. Logs the warehouse DBSQL version. Federation needs 2025.40 or later.
  2. The foreign table's row count matches the Lakehouse.
  3. For MATERIAL_NDC_XREF, every NDC is still dashed.
The Lakehouse count comes from the SQL analytics endpoint when FABRIC_SQL_ENDPOINT
is set. Otherwise it is FABRIC_SMOKE_EXPECTED_ROWS, or the row count of
data/fabric/dbo/<table>.parquet. Run after fabric smoke-load (or fabric load),
pharma-infra databricks federation create and pharma-infra databricks grants.

Needs: DATABRICKS_WAREHOUSE_ID, DATABRICKS_CONFIG_PROFILE or DATABRICKS_HOST
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF)
       FABRIC_SQL_ENDPOINT FABRIC_LAKEHOUSE_NAME (optional, for the live count)
Cost: a few warehouse queries plus Fabric capacity for the OneLake reads.
"""


def smoke_federation(
    ctx: Context,
    connect_dbx: Connect = databricks_sql,
    connect_lake: Connect = fabric_sql,
) -> int:
    """Check that supply_demo.dbo.<table> reads through OneLake federation.

    The foreign table's row count must match the Lakehouse. The Lakehouse count
    comes from the SQL analytics endpoint when FABRIC_SQL_ENDPOINT is set.
    Otherwise it is FABRIC_SMOKE_EXPECTED_ROWS, or the row count of the
    generator's parquet file. Run after smoke-load, federation and grants.
    """
    ctx.require_env("DATABRICKS_WAREHOUSE_ID")
    table = ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    warehouse = ctx.get("DATABRICKS_WAREHOUSE_ID")
    endpoint = ctx.get("FABRIC_SQL_ENDPOINT")
    # UC folds identifiers to lower case, so the foreign table is in lower case.
    uc_table = f"{ctx.resources.foreign_catalog}.dbo.{table.lower()}"
    is_xref = table.upper() == SMOKE_TABLE
    queries = {
        "version": "SELECT current_version().dbsql_version",
        "tables": f"SHOW TABLES IN {ctx.resources.foreign_catalog}.dbo",
        "count": f"SELECT COUNT(*) FROM {uc_table}",
        "dashed": f"SELECT COUNT(*) FROM {uc_table} WHERE ndc LIKE {DASHED_NDC}",
    }
    lake_query = f"SELECT COUNT(*) FROM dbo.{table};"

    with ctx.session_log("databricks_smoke_federation"):
        ctx.confirm(
            f"Run the federation smoke test on warehouse {warehouse}? "
            "It starts the warehouse and reads through Fabric capacity."
        )
        if ctx.dry_run:
            ctx.log(f"+ connect warehouse {warehouse} (databricks-sql-connector)")
            for name, query in queries.items():
                if name != "dashed" or is_xref:
                    ctx.log(f"+ {query}")
            if endpoint:
                ctx.log(f"+ connect {endpoint} (mssql-python)")
                ctx.log(f"+ {lake_query}")
            ctx.log("[dry-run] Would compare the counts.")
            return 0

        with connect_dbx(ctx.env) as engine:
            version = scalar(ctx, engine, queries["version"])
            ctx.result(
                "INFO",
                f"Warehouse DBSQL version: {version}. "
                "OneLake federation needs 2025.40 or later.",
            )
            try:
                names = [str(row[1]) for row in engine.query(queries["tables"])]
            except EngineError as err:
                ctx.warn(f"Query failed: {err}")
                names = []
            ctx.log(f"Tables in {ctx.resources.foreign_catalog}.dbo: {names}")
            uc_count = scalar(ctx, engine, queries["count"])
            uc_dashed = scalar(ctx, engine, queries["dashed"]) if is_xref else "n/a"

        if endpoint:
            with connect_lake(ctx.env) as lake:
                lake_count = scalar(ctx, lake, lake_query)
            lake_source = "SQL analytics endpoint"
        else:
            expected, lake_source = expected_smoke_rows(ctx, table)
            lake_count = str(expected)
        ctx.log(
            f"Lakehouse rows ({lake_source}): {lake_count}. "
            f"Foreign table rows: {uc_count}. Dashed NDC rows: {uc_dashed}."
        )

        failures = 0
        if uc_count.isdigit() and uc_count == lake_count:
            ctx.result(
                "PASS", f"{uc_table} returns {uc_count} rows, matching the Lakehouse"
            )
        else:
            ctx.result(
                "FAIL",
                f"{uc_table} count {uc_count} does not match "
                f"the Lakehouse count {lake_count}",
            )
            failures += 1
        if is_xref:
            if uc_dashed == uc_count:
                ctx.result("PASS", "NDC dashes survive federation")
            else:
                ctx.result(
                    "FAIL",
                    f"Only {uc_dashed} of {uc_count} NDC values "
                    "are dashed through federation",
                )
                failures += 1
    return 0 if failures == 0 else 1


CTE_SQL = DBX_SQL_DIR / "smoke_recursive_cte.sql"
CTE_EXPECTED = "BULK-01,API-01,RM-221"
WAREHOUSE_FIELDS = (
    "name",
    "cluster_size",
    "warehouse_type",
    "enable_serverless_compute",
    "channel",
    "state",
)
DRY_RUN_ROWS = [["<dry-run>"]]
# The error classes that mean the warehouse cannot parse or run WITH RECURSIVE
# or MAX RECURSION LEVEL. Any other failure is an error, not the Open 4 limit.
CTE_UNSUPPORTED_ERRORS = ("PARSE_SYNTAX_ERROR", "UNSUPPORTED_FEATURE")

SMOKE_CTE_EPILOG = """\
Checks that a recursive CTE runs on the SQL warehouse (Open 4):
  1. Logs the warehouse settings and its DBSQL version.
  2. Runs infra/databricks/sql/smoke_recursive_cte.sql, a BOM walk with
     MAX RECURSION LEVEL and validity dates over inline edges.
  3. Expects the materials BULK-01,API-01,RM-221 in that order.
If the warehouse rejects the CTE with PARSE_SYNTAX_ERROR or UNSUPPORTED_FEATURE,
the error and the warehouse version are recorded as the limit. Any other error
stops the command with its message.

Needs: DATABRICKS_WAREHOUSE_ID, DATABRICKS_CONFIG_PROFILE or DATABRICKS_HOST
Cost: one short query on the warehouse, which starts it if stopped.
"""


def _compact(value: Any) -> str:
    return json.dumps(value, separators=(",", ":"))


def _show_warehouse(ctx: Context, warehouse_id: str) -> None:
    """Print the warehouse settings. A failed lookup is only a warning."""
    try:
        info = ctx.read(
            f"warehouses get {warehouse_id}",
            lambda: ctx.workspace().warehouses.get(warehouse_id),
            None,
        )
    except DatabricksError as err:
        ctx.warn(f"warehouses get {warehouse_id} failed: {err}")
        return
    if info is not None:
        fields = info.as_dict()
        print(_compact({name: fields.get(name) for name in WAREHOUSE_FIELDS}))


def _dbsql_version(ctx: Context, warehouse_id: str) -> str:
    """The first cell of the version query, or "unknown" when it fails."""
    try:
        rows = run_sql(
            ctx,
            "SELECT current_version().dbsql_version",
            warehouse_id=warehouse_id,
            changes=False,
            placeholder=DRY_RUN_ROWS,
        )
    except (InfraError, DatabricksError) as err:
        ctx.log(str(err))
        return "unknown"
    value = rows[0][0] if rows and rows[0] else None
    return "" if value is None else str(value)


def smoke_cte(ctx: Context) -> int:
    """Check that a recursive CTE runs on DATABRICKS_WAREHOUSE_ID (Open 4).

    Expects the path BULK-01,API-01,RM-221. A syntax or unsupported-feature
    error is recorded as the limit. Any other error raises InfraError. Runs one
    short query, which starts the warehouse if it is stopped.
    """
    ctx.require_env("DATABRICKS_WAREHOUSE_ID")
    warehouse = ctx.get("DATABRICKS_WAREHOUSE_ID")

    with ctx.session_log("databricks_smoke_recursive_cte"):
        ctx.confirm(
            f"Run the recursive CTE smoke test on warehouse {warehouse}? "
            "It starts the warehouse if stopped."
        )
        _show_warehouse(ctx, warehouse)
        version = _dbsql_version(ctx, warehouse)
        ctx.result("INFO", f"Warehouse DBSQL version: {version}")
        statement = ";\n".join(sql_statements(CTE_SQL, ctx.env))
        try:
            rows = run_sql(
                ctx,
                statement,
                warehouse_id=warehouse,
                changes=False,
                placeholder=DRY_RUN_ROWS,
            )
        except (InfraError, DatabricksError) as err:
            if not any(name in str(err) for name in CTE_UNSUPPORTED_ERRORS):
                message = f"Recursive CTE query failed: {err}"
                ctx.result("FAIL", message)
                raise InfraError(message) from err
            ctx.result(
                "FAIL",
                "Recursive CTE is not supported on this warehouse. "
                f"Limit recorded: {err}",
            )
            ctx.log(
                "Open 4 fallback: the supply exposure trace needs fixed-depth "
                "self-joins or the knowledge-layer tool."
            )
            return 1
        ctx.log(f"Rows: {_compact(rows)}")
        if ctx.dry_run:
            return 0
        got = ",".join("" if row[1] is None else str(row[1]) for row in rows)
        if got == CTE_EXPECTED:
            ctx.result(
                "PASS",
                "Recursive CTE with MAX RECURSION LEVEL and validity dates "
                "returns the expected 3 rows",
            )
            return 0
        ctx.result(
            "FAIL", f"Recursive CTE ran but returned {got}, expected {CTE_EXPECTED}"
        )
    return 1


def register(group: CommandGroup) -> None:
    group.command(
        "smoke-federation",
        "smoke test: read the Lakehouse through OneLake federation",
        SMOKE_FEDERATION_EPILOG,
        lambda args, ctx: smoke_federation(ctx),
    )
    group.command(
        "smoke-genie",
        "smoke test: ask Genie one question as a role service principal",
        SMOKE_GENIE_EPILOG,
        lambda args, ctx: smoke_genie(ctx),
    )
    group.command(
        "smoke-cte",
        "smoke test: run a recursive CTE on the SQL warehouse",
        SMOKE_CTE_EPILOG,
        lambda args, ctx: smoke_cte(ctx),
    )
