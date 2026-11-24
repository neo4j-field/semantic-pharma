"""``pharma-infra databricks``: the Databricks smoke tests.

Ported from infra/databricks/smoke_federation.sh. The catalog, grants and Genie
scripts stay in shell.
"""

from __future__ import annotations

from pharma_infra.common import Context
from pharma_infra.fabric import DEFAULT_LAKEHOUSE, SMOKE_TABLE, expected_smoke_rows
from pharma_infra.sql import Connect, databricks_sql, fabric_sql, scalar
from pharma_load.engines import EngineError

SUPPLY_FOREIGN_CATALOG = "supply_demo"
DASHED_NDC = "'_____-____-__'"


def smoke_federation(
    ctx: Context,
    connect_dbx: Connect = databricks_sql,
    connect_lake: Connect = fabric_sql,
) -> int:
    """Check that supply_demo.dbo.<table> reads through OneLake federation.

    The foreign table's row count must match the Lakehouse. The Lakehouse count
    comes from the SQL analytics endpoint when FABRIC_SQL_ENDPOINT is set.
    Otherwise it is FABRIC_SMOKE_EXPECTED_ROWS, or the row count of the
    generator's parquet file. Run after smoke-load, federation.sh and grants.sh.
    """
    ctx.require_env("DATABRICKS_WAREHOUSE_ID")
    table = ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    warehouse = ctx.get("DATABRICKS_WAREHOUSE_ID")
    endpoint = ctx.get("FABRIC_SQL_ENDPOINT")
    # UC folds identifiers to lower case, so the foreign table is in lower case.
    uc_table = f"{SUPPLY_FOREIGN_CATALOG}.dbo.{table.lower()}"
    is_xref = table.upper() == SMOKE_TABLE
    queries = {
        "version": "SELECT current_version().dbsql_version",
        "tables": f"SHOW TABLES IN {SUPPLY_FOREIGN_CATALOG}.dbo",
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
            ctx.log(f"Tables in {SUPPLY_FOREIGN_CATALOG}.dbo: {names}")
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
