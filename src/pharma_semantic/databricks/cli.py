"""``pharma-dbx``: compile, deploy, validate and snapshot the Databricks semantic
layer, and export the live Genie space."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

from pharma_semantic.databricks import deploy, genie_check, genie_export, validate
from pharma_semantic.databricks.compile import build_plan, compile_all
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
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR, REPO_KNOWLEDGE_DIR
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

DEFAULT_OUT = Path("data/semantic/databricks")
COMMITTED_OUT = Path("semantic/databricks")
GENIE_PATHS_SHOWN = 40
DATA_HELP = (
    "Generator data dir with knowledge/ reference files. Without it the rows come "
    "from the imported reference files."
)


def _compiled_out() -> Path:
    if (DEFAULT_OUT / "deploy_plan.json").is_file():
        return DEFAULT_OUT
    return COMMITTED_OUT


def _target_plan(args: argparse.Namespace) -> dict[str, Any]:
    """The ``--plan`` file, or the plan built in memory from the compile inputs."""
    if args.plan is None:
        ctx = load_context(args.manifest, args.knowledge, args.data)
        return build_plan(ctx, args.dev_questions)
    path: Path = args.plan
    plan = deploy.load_plan(path, knowledge=args.knowledge)
    expected = ResourceNames.from_env().compiled_settings()
    actual = plan.get("resource_names", DEFAULT_NAMES.compiled_settings())
    if expected != actual:
        raise ConfigError(
            f"{path}: resource settings differ from the active environment. "
            "Compile for this environment before deploying or validating."
        )
    return plan


def _deployment_vars(items: list[str]) -> dict[str, str]:
    configured = {
        key: value
        for key, setting in (
            ("WAREHOUSE_ID", "DATABRICKS_WAREHOUSE_ID"),
            ("PARENT_PATH", "GENIE_PARENT_PATH"),
            (deploy.GENIE_SPACE_VAR, "PHARMA_GENIE_SPACE_ID"),
        )
        if (value := os.environ.get(setting))
    }
    return {**configured, **deploy.parse_vars(items)}


def _plan_inputs(p: argparse.ArgumentParser) -> None:
    """``--plan``, or the compile inputs that build the plan in memory."""
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--plan", type=Path, help="A compiled deploy_plan.json.")
    source.add_argument(
        "--manifest", type=Path, help="C1 manifest.json. Builds the plan in memory."
    )
    p.add_argument("--data", type=Path, help=DATA_HELP)
    p.add_argument("--dev-questions", type=Path, default=DEFAULT_DEV_QUESTIONS)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pharma-dbx", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    c = sub.add_parser("compile", help="Compile the shared knowledge into artifacts.")
    c.add_argument("--manifest", type=Path, required=True, help="C1 manifest.json")
    c.add_argument("--data", type=Path, help=DATA_HELP)
    c.add_argument("--knowledge", type=Path, default=DEFAULT_KNOWLEDGE_DIR)
    c.add_argument("--dev-questions", type=Path, default=DEFAULT_DEV_QUESTIONS)
    c.add_argument("--out", type=Path, default=DEFAULT_OUT)

    d = sub.add_parser("deploy", help="Run the deploy plan. Safe to run again.")
    d.add_argument(
        "--dry-run",
        action="store_true",
        help="Print every step without calling Databricks.",
    )
    _plan_inputs(d)
    d.add_argument(
        "--knowledge",
        type=Path,
        default=REPO_KNOWLEDGE_DIR,
        help="Use the same knowledge directory that compiled a renamed plan.",
    )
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

    v = sub.add_parser(
        "validate",
        help="Create the plan's functions and metric views in a scratch schema, "
        "report each one Databricks rejects, then drop the schema.",
    )
    v.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the statements without calling Databricks.",
    )
    _plan_inputs(v)
    v.add_argument(
        "--knowledge",
        type=Path,
        default=REPO_KNOWLEDGE_DIR,
        help="Use the same knowledge directory that compiled a renamed plan.",
    )
    v.add_argument("--governance", choices=deploy.GOVERNANCE_CHOICES, default="direct")
    v.add_argument(
        "--var",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="Fill a {{KEY}} placeholder, for example WAREHOUSE_ID=abc.",
    )
    v.add_argument(
        "--profile",
        default=os.environ.get("DATABRICKS_CONFIG_PROFILE"),
        help="Databricks config profile. Defaults to DATABRICKS_CONFIG_PROFILE.",
    )

    s = sub.add_parser("snapshot", help="Print the C4 layer snapshot hash.")
    s.add_argument("--dir", type=Path, default=_compiled_out())
    s.add_argument(
        "--serialized-space",
        type=Path,
        help="Hash this exported serialized_space instead of the compiled one.",
    )

    g = sub.add_parser(
        "genie-export",
        help="Write the live Genie space's serialized_space to --out. Read-only.",
        description="Read the Genie space in PHARMA_GENIE_SPACE_ID and write "
        '{"serialized_space": ...} to --out, for snapshot --serialized-space.',
    )
    g.add_argument("--out", type=Path, required=True, help="The file to write.")
    g.add_argument(
        "--profile",
        default=os.environ.get("DATABRICKS_CONFIG_PROFILE"),
        help="Databricks config profile. Defaults to DATABRICKS_CONFIG_PROFILE.",
    )

    c = sub.add_parser(
        "genie-check",
        help="Check that a genie-export file holds the compile's Genie content.",
        description="Compare the compile's serialized_space with a genie-export "
        "file, both in the server's form. Prints JSON paths only, never values.",
    )
    c.add_argument("--dir", type=Path, default=_compiled_out())
    c.add_argument("--live", type=Path, required=True, help="A genie-export file.")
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
    default_names = DEFAULT_NAMES.compiled_settings()
    client = deploy.LiveClient(
        workspace,
        variables,
        strict_genie_target=plan.get("resource_names", default_names) != default_names,
    )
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
    count = deploy.run(
        plan,
        client,
        variables=variables,
        log=sys.stderr,
        knowledge=args.knowledge,
        **selection,
    )
    if client.genie_space_id:
        print(f"Genie space {client.genie_action}: {client.genie_space_id}")
        print(
            f"Store PHARMA_GENIE_SPACE_ID={client.genie_space_id}, "
            f"or pass --var {deploy.GENIE_SPACE_VAR}={client.genie_space_id}"
        )
    return count


def _validate(args: argparse.Namespace) -> int:
    """Create the plan's functions and metric views in a scratch schema."""
    plan = _target_plan(args)
    variables = _deployment_vars(args.var)
    schema = validate.scratch_schema(validate.plan_catalog(plan))
    found = validate.targets(plan, schema, args.governance, variables)
    client: deploy.DeployClient
    if args.dry_run:
        client = deploy.DryRunClient()
    else:
        deploy.check_live(validate.as_steps(found), variables)
        workspace = deploy.workspace_client(args.profile)
        live = deploy.LiveClient(workspace, variables)
        print(
            f"validate host={workspace.config.host} warehouse={live.warehouse_id} "
            f"governance={args.governance} schema={schema} statements={len(found)}",
            flush=True,
        )
        client = live
    result = validate.run(client, schema, found, log=sys.stderr)
    if args.dry_run:
        print(f"# {len(found)} statements in {schema}", file=sys.stderr)
        return EXIT_OK
    validate.report(result, sys.stdout)
    return EXIT_OK if result.ok else EXIT_FAILED


