"""``pharma-dbx``: compile, deploy and snapshot the Databricks semantic layer."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.common import CompileError
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import load_context
from pharma_semantic.databricks.snapshot import snapshot_dir
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR

DEFAULT_OUT = Path("semantic/databricks")
DEFAULT_DEV_QUESTIONS = Path("eval/questions/dev.yaml")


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

    s = sub.add_parser("snapshot", help="Print the C4 layer snapshot hash.")
    s.add_argument("--dir", type=Path, default=DEFAULT_OUT)
    s.add_argument(
        "--serialized-space",
        type=Path,
        help="Hash this exported serialized_space instead of the compiled one.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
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
                client: deploy.DeployClient = (
                    deploy.DryRunClient() if args.dry_run else deploy.LiveClient()
                )
                count = deploy.run(
                    plan,
                    client,
                    governance=args.governance,
                    only=args.only,
                    variables=deploy.parse_vars(args.var),
                )
                print(f"# {count} steps", file=sys.stderr)
            case "snapshot":
                print(
                    json.dumps(snapshot_dir(args.dir, args.serialized_space), indent=2)
                )
    except (CompileError, OSError, NotImplementedError) as exc:
        print(f"pharma-dbx: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
