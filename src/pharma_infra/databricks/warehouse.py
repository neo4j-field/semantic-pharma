"""``pharma-infra databricks warehouse``: the serverless SQL warehouse.

``create`` makes a serverless PRO warehouse with one cluster, tags it
``project=semantic-pharma`` and writes its id to the root ``.env`` as
DATABRICKS_WAREHOUSE_ID. When DATABRICKS_WAREHOUSE_ID is set, every action uses
that warehouse. ``create``, ``stop`` and ``delete`` verify its name when
DATABRICKS_WAREHOUSE_NAME is set. ``delete`` removes that warehouse only when
it carries the project tag. When .env holds that id, delete empties
DATABRICKS_WAREHOUSE_ID there.
``stop`` and ``delete`` refuse the shared warehouse.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_settings import read_env_file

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
# The shared warehouse other projects use. stop and delete refuse it in every case.
SHARED_WAREHOUSE_ID = "1ad956697a680c71"
ENV_NOTE = "Written by pharma-infra databricks warehouse create"

EPILOG = """\
actions:
  create  With DATABRICKS_WAREHOUSE_ID set, report that warehouse and create
          nothing. Otherwise reuse the warehouse called DATABRICKS_WAREHOUSE_NAME
          when it has the tag project=semantic-pharma (a same-name warehouse
          without the tag stops create), or create a new tagged one. Writes
          DATABRICKS_WAREHOUSE_ID to .env.
  show    Print the warehouse as JSON: the one in DATABRICKS_WAREHOUSE_ID, or
          the one called DATABRICKS_WAREHOUSE_NAME when the id is empty.
  stop    Stop that warehouse now instead of waiting for auto-stop. The shared
          warehouse 1ad956697a680c71 is never stopped.
  delete  Delete the warehouse in DATABRICKS_WAREHOUSE_ID, then empty that
          setting in .env when .env holds the same id. Only a warehouse that
          create made, with the tag project=semantic-pharma, is deleted. The
          shared warehouse 1ad956697a680c71 is never deleted. A warehouse not
          found in the workspace keeps DATABRICKS_WAREHOUSE_ID, with a warning.

Needs: DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST with auth) for a workspace admin
       DATABRICKS_WAREHOUSE_ID (needed by delete; when set, every action uses it)
       DATABRICKS_WAREHOUSE_NAME (default pharma-serverless when finding by name;
       when explicitly set, must match the id for create, stop and delete)
       DATABRICKS_WAREHOUSE_SIZE (default 2X-Small)
       DATABRICKS_WAREHOUSE_AUTO_STOP_MINS (default 5)
