"""``pharma-infra teardown smoke|all``: remove the smoke objects or every resource.

``smoke`` removes every object the P1 smoke tests create and leaves the
infrastructure in place. Before it asks or removes anything, it checks
FABRIC_WORKSPACE_NAME and FABRIC_LAKEHOUSE_NAME against FABRIC_WORKSPACE_ID and
FABRIC_LAKEHOUSE_ID with ``verify_target``, so a stale id cannot point the
deletes at another Lakehouse. A mismatch raises and removes nothing.

- Fabric: Files/smoke in the Lakehouse, and the smoke table dbo.<FABRIC_SMOKE_TABLE>,
  through the OneLake API. A deleted table is followed by a SQL endpoint
  metadata refresh.
- Databricks: the Genie space "semantic-pharma P1 smoke" and the schema
  pharma_demo.p1_smoke.
- Local: the generated smoke parquet file.

The smoke logs in infra/smoke/logs are kept as evidence. The Aura smoke test
runs RETURN 1 only, so it leaves nothing behind.

``all`` deletes every resource the infra commands create, in reverse dependency
order. Each step runs the owning command's ``delete``. A failed step is reported
and the rest still run.
"""

from __future__ import annotations

import argparse
import dataclasses
import tempfile
from collections.abc import Callable
from pathlib import Path

from databricks.sdk.errors import DatabricksError
from databricks.sdk.service.dashboards import GenieSpace

from pharma_infra.core.cli import CommandGroup, add_group
from pharma_infra.core.context import REPO_DIR, Context, InfraError
from pharma_infra.core.names import (
    SMOKE_SCHEMA,
)
from pharma_infra.databricks import catalogs, federation, principals, warehouse
from pharma_infra.databricks.smoke import smoke_space_ids
from pharma_infra.fabric import capacity, workspace
from pharma_infra.fabric import principals as fabric_principals
from pharma_infra.fabric.smoke import (
    SMOKE_FABRIC_DIR,
    SMOKE_TABLE,
    LakehouseFolders,
    lakehouse_folders,
    refresh_label,
)
from pharma_infra.fabric.workspace import DEFAULT_LAKEHOUSE
from pharma_infra.neo4j import aura
from pharma_load.engines import EngineError
from pharma_load.fabric_api import FABRIC_API, Pacing
from pharma_load.fabric_loader import OneLakeApiLoader
from pharma_load.report import LoadError
from pharma_semantic.shared.errors import ConfigError
from pharma_settings import EnvFileError

SMOKE_WORK_DIR = "semantic-pharma-smoke"

SMOKE_EPILOG = """\
Removes every object the P1 smoke tests create. Infrastructure stays in place.
  Fabric:     Files/smoke in the Lakehouse, and the smoke table
              dbo.<FABRIC_SMOKE_TABLE>.
  Databricks: the Genie space "semantic-pharma P1 smoke" and the schema
              pharma_demo.p1_smoke.
  Local:      the generated smoke parquet file.
The smoke logs in infra/smoke/logs are kept as evidence.
The Aura smoke test runs RETURN 1 only, so it leaves nothing behind.

  --keep-fabric-table  Leave dbo.<FABRIC_SMOKE_TABLE> in place. Use this after the
                       P2 loader has loaded the real table under the same name.

Needs: FABRIC_WORKSPACE_NAME FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
       FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID, "az login" for the token
       DATABRICKS_CONFIG_PROFILE or DATABRICKS_HOST
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF)
       GENIE_PARENT_PATH for automatic deletion of a unique smoke Genie space
Cost: none. The warehouse is not needed. Fabric calls need the capacity active.
"""

ALL_EPILOG = """\
Deletes every resource the infra commands create, in reverse dependency order:
  smoke objects, the Aura instance, the OneLake federation objects and access
  connector, the Databricks role principals and groups, the Fabric role
  principals (Entra apps) and their group, the UC catalogs, the SQL warehouse,
  the Fabric workspace and the Fabric capacity.
Each step runs the owning command's delete. A failed step is reported and the
rest still run. Data in the catalogs, the Lakehouse and Aura is lost.
Without --yes it asks you to type 'delete everything'. The steps then do not
ask again.

Needs: the settings of each command it runs. A step whose settings are missing
       fails and is reported at the end. Set AURA_INSTANCE_ID to delete the
       Aura instance.
Cost: stops every charge. A paused capacity is resumed first so the Fabric
      workspace can be deleted. That bills for the few minutes the teardown takes.
"""
CONFIRM_PHRASE = "delete everything"
STEP_ERRORS = (
    InfraError,
    ConfigError,
    EnvFileError,
    DatabricksError,
    EngineError,
    LoadError,
)


