"""``pharma-infra``: create, check, pause and delete the comparison's cloud resources.

    uv run pharma-infra fabric capacity|workspace|principals|smoke-load|smoke-tsql|load
    uv run pharma-infra databricks warehouse|catalogs|principals|grants|federation
    uv run pharma-infra databricks smoke-federation|smoke-genie|smoke-cte
    uv run pharma-infra neo4j aura|local
    uv run pharma-infra teardown smoke|all
    uv run pharma-infra env migrate|check

Settings come from the root ``.env`` (see ``.env.sample``). A value set in the
shell wins. Every command takes ``--dry-run`` and ``--yes`` after its name, and
``--help`` lists its actions, settings and cost.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable, Sequence

from databricks.sdk.errors.base import DatabricksError

from pharma_infra import databricks, env, fabric, neo4j, teardown
from pharma_infra.core.cli import flags_parser
from pharma_infra.core.context import Context, InfraConfigError, InfraError
from pharma_load.engines import EngineError
from pharma_load.report import LoadError
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_FAILED
from pharma_semantic.shared.errors import ConfigError
from pharma_settings import EnvFileError

PLATFORMS = (fabric, databricks, neo4j, teardown, env)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-infra",
        description="Create, smoke-test and remove the comparison's cloud resources.",
    )
    flags = flags_parser()
    platforms = parser.add_subparsers(dest="platform", required=True)
    for platform in PLATFORMS:
        platform.register(platforms, flags)
    return parser


def main(
    argv: Sequence[str] | None = None,
    make_context: Callable[..., Context] = Context.create,
) -> int:
    args = build_parser().parse_args(argv)
    try:
        ctx = make_context(dry_run=args.dry_run, assume_yes=args.yes)
        return int(args.handler(args, ctx))
    except (InfraConfigError, ConfigError, EnvFileError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return EXIT_CONFIG
    except (InfraError, LoadError, EngineError, DatabricksError) as err:
        print(f"ERROR: {err}", file=sys.stderr)
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main())
