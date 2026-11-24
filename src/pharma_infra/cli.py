"""``pharma-infra``: the infra scripts as one uv console script.

    uv run pharma-infra fabric capacity create|suspend|resume|show|delete
    uv run pharma-infra fabric workspace create|show|delete
    uv run pharma-infra fabric smoke-load [--method api|fab]
    uv run pharma-infra fabric smoke-tsql
    uv run pharma-infra fabric load [--manifest data/manifest.json] [--method api|fab]
    uv run pharma-infra fabric principals create|show|delete
    uv run pharma-infra databricks smoke-federation

Every command takes ``--dry-run`` and ``--yes`` after the command name.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from pharma_infra import databricks, fabric, principals
from pharma_infra.common import Context, InfraConfigError, InfraError
from pharma_load.engines import EngineError
from pharma_load.report import LoadError
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_FAILED
from pharma_semantic.shared.errors import ConfigError

CAPACITY_EPILOG = """\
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

WORKSPACE_EPILOG = """\
actions:
  create  Create the workspace on FABRIC_CAPACITY_NAME, then the Lakehouse
          with schemas enabled.
  show    Print the ids and the SQL analytics endpoint. Copy them into infra/.env.
  delete  Delete the workspace and everything in it, including the Lakehouse.

Needs: FABRIC_WORKSPACE_NAME, FABRIC_CAPACITY_NAME (create only)
       FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
Run "fab auth login" first. The workspace name must not contain spaces or slashes.
"""

SMOKE_LOAD_EPILOG = """\
Loads data/fabric/dbo/<FABRIC_SMOKE_TABLE>.parquet if the generator has written it.
Otherwise it writes the five-row MATERIAL_NDC_XREF smoke file. The file goes to
Files/smoke in the Lakehouse, then into Tables/dbo/<table>.

  --method api  OneLake DFS upload, then the Load Schema Table (beta) API. Default.
  --method fab  fab cp, then fab table load. fab table load does not support
                schema-enabled Lakehouses (fabric-cli issue #279), so expect a FAIL.

Needs: FABRIC_WORKSPACE_NAME FABRIC_LAKEHOUSE_NAME (default SUPPLY_DEMO)
       FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID (--method api), "az login" for the token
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

LOAD_EPILOG = """\
Runs "pharma-load fabric" for every Fabric table in the manifest, then
"pharma-load verify --platform fabric". pharma-load writes its own JSON run log
next to the manifest.

Needs: FABRIC_WORKSPACE_NAME, FABRIC_WORKSPACE_ID FABRIC_LAKEHOUSE_ID (--method api),
       FABRIC_SQL_ENDPOINT (verify)
Cost: draws Fabric capacity. The capacity must be active.
"""

PRINCIPALS_EPILOG = """\
actions:
  create  Create or reuse one Entra app registration and service principal per role,
          named as in eval/config/principals.yaml. Adds them to the Entra group
          pharma-fabric-sps and gives each one Viewer on the workspace. Creates a
          client secret only for a role that has none in the secrets file, and
          writes the tenant id, client ids and secrets to
          $PHARMA_SECRETS_DIR/fabric_principals.env (mode 600).
  show    Print each app, its service principal, its secret expiry dates and the
          workspace roles. Never prints a secret.
  delete  Remove the workspace roles, delete the apps and the group, and remove
          the secrets file. Only apps and the group you own are deleted.

Needs: FABRIC_WORKSPACE_NAME, "az login" with rights to create app registrations
       and groups, "fab auth login"
       FABRIC_PRINCIPAL_SECRET_DAYS (default 30, at most 365)
A Fabric admin must then allow pharma-fabric-sps under the tenant setting
"Service principals can call Fabric public APIs".
Cost: none. Entra objects and workspace roles are free.
"""

SMOKE_FEDERATION_EPILOG = """\
Checks that supply_demo.dbo.<table> reads through OneLake federation:
  1. Logs the warehouse DBSQL version. Federation needs 2025.40 or later.
  2. The foreign table's row count matches the Lakehouse.
  3. For MATERIAL_NDC_XREF, every NDC is still dashed.