def _schema_exists(ctx: Context, full_name: str) -> bool:
    """True when the schema exists. A dry run reports missing."""

    def call() -> bool:
        try:
            ctx.workspace().schemas.get(full_name)
        except DatabricksError as err:
            ctx.log(f"{full_name} is not readable: {err}")
            return False
        return True

    return ctx.read(f"schemas get {full_name} # existence check", call, False)


def _trash_space(ctx: Context, space_id: str) -> None:
    ctx.change(
        f"genie trash-space {space_id}",
        lambda: ctx.workspace().genie.trash_space(space_id),
    )


def verify_label(workspace_id: str, lakehouse_id: str) -> str:
    """The REST calls of ``OneLakeApiLoader.verify_target``."""
    workspace = f"{FABRIC_API}/workspaces/{workspace_id}"
    return (
        f"GET {workspace}, then GET {workspace}/lakehouses/{lakehouse_id} "
        "# target check"
    )


def _remove_fabric_smoke(
    ctx: Context,
    folders: LakehouseFolders,
    loader: OneLakeApiLoader,
    table: str | None,
) -> None:
    """Delete Files/smoke and, unless ``table`` is None, the smoke table.

    A deleted table is followed by a SQL endpoint metadata refresh, so the
    endpoint stops listing it.
    """
    files = f"Files/{SMOKE_FABRIC_DIR}"
    if folders.exists(files) or ctx.dry_run:
        folders.delete(files)
    if table is None:
        return
    deleted = False
    for path in (f"Tables/dbo/{table}", f"Tables/{table}"):
        if folders.exists(path) or ctx.dry_run:
            folders.delete(path)
            deleted = True
    if deleted:
        ctx.change(
            refresh_label(folders.workspace_id, folders.lakehouse_id),
            loader.refresh_metadata,
        )


def smoke(ctx: Context, keep_fabric_table: bool) -> int:
    """Remove the smoke files, the Genie space, the smoke schema and the table.

    ``keep_fabric_table`` leaves dbo.<FABRIC_SMOKE_TABLE> in place, for when the
    P2 loader has loaded the real table under the same name.

    The names are checked against the ids first, so a stale id raises
    ``LoadError`` before anything is removed.
    """
    ctx.require_env(
        "FABRIC_WORKSPACE_NAME", "FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID"
    )
    workspace_name = ctx.get("FABRIC_WORKSPACE_NAME")
    lakehouse = ctx.default_env("FABRIC_LAKEHOUSE_NAME", DEFAULT_LAKEHOUSE)
    folders = lakehouse_folders(ctx)
    loader = OneLakeApiLoader(
        ctx.azure(),
        folders.workspace_id,
        folders.lakehouse_id,
        pacing=Pacing(sleep=ctx.sleep),
    )
    ctx.read(
        verify_label(folders.workspace_id, folders.lakehouse_id),
        lambda: loader.verify_target(workspace_name, lakehouse),
        None,
    )
    table = ctx.default_env("FABRIC_SMOKE_TABLE", SMOKE_TABLE)
    schema = f"{ctx.resources.data_catalog}.{SMOKE_SCHEMA}"

    parent_path = ctx.get("GENIE_PARENT_PATH")
    genie_target = f", the smoke Genie space in {parent_path}" if parent_path else ""
    files = f"the smoke files in Lakehouse {lakehouse} of workspace {workspace_name}"
    if keep_fabric_table:
        ctx.confirm(
            f"Remove {files}{genie_target} and {schema}? The Fabric table is kept."
        )
    else:
        ctx.confirm(
            f"Remove {files}{genie_target}, {schema} and "
            f"Fabric table dbo.{table}? "
            "If P2 has loaded the real table, re-run with --keep-fabric-table."
        )

    _remove_fabric_smoke(ctx, folders, loader, None if keep_fabric_table else table)

    # Databricks Genie space
    if parent_path:
        placeholder = [
            GenieSpace(
                space_id="<space-id>",
                title=ctx.resources.smoke_genie_title,
                parent_path=parent_path,
            )
        ]
        space_ids = smoke_space_ids(ctx, placeholder, parent_path=parent_path)
        if len(space_ids) == 1:
            _trash_space(ctx, space_ids[0])
        elif space_ids:
            ctx.warn(
                f"Found multiple matching Genie spaces in {parent_path}: "
                f"{', '.join(space_ids)}. "
                "Verify which space belongs to this deployment."
            )
    else:
        ctx.warn("Skipping smoke Genie cleanup. To scope it, set GENIE_PARENT_PATH.")

    # Databricks smoke schema
    if _schema_exists(ctx, schema) or ctx.dry_run:
        ctx.change(
            f"schemas delete {schema} --force",
            lambda: ctx.workspace().schemas.delete(schema, force=True),
        )

    # Local smoke parquet, written by pharma-infra fabric smoke-load
    ctx.run(["rm", "-rf", str(Path(tempfile.gettempdir()) / SMOKE_WORK_DIR)])
    logs = ctx.log_dir
    shown = logs.relative_to(REPO_DIR) if logs.is_relative_to(REPO_DIR) else logs
    ctx.log(f"Smoke cleanup finished. Logs kept in {shown}.")
    return 0


