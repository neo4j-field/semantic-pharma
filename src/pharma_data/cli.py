"""Command line entry point: pharma-data generate and pharma-data golden."""

from __future__ import annotations

import argparse
from pathlib import Path


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pharma-data")
    sub = parser.add_subparsers(dest="command", required=True)
    gen = sub.add_parser("generate", help="generate the parquet data set")
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--out", type=Path, default=Path("data"))
    gold = sub.add_parser("golden", help="compute golden answers with DuckDB")
    gold.add_argument("--data", type=Path, default=Path("data"))
    gold.add_argument("--out", type=Path, default=Path("eval/golden"))
    gold.add_argument(
        "--holdout",
        action="store_true",
        help="write holdout_answers.json for the holdout questions instead",
    )
    gold.add_argument(
        "--holdout-questions",
        type=Path,
        default=None,
        help="the holdout question file whose version the key records",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "generate":
        from pharma_data.generate import generate

        manifest = generate(args.seed, args.out)
        print(f"wrote data to {args.out}")
        print(f"manifest_hash {manifest['manifest_hash']}")
        return 0
    from pharma_data.golden.build import build_golden, build_holdout
    from pharma_data.golden.holdout import HOLDOUT_YAML

    if args.holdout:
        questions = args.holdout_questions or HOLDOUT_YAML
        entries = build_holdout(args.data, args.out, questions)
        print(f"wrote {len(entries)} holdout answers to {args.out}")
        return 0
    answers = build_golden(args.data, args.out)
    print(f"wrote {len(answers)} golden answers to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