The Lakehouse count comes from the SQL analytics endpoint when FABRIC_SQL_ENDPOINT
is set. Otherwise it is FABRIC_SMOKE_EXPECTED_ROWS, or the row count of
data/fabric/dbo/<table>.parquet. Run after fabric smoke-load (or fabric load),
infra/databricks/federation.sh and infra/databricks/grants.sh.

Needs: DATABRICKS_WAREHOUSE_ID, DATABRICKS_CONFIG_PROFILE or DATABRICKS_HOST
       FABRIC_SMOKE_TABLE (default MATERIAL_NDC_XREF)
       FABRIC_SQL_ENDPOINT FABRIC_LAKEHOUSE_NAME (optional, for the live count)
Cost: a few warehouse queries plus Fabric capacity for the OneLake reads.
"""


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-infra",
        description="Create, smoke-test and remove the comparison's cloud resources.",
    )
    flags = argparse.ArgumentParser(add_help=False)
    flags.add_argument(
        "--dry-run", action="store_true", help="print commands without running them"
    )
    flags.add_argument(
        "--yes", "-y", action="store_true", help="answer yes to every confirmation"
    )
    platforms = parser.add_subparsers(dest="platform", required=True)

    def group(name: str, help_text: str) -> Callable[..., argparse.ArgumentParser]:
        commands = platforms.add_parser(name, help=help_text).add_subparsers(
            dest="command", required=True
        )

        def command(name: str, help_text: str, epilog: str) -> argparse.ArgumentParser:
            return commands.add_parser(
                name,
                parents=[flags],
                help=help_text,
                description=help_text,
                epilog=epilog,
                formatter_class=argparse.RawDescriptionHelpFormatter,
            )

        return command

    command = group("fabric", "Microsoft Fabric")
    capacity = command("capacity", "manage the Fabric capacity", CAPACITY_EPILOG)
    capacity.add_argument(
        "action", choices=["create", "suspend", "resume", "show", "delete"]
    )
    workspace = command(
        "workspace", "manage the workspace and the Lakehouse", WORKSPACE_EPILOG
    )
    workspace.add_argument("action", choices=["create", "show", "delete"])
    smoke_load = command(
        "smoke-load", "smoke test: load one parquet file into dbo", SMOKE_LOAD_EPILOG
    )
    smoke_load.add_argument("--method", choices=["api", "fab"], default="api")
    command("smoke-tsql", "smoke test: the T-SQL traps", SMOKE_TSQL_EPILOG)
    load = command("load", "load every Fabric table and verify it", LOAD_EPILOG)
    load.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/manifest.json"),
        help="manifest path",
    )
    load.add_argument("--method", choices=["api", "fab"], default="api")
    load.add_argument(
        "--no-verify", action="store_true", help="skip pharma-load verify"
    )
    principal_cmd = command(
        "principals", "manage the role service principals", PRINCIPALS_EPILOG
    )
    principal_cmd.add_argument("action", choices=["create", "show", "delete"])
    command = group("databricks", "Azure Databricks")
    command(
        "smoke-federation",
        "smoke test: read the Lakehouse through OneLake federation",
        SMOKE_FEDERATION_EPILOG,
    )
    return parser


def _run(args: argparse.Namespace, ctx: Context) -> int:
    match args.platform, args.command:
        case "fabric", "capacity":
            return fabric.capacity(ctx, args.action)
        case "fabric", "workspace":
            return fabric.workspace(ctx, args.action)
        case "fabric", "smoke-load":
            return fabric.smoke_load(ctx, args.method)
        case "fabric", "smoke-tsql":
            return fabric.smoke_tsql(ctx)
        case "fabric", "load":
            return fabric.load(
                ctx, args.manifest, args.method, verify=not args.no_verify
            )
        case "fabric", "principals":
            return principals.principals(ctx, args.action)
        case _:
            return databricks.smoke_federation(ctx)


def main(
    argv: Sequence[str] | None = None,
    make_context: Callable[..., Context] = Context.create,
) -> int:
    args = build_parser().parse_args(argv)
    try:
        ctx = make_context(dry_run=args.dry_run, assume_yes=args.yes)
        return _run(args, ctx)
    except (InfraConfigError, ConfigError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return EXIT_CONFIG
    except (InfraError, LoadError, EngineError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
