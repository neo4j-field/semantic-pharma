"""Approved live action: run one benchmark or scoring step.

The first argument names the command and the second its subcommand. Only these
pairs run: pharma-bench manifest, pharma-bench run, pharma-score extract,
pharma-score audit, pharma-score scores and pharma-score report. Any other pair
prints one refusal line and exits 2 before any check, so a typo never loads the
settings.

For an allowed pair it calls guard.require_ready(), then require_openssl3(),
then load_env(). It then refuses the shared warehouse as the configured
warehouse, with one refusal line and exit 2. It also refuses a set
DATABRICKS_HTTP_PATH, to any value, the same way. The harness builds the path
from the warehouse id, and a stray path could point at the shared warehouse.
Last, it prints the command and the argv it forwards, from the subcommand on,
and calls the command's entry function in-process with that argv. It never
prints an env value.

Exit codes: 2 for a refused pair, the shared warehouse or a set
DATABRICKS_HTTP_PATH. 1 when the guard, the OpenSSL check or the settings load
fails. Otherwise the entry function's return code, unchanged. A SystemExit from
the entry function passes through as it is.
"""

import os
import shlex
import sys
from collections.abc import Callable

# Python puts this script's folder on sys.path, so guard imports by its bare
# name. Mypy's package bases name it scripts.live.guard instead.
import guard  # type: ignore[import-not-found]

from pharma_eval import bench
from pharma_eval.agent.config import DATABRICKS_ENV_DEFAULTS
from pharma_eval.scoring import cli as score_cli
from pharma_infra.core.openssl import require_openssl3
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID
from pharma_settings import load_env

WAREHOUSE_ENV = DATABRICKS_ENV_DEFAULTS["warehouse_id_env"]
PATH_ENV = DATABRICKS_ENV_DEFAULTS["http_path_env"]
ALLOWED = {
    ("pharma-bench", "manifest"),
    ("pharma-bench", "run"),
    ("pharma-score", "extract"),
    ("pharma-score", "audit"),
    ("pharma-score", "scores"),
    ("pharma-score", "report"),
}
ENTRIES: dict[str, Callable[[list[str] | None], int]] = {
    "pharma-bench": bench.main,
    "pharma-score": score_cli.main,
}


def refuse(reason: str) -> None:
    print(f"bench refused: {reason}", file=sys.stderr)
    sys.exit(2)


def main() -> None:
    if tuple(sys.argv[1:3]) not in ALLOWED:
        refuse(f"only {', '.join(' '.join(pair) for pair in sorted(ALLOWED))} run")
    command, forwarded = sys.argv[1], sys.argv[2:]
    guard.require_ready()
    require_openssl3()
    load_env()
    if os.environ.get(WAREHOUSE_ENV) == SHARED_WAREHOUSE_ID:
        refuse(f"{WAREHOUSE_ENV} is the shared warehouse")
    if PATH_ENV in os.environ:
        refuse(f"{PATH_ENV} is set; unset it, the path comes from {WAREHOUSE_ENV}")
    print(f"bench: {command} {shlex.join(forwarded)}")
    sys.exit(ENTRIES[command](forwarded))


if __name__ == "__main__":
    main()
