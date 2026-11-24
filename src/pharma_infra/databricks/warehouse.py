"""``pharma-infra databricks warehouse``: the serverless SQL warehouse.

``create`` makes a serverless PRO warehouse with one cluster, tags it
``project=semantic-pharma`` and writes its id to the root ``.env`` as
DATABRICKS_WAREHOUSE_ID. ``delete`` removes only the warehouse in
DATABRICKS_WAREHOUSE_ID, and only when it carries that tag.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError

if TYPE_CHECKING:
    from databricks.sdk.service.sql import (
        CreateWarehouseResponse,
        EndpointInfo,
        EndpointTags,
        GetWarehouseResponse,
    )

DEFAULT_NAME = "pharma-serverless"
DEFAULT_SIZE = "2X-Small"
DEFAULT_AUTO_STOP_MINS = "5"
PROJECT_TAG = ("project", "semantic-pharma")
# The shared warehouse other projects use. delete refuses it in every case.
SHARED_WAREHOUSE_ID = "1ad956697a680c71"
ENV_NOTE = "Written by pharma-infra databricks warehouse create"

EPILOG = """\
actions:
  create  Create the serverless SQL warehouse, or reuse the one with the same name.
          Tags a new warehouse project=semantic-pharma and writes
          DATABRICKS_WAREHOUSE_ID to .env.
  show    Print the warehouse called DATABRICKS_WAREHOUSE_NAME as JSON.
  stop    Stop that warehouse now instead of waiting for auto-stop.
  delete  Delete the warehouse in DATABRICKS_WAREHOUSE_ID. Only a warehouse that
          create made, with the tag project=semantic-pharma, is deleted. The
          shared warehouse 1ad956697a680c71 is never deleted.

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a workspace admin
       DATABRICKS_WAREHOUSE_NAME (default pharma-serverless)
       DATABRICKS_WAREHOUSE_SIZE (default 2X-Small)
       DATABRICKS_WAREHOUSE_AUTO_STOP_MINS (default 5)
       DATABRICKS_WAREHOUSE_ID (delete only)
