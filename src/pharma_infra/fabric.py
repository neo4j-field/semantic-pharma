"""Fabric commands: capacity, workspace and Lakehouse, smoke tests and the load.

Ported from infra/fabric/*.sh. The Lakehouse is created with schemas enabled.
``fab table load`` and the schema-less Load Table API do not support that
(fabric-cli issue #279: UnsupportedOperationForSchemasEnabledLakehouse), so the
smoke load and the full load default to ``OneLakeApiLoader``. It uploads with
the OneLake DFS API and loads with the Load Schema Table (beta) API.
"""

from __future__ import annotations

import re
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

import pyarrow.parquet as pq

from pharma_infra.common import (
    INFRA_DIR,
    REPO_DIR,
    Context,
    InfraConfigError,
    InfraError,
)
from pharma_infra.sql import Connect, fabric_sql, scalar
from pharma_load.cli import default_clients
from pharma_load.cli import main as pharma_load_main
from pharma_load.engines import EngineError, SqlEngine
from pharma_load.fabric_loader import (
    AzureTokenSource,
    OneLakeApiLoader,
    UrllibHttpClient,
)
from pharma_load.manifest import TableSpec
from pharma_semantic.shared.tool_contract import Platform

DEFAULT_LAKEHOUSE = "SUPPLY_DEMO"
DEFAULT_SKU = "F2"
SMOKE_TABLE = "MATERIAL_NDC_XREF"
SMOKE_FABRIC_DIR = "smoke"
SMOKE_FILE_ROWS = 5
DATA_DBO = REPO_DIR / "data" / "fabric" / "dbo"
MAKE_SMOKE_PARQUET = INFRA_DIR / "smoke" / "make_smoke_parquet.py"
TSQL_DIR = INFRA_DIR / "fabric" / "sql"
LANDING_POLLS = 12
LANDING_POLL_S = 10.0


def workspace_path(ctx: Context) -> str:
    return f"{ctx.get('FABRIC_WORKSPACE_NAME')}.Workspace"


def lakehouse_path(ctx: Context) -> str:
    return f"{workspace_path(ctx)}/{ctx.get('FABRIC_LAKEHOUSE_NAME')}.Lakehouse"


def fab_exists(ctx: Context, path: str) -> bool:
    """True when ``fab exists`` reports the path. A dry run reports missing."""
    ctx.log(f"+ fab exists {path} # existence check")
    if ctx.dry_run:
        return False
    done = ctx.shell(["fab", "exists", path], ctx.env, capture=True)
    return re.search(r"\btrue\b", done.stdout, re.IGNORECASE) is not None


# capacity


def capacity(ctx: Context, action: str) -> int:
    """Create, suspend, resume, show or delete the capacity with az fabric capacity.

    An F2 capacity bills about $0.36 per hour while active.
    """
    ctx.require_cmd("az")
    ctx.require_env(
        "AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "FABRIC_CAPACITY_NAME"
    )
    sku = ctx.default_env("FABRIC_CAPACITY_SKU", DEFAULT_SKU)
    name = ctx.get("FABRIC_CAPACITY_NAME")
    az_cap = ["az", "fabric", "capacity"]
    target = [
        "--resource-group",
        ctx.get("AZURE_RESOURCE_GROUP"),
        "--capacity-name",
        name,
        "--subscription",
        ctx.get("AZURE_SUBSCRIPTION_ID"),
    ]

    def exists() -> bool:
        return ctx.probe([*az_cap, "show", *target])

    match action:
        case "create":
            ctx.require_env("AZURE_LOCATION", "FABRIC_CAPACITY_ADMINS")
            if exists():
                ctx.log(f"Capacity {name} already exists. Nothing to create.")
                return 0
            admins = ctx.get("FABRIC_CAPACITY_ADMINS").replace(" ", "")
            location = ctx.get("AZURE_LOCATION")
            ctx.confirm(
                f"Create Fabric capacity {name} ({sku}) in {location}? "
                "It bills while active (F2 is about $0.36 per hour)."
            )
            ctx.run(
                [
                    *az_cap,
                    "create",
                    *target,
                    "--location",
                    location,
                    "--sku",
                    f"{{name:{sku},tier:Fabric}}",
                    "--administration",
                    f"{{members:[{admins}]}}",
                    "--tags",
                    "project=semantic-pharma",
                ]
            )
            ctx.log(
                "Created. Suspend it when idle: pharma-infra fabric capacity suspend"
            )
        case "suspend":
            ctx.run([*az_cap, "suspend", *target])
        case "resume":
            ctx.confirm(f"Resume Fabric capacity {name}? Billing restarts.")
            ctx.run([*az_cap, "resume", *target])
        case "show":
            # The microsoft-fabric extension returns state at the top level.
            query = "{name:name, state:state, sku:sku.name, location:location}"
            ctx.run([*az_cap, "show", *target, "--query", query, "-o", "json"])
        case "delete":
            if not exists() and not ctx.dry_run:
                ctx.log(f"Capacity {name} does not exist. Nothing to delete.")
                return 0
            ctx.confirm(
                f"Delete Fabric capacity {name}? "
                "Workspaces on it stop working until reassigned."
            )
            ctx.run([*az_cap, "delete", *target, "--yes"])
        case _:
            raise InfraError(f"unknown capacity action {action}")
    return 0