def _genie_check(args: argparse.Namespace) -> int:
    """Compare the live export with the compile. Prints JSON paths, never values."""
    found = genie_check.check(args.dir, args.live)
    if not found:
        print("genie content match")
        return EXIT_OK
    print(f"genie content differs at {len(found)} paths")
    print("\n".join(found[:GENIE_PATHS_SHOWN]))
    return EXIT_FAILED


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
                plan = _target_plan(args)
                variables = _deployment_vars(args.var)
                if args.dry_run:
                    count = deploy.run(
                        plan,
                        deploy.DryRunClient(),
                        variables=variables,
                        knowledge=args.knowledge,
                        **_selection(args),
                    )
                else:
                    count = _live_deploy(args, plan, variables)
                print(f"# {count} steps", file=sys.stderr)
            case "validate":
                return _validate(args)
            case "snapshot":
                print(
                    json.dumps(snapshot_dir(args.dir, args.serialized_space), indent=2)
                )
            case "genie-export":
                space_id = genie_export.space_id(_deployment_vars([]))
                workspace = deploy.workspace_client(args.profile)
                text = genie_export.export_space(workspace.genie, space_id)
                genie_export.write_export(args.out, text)
                print(f"wrote {args.out}")
            case "genie-check":
                return _genie_check(args)
    except (ConfigError, FileNotFoundError) as exc:
        print(f"pharma-dbx: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except (deploy.DeployError, OSError) as exc:
        print(f"pharma-dbx: {exc}", file=sys.stderr)
        return EXIT_FAILED
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
