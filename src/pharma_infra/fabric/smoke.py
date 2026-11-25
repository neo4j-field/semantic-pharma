"""``pharma-infra fabric smoke-load`` and ``smoke-tsql``: the Fabric smoke tests.

The Lakehouse is created with schemas enabled. ``fab table load`` and the
schema-less Load Table API do not support that (fabric-cli issue #279:
UnsupportedOperationForSchemasEnabledLakehouse), so the smoke load uses
``OneLakeApiLoader``. It uploads with the OneLake DFS API and loads with the
Load Schema Table (beta) API. The landing check lists and checks the table
folders through ``OneLake`` and prints the columns from the OneLake table API.
Each REST call is logged with a label before it runs. A dry run prints the
labels and sends nothing.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pyarrow.parquet as pq

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import (
    INFRA_DIR,
    REPO_DIR,
    Context,
    InfraConfigError,
    InfraError,
)
from pharma_infra.core.sql import Connect, fabric_sql, scalar
from pharma_infra.fabric.workspace import DEFAULT_LAKEHOUSE
from pharma_load.engines import EngineError, SqlEngine
from pharma_load.fabric_api import FABRIC_API
from pharma_load.fabric_loader import OneLakeApiLoader
from pharma_load.manifest import TableSpec
from pharma_load.onelake import ONELAKE_DFS, OneLake
from pharma_load.onelake_table import OneLakeTableError, OneLakeTables
from pharma_semantic.shared.tool_contract import Platform

SMOKE_TABLE = "MATERIAL_NDC_XREF"
SMOKE_FABRIC_DIR = "smoke"
SMOKE_FILE_ROWS = 5
DATA_DBO = REPO_DIR / "data" / "fabric" / "dbo"
MAKE_SMOKE_PARQUET = INFRA_DIR / "smoke" / "make_smoke_parquet.py"
TSQL_DIR = INFRA_DIR / "fabric" / "sql"
LANDING_POLLS = 12
LANDING_POLL_S = 10.0
# OneLake.exists checks a path with a HEAD on the blob endpoint.
ONELAKE_BLOB = "https://onelake.blob.fabric.microsoft.com"

SMOKE_LOAD_EPILOG = """\
Loads data/fabric/dbo/<FABRIC_SMOKE_TABLE>.parquet if the generator has written it.
Otherwise it writes the five-row MATERIAL_NDC_XREF smoke file. The file goes to
Files/smoke in the Lakehouse with the OneLake DFS API, then into
Tables/dbo/<table> with the Load Schema Table (beta) API. The check lists the
table folders through OneLake and prints the columns from the OneLake table API.

Needs: FABRIC_WORKSPACE_NAME FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
       FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID, "az login" for the token
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF)
Cost: draws a little Fabric capacity. The capacity must be active.
"""

SMOKE_TSQL_EPILOG = """\
  1. A recursive CTE fails with
     "Recursive CTEs are unsupported in this version of Synapse SQL".
  2. MATERIAL_NDC_XREF keeps dashed NDCs, and REPLACE(NDC, '-', '') gives 11 digits.
Run smoke-load or load first so dbo.MATERIAL_NDC_XREF exists. Connects with
mssql-python and DefaultAzureCredential, so "az login" is enough.

Needs: FABRIC_SQL_ENDPOINT FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
       FABRIC_SMOKE_EXPECTED_ROWS (default: the row count of
       data/fabric/dbo/MATERIAL_NDC_XREF.parquet, or 5 for the smoke file)
Cost: draws a little Fabric capacity. The capacity must be active.
"""


def smoke_parquet(ctx: Context, table: str) -> Path:
    """The generator's parquet for ``table``, or the five-row smoke file."""
    parquet = DATA_DBO / f"{table}.parquet"
    if parquet.is_file():
        return parquet
    if table != SMOKE_TABLE:
        raise InfraConfigError(
            f"{parquet} does not exist and only {SMOKE_TABLE} "
            "has a built-in smoke file."
        )
    work_dir = Path(tempfile.gettempdir()) / "semantic-pharma-smoke"
    parquet = work_dir / f"{table}.parquet"
    if not ctx.dry_run:
        work_dir.mkdir(parents=True, exist_ok=True)
    ctx.run([sys.executable, str(MAKE_SMOKE_PARQUET), str(parquet)])
    return parquet


def smoke_table_spec(lakehouse: str, table: str, parquet: Path) -> TableSpec:
    """A ``TableSpec`` for one parquet file, so the smoke test can reuse the loader."""
    return TableSpec(
        platform=Platform.FABRIC,
        namespace=f"{lakehouse}.dbo",
        name=table,
        rel_path=f"{SMOKE_FABRIC_DIR}/{table}.parquet",
        path=parquet,
        row_count=0,
        content_hash="",
        comment="",
        columns=(),
    )