# workspace and Lakehouse


def _fab_get(ctx: Context, placeholder: str, path: str, query: str) -> str:
    return (
        ctx.capture(placeholder, ["fab", "get", path, "-q", query])
        .replace('"', "")
        .strip()
    )


def _show_ids(ctx: Context) -> None:
    ws, lh = workspace_path(ctx), lakehouse_path(ctx)
    ctx.log("Copy these values into infra/.env:")
    print(f"FABRIC_WORKSPACE_ID={_fab_get(ctx, '<workspace-id>', ws, 'id')}")
    print(f"FABRIC_LAKEHOUSE_ID={_fab_get(ctx, '<lakehouse-id>', lh, 'id')}")
    endpoint = _fab_get(
        ctx, "<sql-endpoint>", lh, "properties.sqlEndpointProperties.connectionString"
    )
    print(f"FABRIC_SQL_ENDPOINT={endpoint}")


def workspace(ctx: Context, action: str) -> int:
    """Create, show or delete the workspace and the schema-enabled Lakehouse.

    The workspace has no charge of its own. Everything in it runs on the capacity.
    """
    ctx.require_cmd("fab")
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    lakehouse = ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    ws, lh = workspace_path(ctx), lakehouse_path(ctx)
    match action:
        case "create":
            ctx.require_env("FABRIC_CAPACITY_NAME")
            capacity_name = ctx.get("FABRIC_CAPACITY_NAME")
            if fab_exists(ctx, ws):
                ctx.log(f"Workspace {ws} already exists.")
            else:
                ctx.confirm(
                    f"Create Fabric workspace {ws} on capacity {capacity_name}? "
                    "It adds no charge beyond the capacity."
                )
                ctx.run(["fab", "mkdir", ws, "-P", f"capacityName={capacity_name}"])
            if fab_exists(ctx, lh):
                ctx.log(
                    f"Lakehouse {lh} already exists. Check that schemas are enabled "
                    f"with: fab get {lh} -q properties.defaultSchema"
                )
            else:
                # enableSchemas=true sends creationPayload.enableSchemas to the
                # Fabric create item API.
                ctx.run(["fab", "mkdir", lh, "-P", "enableSchemas=true"])
            _show_ids(ctx)
            ctx.log(
                "Next: set the workspace OneLake SAS setting by hand. "
                "See infra/README.md, Fabric settings."
            )
        case "show":
            _show_ids(ctx)
        case "delete":
            if not fab_exists(ctx, ws) and not ctx.dry_run:
                ctx.log(f"Workspace {ws} does not exist. Nothing to delete.")
                return 0
            ctx.confirm(
                f"Delete Fabric workspace {ws} and every item in it, "
                f"including {lakehouse}?"
            )
            ctx.run(["fab", "rm", ws, "-f"])
        case _:
            raise InfraError(f"unknown workspace action {action}")
    return 0


# smoke load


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


class _NoTokens:
    """Token source for dry runs. Dry runs build URLs but never call the API."""

    def token(self, scope: str) -> str:
        raise InfraError(f"a dry run does not fetch tokens ({scope})")


ApiLoaderFactory = Callable[[str, str, bool], OneLakeApiLoader]


def default_api_loader(
    workspace_id: str, lakehouse_id: str, dry_run: bool
) -> OneLakeApiLoader:
    tokens = _NoTokens() if dry_run else AzureTokenSource()
    return OneLakeApiLoader(UrllibHttpClient(), tokens, workspace_id, lakehouse_id)


def _check_landing(ctx: Context, table: str) -> bool:
    lh = lakehouse_path(ctx)
    ctx.log("Checking where the table landed.")
    ctx.run(["fab", "ls", f"{lh}/Tables"], check=False)
    ctx.run(["fab", "ls", f"{lh}/Tables/dbo"], check=False)
    if fab_exists(ctx, f"{lh}/Tables/dbo/{table}"):
        ctx.result("PASS", f"Table landed in dbo as {lh}/Tables/dbo/{table}")
        ctx.run(["fab", "table", "schema", f"{lh}/Tables/dbo/{table}"], check=False)
        return True
    if fab_exists(ctx, f"{lh}/Tables/{table}"):
        ctx.result(
            "FAIL",
            f"Table landed outside a schema at {lh}/Tables/{table}. "
            "The Load Table API ignored dbo.",
        )
        return False
    ctx.result("FAIL", f"Table not found under {lh}/Tables/dbo or {lh}/Tables.")
    return False


def _wait_for_table(ctx: Context, table: str) -> None:
    """Give the Lakehouse metadata a little time to show the new table."""
    lh = lakehouse_path(ctx)
    for _ in range(LANDING_POLLS):
        if fab_exists(ctx, f"{lh}/Tables/dbo/{table}") or fab_exists(
            ctx, f"{lh}/Tables/{table}"
        ):
            return
        ctx.sleep(LANDING_POLL_S)


