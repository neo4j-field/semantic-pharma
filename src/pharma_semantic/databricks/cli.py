"""``pharma-dbx``: compile, deploy and snapshot the Databricks semantic layer."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import load_context
from pharma_semantic.databricks.snapshot import snapshot_dir
from pharma_semantic.shared.cli_common import (
    DEFAULT_DEV_QUESTIONS,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_OK,
    load_settings,
)
from pharma_semantic.shared.errors import ConfigError
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR

DEFAULT_OUT = Path("semantic/databricks")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pharma-dbx", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("compile", help="Compile the shared knowledge into artifacts.")
    c.add_argument("--manifest", type=Path, required=True, help="C1 manifest.json")
    c.add_argument(
        "--data",
        type=Path,
        help="Generator data dir with knowledge/ reference files. Without it the "
        "rows come from the imported reference files.",
    )
    c.add_argument("--knowledge", type=Path, default=DEFAULT_KNOWLEDGE_DIR)
    c.add_argument("--dev-questions", type=Path, default=DEFAULT_DEV_QUESTIONS)
    c.add_argument("--out", type=Path, default=DEFAULT_OUT)

    d = sub.add_parser("deploy", help="Run the deploy plan. Safe to run again.")
    d.add_argument(
        "--dry-run",
        action="store_true",
        help="Print every step without calling Databricks.",
    )
    d.add_argument("--plan", type=Path, default=DEFAULT_OUT / "deploy_plan.json")
    d.add_argument("--governance", choices=deploy.GOVERNANCE_CHOICES, default="direct")
    d.add_argument(
        "--only",
        choices=deploy.PHASES,
        help="Run one phase. Use 'metadata' to re-apply comments and tags after a "
        "data reload.",
    )
    d.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Fill a {{KEY}} placeholder, for example WAREHOUSE_ID=abc.",
    )
    d.add_argument(
        "--section",
        help="Run one plan section, for example 'pages' or 'domains'.",
    )
    d.add_argument(
        "--step",
        type=int,
        help="Run the one step at this index of the plan's steps list.",
    )
    d.add_argument(
        "--profile",
        default=os.environ.get("DATABRICKS_CONFIG_PROFILE"),
        help="Databricks config profile for a live deploy. Defaults to "
        "DATABRICKS_CONFIG_PROFILE.",
    )

    s = sub.add_parser("snapshot", help="Print the C4 layer snapshot hash.")
    s.add_argument("--dir", type=Path, default=DEFAULT_OUT)
    s.add_argument(
        "--serialized-space",
        type=Path,
        help="Hash this exported serialized_space instead of the compiled one.",
    )
    return parser


def _selection(args: argparse.Namespace) -> dict[str, Any]:
    return {
        "governance": args.governance,
        "only": args.only,
        "section": args.section,
        "step": args.step,
    }


def _live_deploy(
    args: argparse.Namespace, plan: dict[str, Any], variables: dict[str, str]
) -> int:
    """Check the variables, then run the steps against the workspace."""
    selection = _selection(args)
    steps = deploy.select_steps(plan, **selection)
    deploy.check_live(steps, variables)
    workspace = deploy.workspace_client(args.profile)
    client = deploy.LiveClient(workspace, variables)
    filters = "".join(
        f" {key}={selection[key]}"
        for key in ("section", "step")
        if selection[key] is not None
    )
    print(
        f"deploy host={workspace.config.host} warehouse={client.warehouse_id} "
        f"governance={args.governance} phase={args.only or 'all'}{filters} "
        f"steps={len(steps)}",
        flush=True,
    )
    count = deploy.run(plan, client, variables=variables, log=sys.stderr, **selection)
    if client.genie_space_id:
        print(f"Genie space {client.genie_action}: {client.genie_space_id}")
        print(f"Store it: --var {deploy.GENIE_SPACE_VAR}={client.genie_space_id}")
    return count


def main(argv: list[str] | None = None) -> int:
    load_settings("pharma-dbx")
    args = _parser().parse_args(argv)
    try:
        match args.command:
            case "compile":
                ctx = load_context(args.manifest, args.knowledge, args.data)
                report = compile_all(ctx, args.out, args.dev_questions)
                print(f"wrote {args.out}")
                print(f"layer snapshot {report['snapshot']}")
            case "deploy":
                plan = deploy.load_plan(args.plan)
                variables = deploy.parse_vars(args.var)
                if args.dry_run:
                    count = deploy.run(
                        plan,
                        deploy.DryRunClient(),
                        variables=variables,
                        **_selection(args),
                    )
                else:
                    count = _live_deploy(args, plan, variables)
                print(f"# {count} steps", file=sys.stderr)
            case "snapshot":
                print(
                    json.dumps(snapshot_dir(args.dir, args.serialized_space), indent=2)
                )
    except (ConfigError, FileNotFoundError) as exc:
        print(f"pharma-dbx: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except (deploy.DeployError, OSError) as exc:
        print(f"pharma-dbx: {exc}", file=sys.stderr)
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
