"""Approved live action: redeploy Genie.

The script calls guard.require_ready() first and loads nothing when the guard
refuses. It then loads the settings, refuses the shared warehouse
1ad956697a680c71, signs in and refuses a Genie space that runs on the shared
warehouse, all before any write. Both checks follow federation_check.py.

It compiles the deploy plan with ``pharma-dbx compile`` from the repo's
data/manifest.json and data/ into a temporary folder, so nothing in the git
worktree changes. It then runs ``pharma-dbx deploy --section genie`` on that
plan, so only the Genie space step runs. Deploy updates the space in
PHARMA_GENIE_SPACE_ID on DATABRICKS_WAREHOUSE_ID. Every other default is the
CLI's own. A step that exits nonzero stops the script with exit 1.

It prints one line per step and last the Genie space id.
"""

import sys
import tempfile
from pathlib import Path

# Python puts this script's folder on sys.path, so guard imports by its bare
# name. Mypy's package bases name it scripts.live.guard instead.
import guard  # type: ignore[import-not-found]
from databricks.sdk.errors import DatabricksError

from pharma_eval.agent.config import DATABRICKS_ENV_DEFAULTS
from pharma_infra.core.context import Context, InfraError
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID
from pharma_semantic.databricks.cli import main as pharma_dbx

WAREHOUSE_ENV = DATABRICKS_ENV_DEFAULTS["warehouse_id_env"]
SPACE_ENV = DATABRICKS_ENV_DEFAULTS["genie_space_id_env"]
SECTION = "genie"


def run(step: str, argv: list[str]) -> None:
    print(step, flush=True)
    if code := pharma_dbx(argv):
        sys.exit(f"redeploy Genie stopped: pharma-dbx {argv[0]} exited {code}")


def main() -> None:
    guard.require_ready()
    print("guard passed")
    ctx = Context.create(dry_run=False, assume_yes=False)
    try:
        ctx.require_env(WAREHOUSE_ENV, SPACE_ENV)
    except InfraError as err:
        sys.exit(f"redeploy Genie refused: {err}")
    warehouse_id: str = ctx.get(WAREHOUSE_ENV)
    space_id: str = ctx.get(SPACE_ENV)
    if warehouse_id == SHARED_WAREHOUSE_ID:
        sys.exit(f"redeploy Genie refused: {warehouse_id} is the shared warehouse")
    try:
        space_warehouse = ctx.workspace().genie.get_space(space_id).warehouse_id
    except (DatabricksError, InfraError, ValueError) as err:
        sys.exit(f"redeploy Genie could not sign in: {err}")
    if space_warehouse == SHARED_WAREHOUSE_ID:
        sys.exit(
            f"redeploy Genie refused: Genie space {space_id} runs on"
            f" {space_warehouse}, the shared warehouse"
        )
    print(f"warehouse {warehouse_id}, Genie space {space_id} on {space_warehouse}")
    data = guard.ROOT / "data"
    with tempfile.TemporaryDirectory() as out:
        plan = Path(out) / "deploy_plan.json"
        compile_argv = ["compile", "--manifest", str(data / "manifest.json")]
        compile_argv += ["--data", str(data), "--out", out]
        run("compiling the deploy plan from the root data", compile_argv)
        run(
            f"deploying the {SECTION} section",
            ["deploy", "--plan", str(plan), "--section", SECTION],
        )
    print(f"done: Genie space {space_id} redeployed")


if __name__ == "__main__":
    main()