def _smoke_load_fab(ctx: Context, table: str, parquet: Path, remote_file: str) -> bool:
    lh = lakehouse_path(ctx)
    ctx.log("Method: fab cp and fab table load")
    if not fab_exists(ctx, f"{lh}/Files/{SMOKE_FABRIC_DIR}"):
        ctx.run(["fab", "mkdir", f"{lh}/Files/{SMOKE_FABRIC_DIR}"])
    ctx.run(["fab", "cp", str(parquet), f"{lh}/{remote_file}", "-f"])
    returncode = ctx.run(
        [
            "fab",
            "table",
            "load",
            f"{lh}/Tables/dbo/{table}",
            "--file",
            f"{lh}/{remote_file}",
            "--format",
            "format=parquet",
            "--mode",
            "overwrite",
        ],
        check=False,
    )
    if returncode != 0:
        ctx.result(
            "FAIL",
            f"fab table load exited with {returncode}. fab table load does not support "
            "schema-enabled Lakehouses (fabric-cli issue #279).",
        )
        return False
    return True


def _smoke_load_api(
    ctx: Context,
    table: str,
    parquet: Path,
    remote_file: str,
    make_loader: ApiLoaderFactory,
) -> None:
    ctx.log("Method: OneLake DFS upload, then the Load Schema Table (beta) API")
    loader = make_loader(
        ctx.get("FABRIC_WORKSPACE_ID"), ctx.get("FABRIC_LAKEHOUSE_ID"), ctx.dry_run
    )
    spec = smoke_table_spec(ctx.get("FABRIC_LAKEHOUSE_NAME"), table, parquet)
    ctx.log(f"+ OneLake DFS create, append, flush {loader.file_url(remote_file)}")
    ctx.log(f"+ POST {loader.load_url(spec)}")
    ctx.log(f"+ POST {loader.refresh_url('<sql-endpoint-id>')}")
    if ctx.dry_run:
        return
    loader.upload(parquet, remote_file)
    ctx.result(
        "INFO",
        f"Uploaded {parquet.stat().st_size} bytes to {remote_file} through OneLake DFS",
    )
    loader.load_table(spec, remote_file)
    synced = loader.refresh_metadata()
    ctx.result("INFO", f"Refreshed the SQL endpoint metadata for {len(synced)} tables")


def smoke_load(
    ctx: Context, method: str, make_loader: ApiLoaderFactory = default_api_loader
) -> int:
    """Load one parquet file into the Lakehouse as dbo.<FABRIC_SMOKE_TABLE>.

    Draws a little Fabric capacity. The capacity must be active.
    """
    ctx.require_cmd("fab")
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    if method == "api":
        ctx.require_env("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
    ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    table = ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    remote_file = f"Files/{SMOKE_FABRIC_DIR}/{table}.parquet"

    with ctx.session_log("fabric_smoke_load"):
        ctx.confirm(
            "Run the Fabric load smoke test? It uses the active Fabric capacity."
        )
        parquet = smoke_parquet(ctx, table)
        ctx.log(f"Parquet file: {parquet}")
        if method == "fab":
            if not _smoke_load_fab(ctx, table, parquet, remote_file):
                return 1
        else:
            _smoke_load_api(ctx, table, parquet, remote_file, make_loader)
        if ctx.dry_run:
            ctx.log(
                "[dry-run] Would wait for the table and check that it landed in dbo."
            )
            return 0
        _wait_for_table(ctx, table)
        if not _check_landing(ctx, table):
            ctx.log(
                "The smoke load did not land the table in dbo. "
                "See infra/README.md, Fallbacks."
            )
            return 1
    return 0


# smoke T-SQL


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


# full load


def load(
    ctx: Context,
    manifest: Path,
    method: str,
    *,
    verify: bool = True,
    run_pharma_load: Callable[..., int] = pharma_load_main,
) -> int:
    """Load every Fabric table in the manifest with pharma-load, then verify it."""
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    if method == "api":
        ctx.require_env("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
    else:
        ctx.require_cmd("fab")
    if verify:
        ctx.require_env("FABRIC_SQL_ENDPOINT")
    steps = [["fabric", "--manifest", str(manifest), "--method", method]]
    if verify:
        steps.append(["verify", "--manifest", str(manifest), "--platform", "fabric"])

    with ctx.session_log("fabric_load"):
        ctx.confirm(
            f"Load every Fabric table in {manifest} into the Lakehouse? "
            "It uses the active Fabric capacity and overwrites the tables."
        )
        for step in steps:
            ctx.log(f"+ pharma-load {' '.join(step)}")
            if ctx.dry_run:
                continue
            returncode = run_pharma_load(step, default_clients(ctx.env))
            if returncode != 0:
                ctx.result("FAIL", f"pharma-load {step[0]} exited with {returncode}")
                return returncode
        if not ctx.dry_run:
            ctx.result(
                "PASS", "Fabric load" + (" and verify" if verify else "") + " finished"
            )
    return 0
