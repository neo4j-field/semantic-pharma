"""``pharma-infra fabric load``: every Fabric table through pharma-load, then verify."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from pharma_infra.core.cli import CommandGroup
from pharma_infra.core.context import Context
from pharma_load.cli import default_clients
from pharma_load.cli import main as pharma_load_main

EPILOG = """\
Runs pharma-load fabric for every Fabric table in --manifest, then pharma-load
verify --platform fabric unless --no-verify is passed. pharma-load uploads each
file through OneLake DFS, then loads it with the Load Schema Table API.

Needs: FABRIC_WORKSPACE_NAME FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID
       FABRIC_SQL_ENDPOINT, unless --no-verify is passed
       FABRIC_LAKEHOUSE_NAME (optional), "az login" for the token
Cost: draws a little Fabric capacity. The capacity must be active.
"""


def run(
    ctx: Context,
    manifest: Path,
    *,
    verify: bool = True,
    run_pharma_load: Callable[..., int] = pharma_load_main,
) -> int:
    """Load every Fabric table in the manifest with pharma-load, then verify it."""
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    ctx.require_env("FABRIC_WORKSPACE_ID", "FABRIC_LAKEHOUSE_ID")
    if verify:
        ctx.require_env("FABRIC_SQL_ENDPOINT")
    steps = [["fabric", "--manifest", str(manifest)]]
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


def register(group: CommandGroup) -> None:
    parser = group.command(
        "load",
        "load every Fabric table and verify it",
        EPILOG,
        lambda args, ctx: run(ctx, args.manifest, verify=not args.no_verify),
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/manifest.json"),
        help="manifest path",
    )
    parser.add_argument(
        "--no-verify", action="store_true", help="skip pharma-load verify"
    )
