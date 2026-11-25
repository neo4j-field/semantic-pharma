"""``pharma-infra fabric capacity``: the Fabric capacity, with azure-mgmt-fabric.

An F2 capacity bills about $0.36 per hour while active. Suspend stops the bill.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass

from azure.core.exceptions import AzureError, ResourceNotFoundError
from azure.core.polling import LROPoller
from azure.mgmt.fabric import FabricMgmtClient
from azure.mgmt.fabric.models import (
    CapacityAdministration,
    FabricCapacity,
    FabricCapacityProperties,
    ResourceState,
    RpSku,
    RpSkuTier,
)
from azure.mgmt.fabric.operations import FabricCapacitiesOperations

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_load.azure_errors import azure_reason

DEFAULT_SKU = "F2"

EPILOG = """\
actions:
  create   Create the capacity at FABRIC_CAPACITY_SKU (default F2).
           It starts active and billing.
  suspend  Pause the capacity. Billing stops. Workspaces on it become unavailable.
  resume   Start the capacity again. Billing restarts.
  show     Print the capacity state and SKU.
  delete   Delete the capacity. Workspaces on it lose their capacity.

Needs: AZURE_SUBSCRIPTION_ID AZURE_RESOURCE_GROUP FABRIC_CAPACITY_NAME
       AZURE_LOCATION FABRIC_CAPACITY_ADMINS (create only, comma separated
       UPNs or object ids)
