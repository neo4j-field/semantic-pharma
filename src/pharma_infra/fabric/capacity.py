"""``pharma-infra fabric capacity``: the Fabric capacity, with az fabric capacity.

An F2 capacity bills about $0.36 per hour while active. Suspend stops the bill.
"""

from __future__ import annotations

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context, InfraError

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


def run(ctx: Context, action: str) -> int:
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
