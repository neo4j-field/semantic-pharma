"""``pharma-infra databricks smoke-*``: the Databricks smoke tests.

``smoke-federation`` reads the Lakehouse through OneLake federation.
``smoke-genie`` asks a Genie space one question as a role service principal.
``smoke-cte`` runs a recursive CTE on the SQL warehouse.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

from databricks.sdk.errors import DatabricksError, OperationFailed
from databricks.sdk.service.dashboards import GenieListSpacesResponse, GenieSpace
from databricks.sdk.service.iam import AccessControlRequest, PermissionLevel

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import (
    INFRA_DIR,
    REPO_DIR,
    Context,
    InfraConfigError,
    InfraError,
)
from pharma_infra.core.databricks import (
    RoleClientFactory,
    role_workspace_client,
    run_sql,
)
from pharma_infra.core.names import (
    SMOKE_SCHEMA,
)
from pharma_infra.core.roles import RoleNames, role_names
from pharma_infra.core.sql import Connect, databricks_sql, fabric_sql, scalar
from pharma_infra.core.templates import sql_statements
from pharma_infra.fabric.smoke import SMOKE_TABLE, expected_smoke_rows
from pharma_infra.fabric.workspace import DEFAULT_LAKEHOUSE
from pharma_load.engines import EngineError
from pharma_settings.resources import DEFAULT_NAMES, same_workspace_path

DBX_SQL_DIR = INFRA_DIR / "databricks" / "sql"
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


# Genie

GENIE_ROLE = "SUPPLY_PLANNER"
GENIE_TIMEOUT_MINUTES = 10
GENIE_SETUP_SQL = DBX_SQL_DIR / "smoke_genie_setup.sql"
GENIE_UC_TABLE = f"{DEFAULT_NAMES.data_catalog}.{SMOKE_SCHEMA}.product_smoke"
GENIE_FED_TABLE = f"{DEFAULT_NAMES.foreign_catalog}.dbo.material_ndc_xref"
GENIE_DESCRIPTION = "P1 smoke test. Safe to delete."
GENIE_QUESTION = (
    "For each MATERIAL_ID in material_ndc_xref, what is the brand_name of the "
    "product whose prod_ndc11 equals the NDC with the dashes removed?"
)
GENIE_DRY_RUN_ANSWER: dict[str, Any] = {
    "status": "COMPLETED",
    "attachments": [{"query": {"query": "<dry-run>"}}],
}

SMOKE_GENIE_EPILOG = """\
Checks that a Genie space answers one question over one UC table and one
federated table, asked as a role service principal:
  1. Creates pharma_demo.p1_smoke.product_smoke as the admin, from
     infra/databricks/sql/smoke_genie_setup.sql.
  2. Creates the Genie space "semantic-pharma P1 smoke" over that table and
     supply_demo.dbo.material_ndc_xref, and gives the role group CAN_RUN.
  3. Asks one question as the role's service principal with OAuth M2M.
It passes when Genie completes with SQL that names both tables.
This tests the Genie Agents API directly. Whether arm D uses Genie One instead
is Open 3. The smoke result holds for either entry point only as far as access goes.
Run after pharma-infra databricks federation create, pharma-infra databricks
grants and pharma-infra fabric smoke-load.

