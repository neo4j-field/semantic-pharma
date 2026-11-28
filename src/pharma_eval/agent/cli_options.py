"""Command-line options for pharma-eval."""

from __future__ import annotations

import argparse
from collections.abc import Callable
from pathlib import Path

from pharma_semantic.shared.cli_common import DEFAULT_CONFIG, DEFAULT_DEV_QUESTIONS

DEFAULT_RESULTS = Path("eval/results")


def _build_parser(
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