Cost: an F2 capacity bills about $0.36 per hour while active. Suspend stops the bill.
"""


@dataclass(frozen=True)
class _Target:
    """The capacity the settings name."""

    subscription: str
    group: str
    name: str

    @property
    def path(self) -> str:
        """The ARM resource path, used in the REST labels."""
        return (
            f"/subscriptions/{self.subscription}/resourceGroups/{self.group}"
            f"/providers/Microsoft.Fabric/capacities/{self.name}"
        )


def _target(ctx: Context) -> _Target:
    ctx.require_env(
        "AZURE_SUBSCRIPTION_ID", "AZURE_RESOURCE_GROUP", "FABRIC_CAPACITY_NAME"
    )
    return _Target(
        ctx.get("AZURE_SUBSCRIPTION_ID"),
        ctx.get("AZURE_RESOURCE_GROUP"),
        ctx.get("FABRIC_CAPACITY_NAME"),
    )


@contextmanager
def _client(ctx: Context, target: _Target) -> Iterator[FabricMgmtClient]:
    """A client over the context credential. No request is sent until a call.

    A client that builds its own transport is closed on exit. A transport
    passed in through ``AzureAuth`` belongs to the caller and stays open.
    """
    auth = ctx.azure()
    if auth.transport is None:
        with FabricMgmtClient(auth.credential, target.subscription) as client:
            yield client
        return
    yield FabricMgmtClient(
        auth.credential, target.subscription, transport=auth.transport
    )


def _admins(ctx: Context) -> list[str]:
    """The comma separated admins, blanks dropped. None at all is a bad setting."""
    raw = ctx.get("FABRIC_CAPACITY_ADMINS").split(",")
    admins = [admin.strip() for admin in raw if admin.strip()]
    if not admins:
        raise InfraConfigError(
            "FABRIC_CAPACITY_ADMINS names no admin. "
            "Set it to comma separated UPNs or object ids."
        )
    return admins


def _read(
    ctx: Context, ops: FabricCapacitiesOperations, target: _Target
) -> FabricCapacity | None:
    """The capacity, or None when ARM answers 404. A dry run says None."""

    def call() -> FabricCapacity | None:
        try:
            return ops.get(target.group, target.name)
        except ResourceNotFoundError:
            return None
        except AzureError as exc:
            raise InfraError(
                f"Cannot read Fabric capacity {target.name}: {azure_reason(exc)}"
            ) from exc

    return ctx.read(f"GET {target.path}", call, None)


def _change(
    ctx: Context, label: str, what: str, start: Callable[[], LROPoller[object]]
) -> None:
    """Start a long-running change and wait for it. A dry run only logs."""

    def call() -> None:
        try:
            start().result()
        except AzureError as exc:
            raise InfraError(f"Cannot {what}: {azure_reason(exc)}") from exc

    ctx.change(label, call)


def _state(found: FabricCapacity) -> str:
    value = found.properties.state
    if value is None:
        raise InfraError(f"Fabric capacity {found.name} reports no state.")
    return value.value if isinstance(value, ResourceState) else value


def state(ctx: Context) -> str | None:
    """The capacity state, such as Active or Paused. None when it does not exist.

    A dry run sends no request and returns None. Any failed read other than a
    404 raises InfraError.
    """
    target = _target(ctx)
    with _client(ctx, target) as client:
        found = _read(ctx, client.fabric_capacities, target)
    return None if found is None else _state(found)


def run(ctx: Context, action: str) -> int:
    """Create, suspend, resume, show or delete the capacity with azure-mgmt-fabric.

    An F2 capacity bills about $0.36 per hour while active.
    """
    target = _target(ctx)
    sku = ctx.default_env("FABRIC_CAPACITY_SKU", DEFAULT_SKU)
    name = target.name
    with _client(ctx, target) as client:
        ops = client.fabric_capacities
        match action:
            case "create":
                ctx.require_env("AZURE_LOCATION", "FABRIC_CAPACITY_ADMINS")
                admins = _admins(ctx)
                if _read(ctx, ops, target) is not None:
                    ctx.log(f"Capacity {name} already exists. Nothing to create.")
                    return 0
                location = ctx.get("AZURE_LOCATION")
                ctx.confirm(
                    f"Create Fabric capacity {name} ({sku}) in {location}? "
                    "It bills while active (F2 is about $0.36 per hour)."
                )
                resource = FabricCapacity(
                    location=location,
                    sku=RpSku(name=sku, tier=RpSkuTier.FABRIC),
                    properties=FabricCapacityProperties(
                        administration=CapacityAdministration(members=admins)
                    ),
                    tags={"project": "semantic-pharma"},
                )
                _change(
                    ctx,
                    f"PUT {target.path}",
                    f"create Fabric capacity {name}",
                    lambda: ops.begin_create_or_update(target.group, name, resource),
                )
                ctx.log(
                    "Created. Suspend it when idle: "
                    "pharma-infra fabric capacity suspend"
                )
            case "suspend":
                _change(
                    ctx,
                    f"POST {target.path}/suspend",
                    f"suspend Fabric capacity {name}",
                    lambda: ops.begin_suspend(target.group, name),
                )
            case "resume":
                ctx.confirm(f"Resume Fabric capacity {name}? Billing restarts.")
                _change(
                    ctx,
                    f"POST {target.path}/resume",
                    f"resume Fabric capacity {name}",
                    lambda: ops.begin_resume(target.group, name),
                )
            case "show":
                found = _read(ctx, ops, target)
                if found is None:
                    if ctx.dry_run:
                        return 0
                    raise InfraError(f"Fabric capacity {name} does not exist.")
                shown = {
                    "name": found.name,
                    "state": _state(found),
                    "sku": found.sku.name,
                    "location": found.location,
                }
                sys.stdout.write(json.dumps(shown, indent=2) + "\n")
            case "delete":
                if _read(ctx, ops, target) is None and not ctx.dry_run:
                    ctx.log(f"Capacity {name} does not exist. Nothing to delete.")
                    return 0
                ctx.confirm(
                    f"Delete Fabric capacity {name}? "
                    "Workspaces on it stop working until reassigned."
                )
                _change(
                    ctx,
                    f"DELETE {target.path}",
                    f"delete Fabric capacity {name}",
                    lambda: ops.begin_delete(target.group, name),
                )
            case _:
                raise InfraError(f"unknown capacity action {action}")
    return 0


def register(group: CommandGroup) -> None:
    parser = group.command(
        "capacity",
        "manage the Fabric capacity",
        EPILOG,
        lambda args, ctx: run(ctx, args.action),
    )
    parser.add_argument(
        "action", choices=["create", "suspend", "resume", "show", "delete"]
    )
