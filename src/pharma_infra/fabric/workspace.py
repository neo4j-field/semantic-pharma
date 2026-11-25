"""``pharma-infra fabric workspace``: the workspace and the schema-enabled Lakehouse.

The workspace has no charge of its own. Everything in it runs on the capacity.
``create`` writes the workspace id, the Lakehouse id and the SQL
analytics endpoint to the root ``.env``.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraError
from pharma_load.fabric_api import FabricApiError, FabricClient, Pacing
from pharma_load.fabric_items import FabricItems
from pharma_settings.resources import DEFAULT_NAMES

DEFAULT_LAKEHOUSE = DEFAULT_NAMES.lakehouse
GET_WORKSPACE = "Get Fabric workspace for FABRIC_WORKSPACE_ID"
GET_LAKEHOUSE = "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID"
_ID_KEYS = frozenset({"id", "workspaceId"})

EPILOG = """\
actions:
  create  Create the workspace on FABRIC_CAPACITY_NAME, then the Lakehouse
          with schemas enabled. Writes FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_ID
          and FABRIC_SQL_ENDPOINT to .env. Safe to re-run on an existing workspace.
  show    Print the ids and the SQL analytics endpoint. Writes nothing.
  delete  Delete the workspace and everything in it, including the Lakehouse.

Needs: FABRIC_WORKSPACE_NAME, FABRIC_CAPACITY_NAME (create only)
       FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
Run "fab auth login" first. The workspace name must not contain spaces or slashes.
"""


def workspace_path(ctx: Context) -> str:
    return f"{ctx.get('FABRIC_WORKSPACE_NAME')}.Workspace"


def lakehouse_path(ctx: Context) -> str:
    return f"{workspace_path(ctx)}/{ctx.resources.lakehouse}.Lakehouse"


def fab_exists(ctx: Context, path: str) -> bool:
    """True when ``fab exists`` reports the path. A dry run reports missing."""
    ctx.log(f"+ fab exists {path} # existence check")
    if ctx.dry_run:
        return False
    done = ctx.shell(["fab", "exists", path], ctx.env, capture=True)
    return re.search(r"\btrue\b", done.stdout, re.IGNORECASE) is not None


def _fab_get(ctx: Context, placeholder: str, path: str, query: str) -> str:
    return (
        ctx.capture(placeholder, ["fab", "get", path, "-q", query])
        .replace('"', "")
        .strip()
    )


def _items(ctx: Context) -> FabricItems:
    """The Fabric item calls. Building them sends nothing.

    Retries and polls wait through ``ctx.sleep``.
    """
    return FabricItems(FabricClient(ctx.azure(), Pacing(sleep=ctx.sleep)))


def _step[T](what: str, call: Callable[[], T]) -> T:
    """``call()``, naming ``what`` in a Fabric error of the same type and status."""
    try:
        return call()
    except FabricApiError as error:
        raise type(error)(
            f"{what} failed: {error}", status=error.status, error_code=error.error_code
        ) from error


def _check(what: str, *fields: tuple[str, str, str]) -> None:
    """Raise on the first ``(key, expected, actual)`` field that differs.

    Ids match in any case. Names must match exactly.
    """
    for key, expected, actual in fields:
        if key in _ID_KEYS:
            same = actual.casefold() == expected.casefold()
        else:
            same = actual == expected
        if not same:
            raise InfraError(f"{what}: expected {key} {expected!r}, got {actual!r}")


def _verify_workspace(ctx: Context, items: FabricItems) -> None:
    expected = ctx.get("FABRIC_WORKSPACE_ID")
    if not expected:
        raise InfraError(
            "FABRIC_WORKSPACE_ID is not set. Run pharma-infra fabric workspace create."
        )

    def call() -> None:
        found = _step(GET_WORKSPACE, lambda: items.get_workspace(expected))
        _check(
            GET_WORKSPACE,
            ("id", expected, found.id),
            ("displayName", ctx.get("FABRIC_WORKSPACE_NAME"), found.display_name),
        )

    ctx.read(f"GET /v1/workspaces/{expected}", call, None)


def _verify_lakehouse(ctx: Context, items: FabricItems) -> None:
    workspace_id = ctx.get("FABRIC_WORKSPACE_ID")
    expected = ctx.get("FABRIC_LAKEHOUSE_ID")
    if not expected:
        raise InfraError(
            "FABRIC_LAKEHOUSE_ID is not set. Run pharma-infra fabric workspace create."
        )

    def call() -> None:
        found = _step(
            GET_LAKEHOUSE, lambda: items.get_lakehouse(workspace_id, expected)
        )
        _check(
            GET_LAKEHOUSE,
            ("id", expected, found.id),
            ("workspaceId", workspace_id, found.workspace_id),
            ("displayName", ctx.resources.lakehouse, found.display_name),
        )

    path = f"/v1/workspaces/{workspace_id}/lakehouses/{expected}"
    ctx.read(f"GET {path}", call, None)


def verify_workspace_id(ctx: Context) -> None:
    """Check that the configured workspace ID identifies the named workspace."""
    _verify_workspace(ctx, _items(ctx))


def verify_workspace_ids(ctx: Context) -> None:
    """Check the configured IDs against the named workspace and Lakehouse."""
    items = _items(ctx)
    _verify_workspace(ctx, items)
    _verify_lakehouse(ctx, items)


def _ids(ctx: Context) -> dict[str, str]:
    """The workspace id, the Lakehouse id and the SQL endpoint. None is secret."""
    ws, lh = workspace_path(ctx), lakehouse_path(ctx)
    ids = {
        "FABRIC_WORKSPACE_ID": _fab_get(ctx, "<workspace-id>", ws, "id"),
        "FABRIC_LAKEHOUSE_ID": _fab_get(ctx, "<lakehouse-id>", lh, "id"),
        "FABRIC_SQL_ENDPOINT": _fab_get(
            ctx,
            "<sql-endpoint>",
            lh,
            "properties.sqlEndpointProperties.connectionString",
        ),
    }
    for name, value in ids.items():
        print(f"{name}={value}")
    return ids


def run(ctx: Context, action: str) -> int:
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
            ctx.save_env(_ids(ctx), "Written by pharma-infra fabric workspace create")
            ctx.log(
                "Next: set the workspace OneLake SAS setting by hand. "
                "See infra/README.md, Fabric settings."
            )
        case "show":
            _ids(ctx)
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


def register(group: CommandGroup) -> None:
    parser = group.command(
        "workspace",
        "manage the workspace and the Lakehouse",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "delete"])