Cost: the warehouse bills about 4 DBU per hour at 2X-Small (roughly $3 per hour)
while it runs. It starts on create and stops after
DATABRICKS_WAREHOUSE_AUTO_STOP_MINS idle minutes.
"""


def _settings(ctx: Context) -> tuple[str, str, int]:
    name = ctx.default_env("DATABRICKS_WAREHOUSE_NAME", DEFAULT_NAME)
    size = ctx.default_env("DATABRICKS_WAREHOUSE_SIZE", DEFAULT_SIZE)
    mins = ctx.default_env(
        "DATABRICKS_WAREHOUSE_AUTO_STOP_MINS", DEFAULT_AUTO_STOP_MINS
    )
    if not mins.isdigit():
        raise InfraConfigError(
            f"DATABRICKS_WAREHOUSE_AUTO_STOP_MINS must be a whole number, not {mins!r}"
        )
    return name, size, int(mins)


def project_tags() -> EndpointTags:
    """The tag that marks a warehouse this tool created."""
    from databricks.sdk.service.sql import EndpointTagPair, EndpointTags

    key, value = PROJECT_TAG
    return EndpointTags(custom_tags=[EndpointTagPair(key=key, value=value)])


def has_project_tag(info: GetWarehouseResponse) -> bool:
    tags = info.tags.custom_tags if info.tags else None
    return any((tag.key, tag.value) == PROJECT_TAG for tag in tags or [])


def warehouse_id_by_name(ctx: Context, name: str) -> str:
    """The id of the warehouse called ``name``, or empty. A dry run finds none."""
    none: list[EndpointInfo] = []
    warehouses = ctx.read(
        "list SQL warehouses", lambda: list(ctx.workspace().warehouses.list()), none
    )
    return next((w.id or "" for w in warehouses if w.name == name), "")


def _create(ctx: Context) -> None:
    from databricks.sdk.service.sql import CreateWarehouseRequestWarehouseType

    name, size, mins = _settings(ctx)
    wh_id = warehouse_id_by_name(ctx, name)
    if wh_id:
        ctx.log(f"Warehouse {name} already exists with id {wh_id}.")
        info = ctx.read(
            f"get SQL warehouse {wh_id}",
            lambda: ctx.workspace().warehouses.get(wh_id),
            None,
        )
        if info is not None and not has_project_tag(info):
            key, value = PROJECT_TAG
            ctx.warn(
                f"Warehouse {name} has no tag {key}={value}, so "
                "pharma-infra databricks warehouse delete will refuse it."
            )
    else:
        ctx.confirm(
            f"Create serverless SQL warehouse {name} ({size}, auto-stop {mins} min)? "
            "It bills about $3 per hour while running."
        )
        key, value = PROJECT_TAG
        # The API returns the new id at once. The warehouse keeps starting.
        created = ctx.change(
            f"create SQL warehouse {name}: size {size}, auto-stop {mins} min, "
            f"serverless PRO, 1 cluster, tag {key}={value}",
            lambda: ctx.workspace().warehouses.create(
                name=name,
                cluster_size=size,
                auto_stop_mins=mins,
                enable_serverless_compute=True,
                warehouse_type=CreateWarehouseRequestWarehouseType.PRO,
                min_num_clusters=1,
                max_num_clusters=1,
                tags=project_tags(),
            ),
        )
        response = (
            cast("CreateWarehouseResponse", created.response) if created else None
        )
        wh_id = (response.id if response else None) or "<warehouse-id>"
    previous = ctx.get("DATABRICKS_WAREHOUSE_ID")
    if previous and previous != wh_id:
        ctx.log(f"DATABRICKS_WAREHOUSE_ID was {previous}. Replacing it with {wh_id}.")
    ctx.save_env({"DATABRICKS_WAREHOUSE_ID": wh_id}, ENV_NOTE)


def _id_or_placeholder(ctx: Context, name: str) -> str:
    wh_id = warehouse_id_by_name(ctx, name)
    if wh_id:
        return wh_id
    if ctx.dry_run:
        return "<warehouse-id>"
    raise InfraError(f"No warehouse called {name}.")


def _show(ctx: Context) -> None:
    name, _, _ = _settings(ctx)
    wh_id = _id_or_placeholder(ctx, name)
    info = ctx.read(
        f"get SQL warehouse {wh_id}",
        lambda: ctx.workspace().warehouses.get(wh_id).as_dict(),
        {"id": wh_id, "name": name},
    )
    print(json.dumps(info, indent=2))


def _stop(ctx: Context) -> None:
    name, _, _ = _settings(ctx)
    wh_id = _id_or_placeholder(ctx, name)
    # stop returns at once. The warehouse finishes stopping on its own.
    ctx.change(
        f"stop SQL warehouse {wh_id}",
        lambda: ctx.workspace().warehouses.stop(wh_id),
    )


def _delete(ctx: Context) -> None:
    from databricks.sdk.errors import NotFound
    from databricks.sdk.service.sql import GetWarehouseResponse

    ctx.require_env("DATABRICKS_WAREHOUSE_ID")
    wh_id = ctx.get("DATABRICKS_WAREHOUSE_ID")
    if wh_id == SHARED_WAREHOUSE_ID:
        raise InfraError(
            f"Warehouse {wh_id} is the shared warehouse. It is never deleted."
        )

    def get() -> GetWarehouseResponse | None:
        try:
            return ctx.workspace().warehouses.get(wh_id)
        except NotFound:
            return None

    placeholder: GetWarehouseResponse | None = GetWarehouseResponse(
        id=wh_id, name="<warehouse-name>", tags=project_tags()
    )
    info = ctx.read(f"get SQL warehouse {wh_id}", get, placeholder)
    if info is None:
        ctx.log(f"Warehouse {wh_id} does not exist.")
        return
    key, value = PROJECT_TAG
    if ctx.dry_run:
        ctx.log(
            f"[dry-run] Would refuse the warehouse unless it has tag {key}={value}."
        )
    if not has_project_tag(info):
        raise InfraError(
            f"Warehouse {info.name} ({wh_id}) has no tag {key}={value}, so this "
            "tool did not create it. Not deleting it. Delete it by hand if you "
            "are sure."
        )
    ctx.confirm(f"Delete SQL warehouse {info.name} ({wh_id})?")
    ctx.change(
        f"delete SQL warehouse {wh_id}",
        lambda: ctx.workspace().warehouses.delete(wh_id),
    )


def run(ctx: Context, action: str) -> int:
    """Create, show, stop or delete the serverless SQL warehouse."""
    match action:
        case "create":
            _create(ctx)
        case "show":
            _show(ctx)
        case "stop":
            _stop(ctx)
        case "delete":
            _delete(ctx)
        case _:
            raise InfraError(f"unknown warehouse action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "warehouse",
        "manage the serverless SQL warehouse",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument("action", choices=["create", "show", "stop", "delete"])