def _capacity_paused(ctx: Context) -> bool:
    """True when the Fabric capacity exists and is paused.

    False when a capacity setting is unset, when the capacity is not found,
    and in a dry run, which reads nothing. Any other failed read raises
    ``InfraError``, so ``teardown all`` stops before it deletes anything.
    """
    names = ("AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "FABRIC_CAPACITY_NAME")
    if not all(ctx.get(name) for name in names):
        return False
    return capacity.state(ctx) == "Paused"


def _steps(ctx: Context) -> list[tuple[str, Callable[[], object]]]:
    """Every delete step, in reverse dependency order."""
    steps: list[tuple[str, Callable[[], object]]] = []
    if _capacity_paused(ctx):
        steps.append(
            ("Resume Fabric capacity for teardown", lambda: capacity.run(ctx, "resume"))
        )
    steps.append(("Smoke objects", lambda: smoke(ctx, keep_fabric_table=False)))
    if ctx.get("AURA_INSTANCE_ID"):
        steps.append(("Aura instance", lambda: aura.run(ctx, "delete")))
    elif ctx.dry_run:
        ctx.log(
            "[dry-run] Would delete the Aura instance once AURA_INSTANCE_ID is set."
        )
    else:
        ctx.warn("AURA_INSTANCE_ID is not set. Skipping the Aura instance.")
    steps += [
        ("OneLake federation", lambda: federation.run(ctx, "delete")),
        ("Role principals and groups", lambda: principals.run(ctx, "delete")),
        ("Fabric role principals", lambda: fabric_principals.run(ctx, "delete")),
        ("UC catalogs", lambda: catalogs.run(ctx, "delete")),
        ("SQL warehouse", lambda: warehouse.run(ctx, "delete")),
        ("Fabric workspace and Lakehouse", lambda: workspace.run(ctx, "delete")),
        ("Fabric capacity", lambda: capacity.run(ctx, "delete")),
    ]
    return steps


def teardown_all(ctx: Context) -> int:
    """Delete every resource. Returns 1 when any step failed.

    The steps run with ``--yes``, so the one 'delete everything' question is
    the only prompt.
    """
    if not ctx.dry_run and not ctx.assume_yes:
        if not ctx.interactive():
            raise InfraError("Run from a terminal, or pass --yes.")
        answer = ctx.ask(
            "This deletes every semantic-pharma resource and its data. "
            f"Type '{CONFIRM_PHRASE}' to continue: "
        )
        if answer.strip() != CONFIRM_PHRASE:
            raise InfraError("Stopped by user.")
    child = dataclasses.replace(ctx, assume_yes=True)
    failed: list[str] = []
    for name, step in _steps(child):
        ctx.log("")
        ctx.log(f"=== {name}")
        try:
            step()
        except STEP_ERRORS as err:
            ctx.warn(f"Step failed: {name}: {err}")
            failed.append(name)
    ctx.log("")
    if failed:
        ctx.warn(f"Teardown finished with failures: {', '.join(failed)}")
        ctx.warn("Check each one by hand. A resource left running keeps billing.")
        return 1
    ctx.log(
        "Teardown finished. Check the Azure portal, the Databricks account console "
        "and the Aura console for leftovers."
    )
    return 0


def register(
    platforms: argparse._SubParsersAction[argparse.ArgumentParser],
    flags: argparse.ArgumentParser,
) -> None:
    group: CommandGroup = add_group(
        platforms, flags, "teardown", "remove the smoke objects or every resource"
    )
    parser = group.command(
        "smoke",
        "remove every object the smoke tests create",
        SMOKE_EPILOG,
        lambda args, ctx: smoke(ctx, args.keep_fabric_table),
    )
    parser.add_argument(
        "--keep-fabric-table",
        action="store_true",
        help="leave dbo.<FABRIC_SMOKE_TABLE> in place",
    )
    group.command(
        "all",
        "delete every resource the infra commands create",
        ALL_EPILOG,
        lambda args, ctx: teardown_all(ctx),
    )