Cost: the warehouse bills about 4 DBU per hour at 2X-Small (roughly $3 per hour)
while it runs. It starts on create and stops after
DATABRICKS_WAREHOUSE_AUTO_STOP_MINS idle minutes.
"""


def _settings(ctx: Context) -> tuple[str, str, int]:
    name = ctx.get("DATABRICKS_WAREHOUSE_NAME") or DEFAULT_NAME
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


def set_in_shell(ctx: Context, name: str) -> bool:
    """True when the shell, not the settings file, supplies ``name``.

    Like ``pharma_settings.shell_overrides``, but a name the file lacks counts
    too. A shell value equal to the file value cannot be told apart.
    """
    value = ctx.get(name)
    if not value:
        return False
    path = ctx.env_file
    stored = read_env_file(path) if path.is_file() else {}
    return stored.get(name) != value


def empty_setting(ctx: Context, name: str, value: str, what: str, note: str) -> None:
    """Empty ``name`` in the settings file when it holds ``value``.

    A different value in the file still points at something that exists, so
    it is kept with a warning that prints no value. Warn too when the shell
    still sets ``name``.
    """
    path = ctx.env_file
    stored = (read_env_file(path) if path.is_file() else {}).get(name, "")
    in_shell = set_in_shell(ctx, name)
    if stored == value:
        ctx.save_env({name: ""}, note)
    elif stored:
        ctx.warn(f"{name} in {path} holds a different {what}. Keeping it.")
    if in_shell and not ctx.dry_run:
        ctx.warn(f"{name} is still set in your shell. Unset it there too.")


def is_deleted(info: GetWarehouseResponse) -> bool:
    """True for a warehouse that is deleted or being deleted."""
    from databricks.sdk.service.sql import State

    return info.state in (State.DELETED, State.DELETING)


def _no_warehouse(ctx: Context, wh_id: str, reason: str) -> InfraError:
    if set_in_shell(ctx, "DATABRICKS_WAREHOUSE_ID"):
        fix = (
            f"DATABRICKS_WAREHOUSE_ID={wh_id} is set in your shell. Unset it or fix it."
        )
    else:
        fix = f"Empty DATABRICKS_WAREHOUSE_ID in {ctx.env_file} or fix it."
    return InfraError(f"{reason} {fix}")


def _get_set_id(ctx: Context, wh_id: str) -> GetWarehouseResponse | None:
    """The warehouse in DATABRICKS_WAREHOUSE_ID. A dry run returns None.

    A deleted or deleting warehouse counts as missing.
    """
    from databricks.sdk.errors import NotFound

    def get() -> GetWarehouseResponse:
        try:
            info = ctx.workspace().warehouses.get(wh_id)
        except NotFound as err:
            raise _no_warehouse(
                ctx,
                wh_id,
                f"DATABRICKS_WAREHOUSE_ID is {wh_id}, but no warehouse has that id.",
            ) from err
        if is_deleted(info):
            state = info.state.value if info.state else ""
            raise _no_warehouse(
                ctx,
                wh_id,
                f"DATABRICKS_WAREHOUSE_ID is {wh_id}, but that warehouse is {state}.",
            )
        return info

    return ctx.read(f"get SQL warehouse {wh_id}", get, None)


def _verify_name(
    ctx: Context, warehouse_id: str, warehouse: GetWarehouseResponse
) -> None:
    name = ctx.get("DATABRICKS_WAREHOUSE_NAME")
    if name and warehouse.name != name:
        raise InfraError(
            f"DATABRICKS_WAREHOUSE_NAME is {name!r}, but warehouse {warehouse_id} "
            f"is named {warehouse.name!r}. Check DATABRICKS_WAREHOUSE_ID."
        )


def verify_named_warehouse(ctx: Context, warehouse_id: str) -> None:
    """Verify an explicitly configured warehouse name before changing its ACL."""
    if ctx.get("DATABRICKS_WAREHOUSE_NAME"):
        info = _get_set_id(ctx, warehouse_id)
        if info is not None:
            _verify_name(ctx, warehouse_id, info)


def _create(ctx: Context) -> None:
    from databricks.sdk.service.sql import CreateWarehouseRequestWarehouseType

    name, size, mins = _settings(ctx)
    key, value = PROJECT_TAG
    set_id = ctx.get("DATABRICKS_WAREHOUSE_ID")
    if set_id:
        info = _get_set_id(ctx, set_id)
        if info is not None:
            _verify_name(ctx, set_id, info)
        label = info.name if info is not None else "<warehouse-name>"
        ctx.log(
            f"DATABRICKS_WAREHOUSE_ID is set: warehouse {label} ({set_id}) exists. "
            "Creating nothing."
        )
        if info is not None and not has_project_tag(info):
            ctx.warn(
                f"Warehouse {label} has no tag {key}={value}, so "
                "pharma-infra databricks warehouse delete will refuse it."
            )
        return
    wh_id = warehouse_id_by_name(ctx, name)
    if wh_id:
        info = ctx.read(
            f"get SQL warehouse {wh_id}",
            lambda: ctx.workspace().warehouses.get(wh_id),
            None,
        )
        if info is not None and is_deleted(info):
            state = info.state.value if info.state else ""
            ctx.log(f"Warehouse {name} ({wh_id}) is {state}. Creating a new one.")
            wh_id = ""
        elif info is not None and not has_project_tag(info):
            raise InfraError(
                f"Warehouse {name} ({wh_id}) exists but has no tag {key}={value}, "
                "so this tool did not create it. To reuse it on purpose, set "
                f"DATABRICKS_WAREHOUSE_ID={wh_id} in {ctx.env_file}. Otherwise set "
                "DATABRICKS_WAREHOUSE_NAME to a new name."
            )
        else:
            ctx.log(f"Warehouse {name} already exists with id {wh_id}. Reusing it.")
    if not wh_id:
        ctx.confirm(
            f"Create serverless SQL warehouse {name} ({size}, auto-stop {mins} min)? "
            "It bills about $3 per hour while running."
        )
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
    ctx.save_env({"DATABRICKS_WAREHOUSE_ID": wh_id}, ENV_NOTE)


def _id_or_placeholder(ctx: Context, name: str) -> str:
    """DATABRICKS_WAREHOUSE_ID, or else the id of the warehouse called ``name``."""
    if set_id := ctx.get("DATABRICKS_WAREHOUSE_ID"):
        return set_id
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
    if not ctx.dry_run:
        ctx.log(f"Warehouse {wh_id} state: {info.get('state') or 'unknown'}")
    print(json.dumps(info, indent=2))


def _refuse_shared(wh_id: str, action: str) -> None:
    """Stop before ``action`` touches the shared warehouse."""
    if wh_id == SHARED_WAREHOUSE_ID:
        raise InfraError(
            f"Warehouse {wh_id} is the shared warehouse. It is never {action}."
        )


def _stop(ctx: Context) -> None:
    name, _, _ = _settings(ctx)
    wh_id = _id_or_placeholder(ctx, name)
    _refuse_shared(wh_id, "stopped")
    info = ctx.read(
        f"get SQL warehouse {wh_id}",
        lambda: ctx.workspace().warehouses.get(wh_id),
        None,
    )
    if info is not None:
        _verify_name(ctx, wh_id, info)
        state = info.state.value if info.state else "unknown"
        ctx.log(f"Warehouse {wh_id} state: {state}")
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
    _refuse_shared(wh_id, "deleted")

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
        # Not found may mean the wrong workspace, so keep the id.
        host = ctx.get("DATABRICKS_HOST") or ctx.workspace().config.host
        ctx.warn(
            f"Warehouse {wh_id} was not found on {host}. Keeping "
            "DATABRICKS_WAREHOUSE_ID. Empty it by hand once you confirm it is gone."
        )
        return
    if not ctx.dry_run:
        _verify_name(ctx, wh_id, info)
    if is_deleted(info):
        state = info.state.value if info.state else ""
        ctx.log(f"Warehouse {wh_id} is {state}.")
        empty_setting(ctx, "DATABRICKS_WAREHOUSE_ID", wh_id, "warehouse id", ENV_NOTE)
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
    empty_setting(ctx, "DATABRICKS_WAREHOUSE_ID", wh_id, "warehouse id", ENV_NOTE)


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