ApiLoaderFactory = Callable[[Context], OneLakeApiLoader]


def default_api_loader(ctx: Context) -> OneLakeApiLoader:
    """A loader over ``ctx.azure()``. Building it sends nothing, so dry runs can."""
    return OneLakeApiLoader(
        ctx.azure(), ctx.get("FABRIC_WORKSPACE_ID"), ctx.get("FABRIC_LAKEHOUSE_ID")
    )


@dataclass(frozen=True)
class LakehouseFolders:
    """OneLake reads and deletes in one Lakehouse, each behind a REST label."""

    ctx: Context
    onelake: OneLake
    workspace_id: str
    lakehouse_id: str

    def _path(self, path: str) -> str:
        return f"{self.workspace_id}/{self.lakehouse_id}/{path}"

    def list(self, path: str) -> tuple[str, ...]:
        label = (
            f"GET {ONELAKE_DFS}/{self.workspace_id}?resource=filesystem"
            f"&directory={self.lakehouse_id}/{path}&recursive=false"
        )
        return self.ctx.read(label, lambda: self.onelake.list(path), ())

    def exists(self, path: str) -> bool:
        label = f"HEAD {ONELAKE_BLOB}/{self._path(path)} # existence check"
        return self.ctx.read(label, lambda: self.onelake.exists(path), False)

    def delete(self, path: str) -> None:
        label = f"DELETE {ONELAKE_DFS}/{self._path(path)}?recursive=true"
        self.ctx.change(label, lambda: self.onelake.delete_directory(path))


