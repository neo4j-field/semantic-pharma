"""Command-line options for pharma-eval."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

from pharma_semantic.shared.cli_common import (
    DEFAULT_CONFIG,
    DEFAULT_DEV_QUESTIONS,
    DEFAULT_GOLDEN,
    DEFAULT_MANIFEST,
    DEFAULT_QUESTIONS,
)

DEFAULT_RESULTS = Path("eval/results")
DEFAULT_DBX_SNAPSHOT = Path("semantic/databricks/snapshot.json")
DEFAULT_HOLDOUT_GOLDEN = Path("eval/golden/holdout_answers.json")


def _build_parser(
    cmd_run: Callable[[argparse.Namespace], int],
    cmd_schedule: Callable[[argparse.Namespace], int],
    cmd_dry_run: Callable[[argparse.Namespace], int],
    cmd_gateway_check: Callable[[argparse.Namespace], int],
) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-eval", description="pharma-eval: run the agent harness."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
        p.add_argument(
            "--arms", nargs="+", default=["W", "D", "N"], choices=["W", "D", "N"]
        )

    def question_files(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--questions",
            type=Path,
            action="append",
            help=f"an eval question file; repeatable; default {DEFAULT_QUESTIONS}",
        )
        p.add_argument(
            "--holdout-questions",
            type=Path,
            action="append",
            default=[],
            help="a holdout question file; repeatable; runs in the same batch",
        )

    run = sub.add_parser("run", help="run a batch against the real platforms and API")
    common(run)
    question_files(run)
    run.add_argument("--batch", required=True)
    run.add_argument("--ids", nargs="*", help="question ids; default all")
    run.add_argument("--replicates", type=int, default=5)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--results-root", type=Path, default=DEFAULT_RESULTS)
    run.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    run.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    run.add_argument(
        "--holdout-golden",
        type=Path,
        default=DEFAULT_HOLDOUT_GOLDEN,
        help="the holdout key, checked when the batch has holdout questions",
    )
    run.add_argument("--dbx-snapshot", type=Path, default=DEFAULT_DBX_SNAPSHOT)
    run.add_argument(
        "--layer-snapshot",
        action="append",
        default=[],
        metavar="ARM=HASH",
        help="required for arm D",
    )
    run.add_argument(
        "--rerun-infra",
        action="store_true",
        help="re-run only runs whose last attempt failed for an infra reason",
    )
    run.set_defaults(func=cmd_run)

    sched = sub.add_parser("schedule", help="print the interleaved run order")
    common(sched)
    question_files(sched)
    sched.add_argument("--batch", required=True)
    sched.add_argument("--ids", nargs="*")
    sched.add_argument("--replicates", type=int, default=5)
    sched.add_argument("--seed", type=int, default=0)
    sched.set_defaults(func=cmd_schedule)

    dry = sub.add_parser("dry-run", help="every arm on one dev question with fakes")
    common(dry)
    dry.add_argument("--questions", type=Path, default=DEFAULT_DEV_QUESTIONS)
    dry.add_argument("--question-id", default="DEV01")
    dry.add_argument("--results-dir", type=Path, required=True)
    dry.set_defaults(func=cmd_dry_run)

    check = sub.add_parser(
        "gateway-check", help="send one short message through the AI Gateway"
    )
    check.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    check.add_argument(
        "--dry-run",
        action="store_true",
        help="print the request with the token redacted, and send nothing",
    )
    check.set_defaults(func=cmd_gateway_check)
    return parser