Needs: DATABRICKS_WAREHOUSE_ID, DATABRICKS_CONFIG_PROFILE or DATABRICKS_HOST (admin)
       GENIE_SMOKE_ROLE (default SUPPLY_PLANNER)
       PHARMA_DBX_<ROLE>_CLIENT_ID and PHARMA_DBX_<ROLE>_CLIENT_SECRET for that
       role. pharma-infra env migrate copies them from the old databrickscfg.
       DATABRICKS_HOST for the role sign-in (default: the admin profile's host)
       GENIE_PARENT_PATH (optional workspace folder for the space)
Cost: Genie runs its SQL on the warehouse. No separate Genie charge is assumed.
"""


def run_sql_file(
    ctx: Context, path: Path, warehouse_id: str, *, role_group: str | None = None
) -> None:
    """Render and run every statement in ``path``, stopping on the first error."""
    ctx.log(f"Running SQL file {path.relative_to(REPO_DIR)}")
    values = (
        ctx.env if role_group is None else {**ctx.env, "GENIE_SMOKE_ROLE": role_group}
    )
    for statement in sql_statements(path, values):
        try:
            run_sql(ctx, statement, warehouse_id=warehouse_id)
        except InfraError as err:
            raise InfraError(f"Statement failed in {path}: {err}") from err


def _spaces_page(
    ctx: Context, token: str | None, placeholder: list[GenieSpace]
) -> GenieListSpacesResponse:
    """One page of Genie spaces. A dry run returns ``placeholder`` as one page."""

    def call() -> GenieListSpacesResponse:
        api = ctx.workspace().genie
        return api.list_spaces(page_token=token) if token else api.list_spaces()

    return ctx.read(
        "genie list-spaces" + (f" --page-token {token}" if token else ""),
        call,
        GenieListSpacesResponse(spaces=placeholder),
    )


def smoke_space_ids(
    ctx: Context, placeholder: list[GenieSpace], *, parent_path: str = ""
) -> list[str]:
    """Find smoke spaces by title and, when supplied, by workspace folder."""
    title = ctx.resources.smoke_genie_title
    found: list[str] = []
    token: str | None = None
    while True:
        page = _spaces_page(ctx, token, placeholder)
        for space in page.spaces or []:
            if space.title != title:
                continue
            if parent_path:
                if not space.parent_path:
                    ctx.warn(
                        f"Skipping Genie space {space.space_id}: "
                        "parent path is unavailable."
                    )
                    continue
                if not same_workspace_path(space.parent_path, parent_path):
                    continue
            if space.space_id:
                found.append(space.space_id)
        token = page.next_page_token
        if not token:
            return found


def _walk(value: Any) -> Iterator[Any]:
    """Every value inside ``value``, parents first, like jq's ``..``."""
    yield value
    if isinstance(value, dict):
        for child in value.values():
            yield from _walk(child)
    elif isinstance(value, list):
        for child in value:
            yield from _walk(child)


def _present(value: Any) -> bool:
    """jq's ``//`` treats only null and false as missing."""
    return value is not None and value is not False


def genie_status(answer: dict[str, Any]) -> str:
    """``.status // .message.status // "unknown"``."""
    message = answer.get("message")
    nested = message.get("status") if isinstance(message, dict) else None
    for value in (answer.get("status"), nested):
        if _present(value):
            return str(value)
    return "unknown"


def genie_sql(answer: dict[str, Any]) -> str:
    """Every string ``query`` field anywhere in the answer, joined by ``---``."""
    queries = [
        node["query"]
        for node in _walk(answer)
        if isinstance(node, dict) and isinstance(node.get("query"), str)
    ]
    return "\n---\n".join(queries)


def genie_text(answer: dict[str, Any]) -> str:
    """Every ``text.content`` anywhere in the answer, joined by spaces."""
    parts = []
    for node in _walk(answer):
        text = node.get("text") if isinstance(node, dict) else None
        if isinstance(text, dict) and _present(text.get("content")):
            parts.append(str(text["content"]))
    return " ".join(parts)


def _genie_role(ctx: Context, role: str) -> RoleNames:
    for names in role_names(env=ctx.env):
        if names.role.value == role:
            return names
    raise InfraConfigError(f"GENIE_SMOKE_ROLE {role} is not a role in principals.yaml")


def _require_role_credentials(ctx: Context, names: RoleNames) -> None:
    """Stop when the role's client id or secret is unset. A dry run skips this."""
    keys = (names.dbx_client_id_key, names.dbx_client_secret_key)
    missing = [key for key in keys if not ctx.get(key)]
    if missing and not ctx.dry_run:
        raise InfraConfigError(
            f"Set {' and '.join(missing)} in {ctx.env_file}. "
            "Run pharma-infra env migrate."
        )


def _require_role_group(ctx: Context, role: str) -> None:
    """Stop when the role's group is not in the workspace. A dry run skips this.

    principals create assigns each account group to the workspace, so the
    workspace SCIM API lists it. The CAN_RUN grant names the group there too.
    """
    scim_filter = f'displayName eq "{role}"'
    found = ctx.read(
        f"groups list --filter '{scim_filter}'",
        lambda: any(ctx.workspace().groups.list(filter=scim_filter, attributes="id")),
        True,
    )
    if not found:
        raise InfraConfigError(
            f"Group {role} is not in the workspace. "
            "Run pharma-infra databricks principals create."
        )


def _genie_space(ctx: Context, warehouse_id: str) -> str:
    """The smoke Genie space id. Creates the space when it does not exist."""
    found = smoke_space_ids(ctx, [])
    if found:
        ctx.log(
            f"Genie space '{ctx.resources.smoke_genie_title}' exists "
            f"with id {found[0]}."
        )
        return found[0]
    # Tables in serialized_space must be sorted by identifier.
    tables = sorted(
        ctx.resources.physical(t) for t in (GENIE_UC_TABLE, GENIE_FED_TABLE)
    )
    serialized = json.dumps(
        {
            "version": 2,
            "data_sources": {"tables": [{"identifier": name} for name in tables]},
        },
        separators=(",", ":"),
    )
    parent_path = ctx.get("GENIE_PARENT_PATH") or None
    label = (
        f"genie create-space {warehouse_id} {serialized} "
        f"--title '{ctx.resources.smoke_genie_title}' "
        f"--description '{GENIE_DESCRIPTION}'"
    )
    if parent_path:
        label += f" --parent-path {parent_path}"
    created = ctx.change(
        label,
        lambda: ctx.workspace().genie.create_space(
            warehouse_id,
            serialized,
            title=ctx.resources.smoke_genie_title,
            description=GENIE_DESCRIPTION,
            parent_path=parent_path,
        ),
    )
    return created.space_id if created else "<space-id>"


def _ask_genie(
    ctx: Context,
    space_id: str,
    names: RoleNames,
    make_role_client: RoleClientFactory,
) -> dict[str, Any]:
    """Ask GENIE_QUESTION as the role principal. A failed call gives status ERROR."""
    client_id = ctx.get(names.dbx_client_id_key)
    client_secret = ctx.get(names.dbx_client_secret_key)

    def call() -> dict[str, Any]:
        host = ctx.get("DATABRICKS_HOST") or ctx.workspace().config.host
        client = make_role_client(host, client_id, client_secret)
        message = client.genie.start_conversation_and_wait(
            space_id,
            GENIE_QUESTION,
            timeout=timedelta(minutes=GENIE_TIMEOUT_MINUTES),
        )
        return message.as_dict()

    ctx.log(f"Asking as {names.name} with {names.dbx_client_id_key}: {GENIE_QUESTION}")
    try:
        return ctx.read(
            f"genie start-conversation {space_id} as {names.name} "
            f"(OAuth M2M, timeout {GENIE_TIMEOUT_MINUTES}m)",
            call,
            GENIE_DRY_RUN_ANSWER,
        )
    # DatabricksError and TimeoutError are OSError subclasses. The SDK raises
    # ValueError when it cannot sign in.
    except (OSError, OperationFailed, ValueError) as err:
        ctx.warn(f"The Genie call failed: {err}")
        return {"status": "ERROR"}


def smoke_genie(
    ctx: Context, make_role_client: RoleClientFactory = role_workspace_client
) -> int:
    """Check that a Genie space answers over a UC table and a federated table.

    Creates the smoke table and the Genie space as the admin, then asks one
    question as the GENIE_SMOKE_ROLE service principal. It passes when the
    generated SQL names both tables. Genie runs its SQL on the warehouse.
    """
    ctx.require_env("DATABRICKS_WAREHOUSE_ID")
    role = ctx.default_env("GENIE_SMOKE_ROLE", GENIE_ROLE)
    warehouse = ctx.get("DATABRICKS_WAREHOUSE_ID")
    names = _genie_role(ctx, role)
    group = ctx.resources.group(role)
    _require_role_credentials(ctx, names)
    _require_role_group(ctx, group)

    with ctx.session_log("databricks_smoke_genie"):
        ctx.confirm(
            "Run the Genie smoke test? It creates a smoke table and a Genie space, "
            f"and runs Genie SQL on warehouse {warehouse}."
        )
        run_sql_file(ctx, GENIE_SETUP_SQL, warehouse, role_group=group)
        space_id = _genie_space(ctx, warehouse)
        ctx.result("INFO", f"Genie space id: {space_id}")
        ctx.change(
            f"permissions update genie {space_id}: group {group} CAN_RUN",
            lambda: ctx.workspace().permissions.update(
                "genie",
                space_id,
                access_control_list=[
                    AccessControlRequest(
                        group_name=group, permission_level=PermissionLevel.CAN_RUN
                    )
                ],
            ),
        )
        answer = _ask_genie(ctx, space_id, names, make_role_client)
        status = genie_status(answer)
        sql = genie_sql(answer)
        text = genie_text(answer)
        ctx.log(f"Status: {status}")
        ctx.log("Genie SQL:")
        print(sql)
        if text:
            ctx.log(f"Genie text: {text}")
        if ctx.dry_run:
            return 0

        if status == "COMPLETED" and sql:
            lowered = sql.lower()
            if "product_smoke" in lowered and "material_ndc_xref" in lowered:
                ctx.result(
                    "PASS",
                    f"Genie answered as {role} with SQL over both the UC table "
                    "and the federated table",
                )
                return 0
            ctx.result(
                "FAIL", "Genie answered, but its SQL does not reference both tables"
            )
            return 1
        ctx.result(
            "FAIL",
            f"Genie did not complete with SQL. Status: {status}. "
            "Check grants, CAN_RUN and warehouse CAN_USE.",
        )
        print(json.dumps(answer, indent=2))
    return 1


# Recursive CTE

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