def lakehouse_folders(ctx: Context) -> LakehouseFolders:
    """The folders of the Lakehouse named by the ids. Building it sends nothing."""
    ctx.require_env("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
    workspace_id = ctx.get("FABRIC_WORKSPACE_ID")
    lakehouse_id = ctx.get("FABRIC_LAKEHOUSE_ID")
    onelake = OneLake(ctx.azure(), workspace_id, lakehouse_id)
    return LakehouseFolders(ctx, onelake, workspace_id, lakehouse_id)


def refresh_label(workspace_id: str, lakehouse_id: str) -> str:
    """The REST calls of ``OneLakeApiLoader.refresh_metadata``."""
    workspace = f"{FABRIC_API}/workspaces/{workspace_id}"
    return (
        f"GET {workspace}/lakehouses/{lakehouse_id}, "
        f"then POST {workspace}/sqlEndpoints/<sql-endpoint-id>/refreshMetadata"
    )


def verify_label(workspace_id: str, lakehouse_id: str) -> str:
    """The REST calls of ``OneLakeApiLoader.verify_target``."""
    workspace = f"{FABRIC_API}/workspaces/{workspace_id}"
    return (
        f"GET {workspace}, then GET {workspace}/lakehouses/{lakehouse_id} "
        "# target check"
    )


def _print_schema(ctx: Context, folders: LakehouseFolders, table: str) -> None:
    """Print the columns of dbo.<table>. Information only: a failure warns."""
    tables = OneLakeTables(ctx.azure(), folders.workspace_id, folders.lakehouse_id)
    ctx.log(f"+ GET {tables.table_url('dbo', table)}")
    try:
        columns = tables.columns("dbo", table)
    except OneLakeTableError as err:
        ctx.warn(f"The schema read for dbo.{table} failed: {err}")
        return
    ctx.log(f"Columns of dbo.{table}:")
    for column in columns:
        nullable = "NULL" if column.nullable else "NOT NULL"
        ctx.log(f"  {column.position} {column.name} {column.type_name} {nullable}")


def _check_landing(ctx: Context, folders: LakehouseFolders, table: str) -> bool:
    ctx.log("Checking where the table landed.")
    for path in ("Tables", "Tables/dbo"):
        ctx.log(f"{path}: {', '.join(folders.list(path)) or 'empty'}")
    if folders.exists(f"Tables/dbo/{table}"):
        ctx.result("PASS", f"Table landed in dbo as Tables/dbo/{table}")
        _print_schema(ctx, folders, table)
        return True
    if folders.exists(f"Tables/{table}"):
        ctx.result(
            "FAIL",
            f"Table landed outside a schema at Tables/{table}. "
            "The Load Table API ignored dbo.",
        )
        return False
    ctx.result("FAIL", "Table not found under Tables/dbo or Tables.")
    return False


def _wait_for_table(ctx: Context, folders: LakehouseFolders, table: str) -> None:
    """Give the Lakehouse metadata a little time to show the new table."""
    for _ in range(LANDING_POLLS):
        if folders.exists(f"Tables/dbo/{table}") or folders.exists(f"Tables/{table}"):
            return
        ctx.sleep(LANDING_POLL_S)


def _smoke_load_api(
    ctx: Context,
    table: str,
    parquet: Path,
    remote_file: str,
    make_loader: ApiLoaderFactory,
) -> None:
    ctx.log("Method: OneLake DFS upload, then the Load Schema Table (beta) API")
    loader = make_loader(ctx)
    spec = smoke_table_spec(ctx.get("FABRIC_LAKEHOUSE_NAME"), table, parquet)
    workspace_id = ctx.get("FABRIC_WORKSPACE_ID")
    lakehouse_id = ctx.get("FABRIC_LAKEHOUSE_ID")
    workspace = f"{FABRIC_API}/workspaces/{workspace_id}"
    lakehouse = f"{workspace}/lakehouses/{lakehouse_id}"
    ctx.log(f"+ {verify_label(workspace_id, lakehouse_id)}")
    ctx.log(
        "+ PUT, PATCH append, PATCH flush "
        f"{ONELAKE_DFS}/{workspace_id}/{lakehouse_id}/{remote_file}"
    )
    ctx.log(f"+ POST {lakehouse}/schemas/dbo/tables/{table}/load?beta=True")
    ctx.log(f"+ {refresh_label(workspace_id, lakehouse_id)}")
    if ctx.dry_run:
        return
    loader.verify_target(ctx.get("FABRIC_WORKSPACE_NAME"), spec.catalog)
    loader.upload(parquet, remote_file)
    ctx.result(
        "INFO",
        f"Uploaded {parquet.stat().st_size} bytes to {remote_file} through OneLake DFS",
    )
    loader.load_table(spec, remote_file)
    synced = loader.refresh_metadata()
    ctx.result("INFO", f"Refreshed the SQL endpoint metadata for {len(synced)} tables")


def smoke_load(ctx: Context, make_loader: ApiLoaderFactory = default_api_loader) -> int:
    """Load one parquet file into the Lakehouse as dbo.<FABRIC_SMOKE_TABLE>.

    Draws a little Fabric capacity. The capacity must be active.
    """
    ctx.require_env(
        "FABRIC_WORKSPACE_NAME", "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID"
    )
    ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    table = ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    remote_file = f"Files/{SMOKE_FABRIC_DIR}/{table}.parquet"

    with ctx.session_log("fabric_smoke_load"):
        ctx.confirm(
            "Run the Fabric load smoke test? It uses the active Fabric capacity."
        )
        parquet = smoke_parquet(ctx, table)
        ctx.log(f"Parquet file: {parquet}")
        _smoke_load_api(ctx, table, parquet, remote_file, make_loader)
        if ctx.dry_run:
            ctx.log(
                "[dry-run] Would wait for the table and check that it landed in dbo."
            )
            return 0
        folders = lakehouse_folders(ctx)
        _wait_for_table(ctx, folders, table)
        if not _check_landing(ctx, folders, table):
            ctx.log(
                "The smoke load did not land the table in dbo. "
                "See infra/README.md, Fallbacks."
            )
            return 1
    return 0


# T-SQL


def expected_smoke_rows(ctx: Context, table: str = SMOKE_TABLE) -> tuple[int, str]:
    """The row count expected for dbo.<table> in the Lakehouse, and its source.

    FABRIC_SMOKE_EXPECTED_ROWS wins. Otherwise it is the row count of the
    generator's parquet file, or 5 for the built-in MATERIAL_NDC_XREF smoke file.
    """
    if value := ctx.get("FABRIC_SMOKE_EXPECTED_ROWS"):
        try:
            return int(value), "FABRIC_SMOKE_EXPECTED_ROWS"
        except ValueError as err:
            raise InfraError(
                f"FABRIC_SMOKE_EXPECTED_ROWS is not a number: {value}"
            ) from err
    parquet = DATA_DBO / f"{table}.parquet"
    if parquet.is_file():
        return pq.read_metadata(parquet).num_rows, str(parquet)
    if table != SMOKE_TABLE:
        raise InfraConfigError(
            f"{parquet} does not exist. Set FABRIC_SMOKE_EXPECTED_ROWS "
            "or FABRIC_SQL_ENDPOINT."
        )
    return SMOKE_FILE_ROWS, "the five-row smoke file"


XREF_COUNTS = {
    "rows": "SELECT COUNT(*) FROM dbo.MATERIAL_NDC_XREF;",
    "dashed": (
        "SELECT COUNT(*) FROM dbo.MATERIAL_NDC_XREF WHERE NDC LIKE '_____-____-__';"
    ),
    "eleven_digits_after_replace": (
        "SELECT COUNT(*) FROM dbo.MATERIAL_NDC_XREF "
        "WHERE LEN(REPLACE(NDC, '-', '')) = 11;"
    ),
}


def _print_rows(rows: list[tuple[object, ...]]) -> None:
    for row in rows:
        print("|".join(str(value) for value in row))


def _check_recursive_cte(ctx: Context, engine: SqlEngine, sql_file: Path) -> bool:
    """A failure here is the expected outcome."""
    ctx.log("Check 1: recursive CTE")
    try:
        rows = engine.query(sql_file.read_text())
    except EngineError as err:
        print(err)
        if "recursive ctes are unsupported" in str(err).lower():
            ctx.result("PASS", "Recursive CTE rejected with the expected message")
            return True
        ctx.result(
            "FAIL",
            "Recursive CTE failed with a different message. Record the message above.",
        )
        return False
    _print_rows(rows)
    ctx.result(
        "FAIL",
        "Recursive CTE ran. The trap no longer holds on this endpoint. "
        "Record it and review Open 1.",
    )
    return False


def _check_dashed_ndc(
    ctx: Context, engine: SqlEngine, sql_file: Path, expected: int
) -> bool:
    ctx.log("Check 2: dashed NDC")
    ok = True
    try:
        _print_rows(engine.query(sql_file.read_text()))
    except EngineError as err:
        ctx.warn(f"{sql_file.name} failed: {err}")
        ok = False
    counts = {name: scalar(ctx, engine, query) for name, query in XREF_COUNTS.items()}
    ctx.log(" ".join(f"{name}={value}" for name, value in counts.items()))
    total = counts["rows"]
    if total == str(expected) and set(counts.values()) == {total}:
        ctx.result(
            "PASS", f"All {total} NDC values are dashed, and REPLACE gives 11 digits"
        )
        return ok
    ctx.result(
        "FAIL",
        "Dashed NDC check failed: "
        + " ".join(f"{name}={value}" for name, value in counts.items())
        + f" expected_rows={expected}",
    )
    return False


def smoke_tsql(ctx: Context, connect: Connect = fabric_sql) -> int:
    """Check the recursive CTE trap and the dashed NDC trap on the SQL endpoint.

    Connects with mssql-python and DefaultAzureCredential (``az login``). Run
    smoke-load (or the full load) first so dbo.MATERIAL_NDC_XREF exists.
    Draws a little Fabric capacity. The capacity must be active.
    """
    ctx.require_env("FABRIC_SQL_ENDPOINT")
    lakehouse = ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    expected, source = expected_smoke_rows(ctx)
    endpoint = ctx.get("FABRIC_SQL_ENDPOINT")
    cte_file = TSQL_DIR / "tsql_recursive_cte.sql"
    dashed_file = TSQL_DIR / "tsql_dashed_ndc.sql"

    with ctx.session_log("fabric_smoke_tsql"):
        ctx.confirm(
            f"Run the T-SQL smoke test on {endpoint}? "
            "It uses the active Fabric capacity."
        )
        ctx.log(f"Expected rows: {expected}, from {source}")
        if ctx.dry_run:
            ctx.log(f"+ connect {endpoint} database {lakehouse} (mssql-python)")
            for sql_file in (cte_file, dashed_file):
                ctx.log(f"+ run {sql_file.relative_to(REPO_DIR)}")
            for query in XREF_COUNTS.values():
                ctx.log(f"+ {query}")
            ctx.log(
                "[dry-run] Would check the CTE error and compare the counts "
                f"with the expected {expected} rows."
            )
            return 0
        with connect(ctx.env) as engine:
            cte_ok = _check_recursive_cte(ctx, engine, cte_file)
            dashed_ok = _check_dashed_ndc(ctx, engine, dashed_file, expected)
    return 0 if cte_ok and dashed_ok else 1


def register(group: CommandGroup) -> None:
    group.command(
        "smoke-load",
        "smoke test: load one parquet file into dbo",
        SMOKE_LOAD_EPILOG,
        lambda args, ctx: smoke_load(ctx),
    )
    group.command(
        "smoke-tsql",
        "smoke test: the T-SQL traps",
        SMOKE_TSQL_EPILOG,
        lambda args, ctx: smoke_tsql(ctx),
    )
