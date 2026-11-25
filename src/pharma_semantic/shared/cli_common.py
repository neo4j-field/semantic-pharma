"""Exit codes, default paths and settings loading that the pharma-* tools share.

The paths are relative to the repository root, where the commands run.
"""

from __future__ import annotations

import sys
from pathlib import Path

from pharma_settings import EnvFileError, load_env
from pharma_settings.resources import ResourceNames

EXIT_OK = 0
EXIT_FAILED = 1
"""A check failed, or the command could not finish."""
EXIT_CONFIG = 2
"""A config file, an input or an environment variable is missing or malformed."""
EXIT_INFRA = 3
"""A platform or network failure ended a run."""

DEFAULT_DATA = Path("data")
MANIFEST_NAME = "manifest.json"
DEFAULT_MANIFEST = DEFAULT_DATA / MANIFEST_NAME
DEFAULT_CONFIG = Path("eval/config")
DEFAULT_QUESTIONS = Path("eval/questions/questions.yaml")
DEFAULT_DEV_QUESTIONS = Path("eval/questions/dev.yaml")
DEFAULT_GOLDEN = Path("eval/golden/golden_answers.json")


def load_settings(prog: str) -> None:
    """Load the root .env into os.environ. Each main calls it first, once.

    A variable already set in the shell wins. A malformed file, or a
    PHARMA_ENV_FILE that names no file, prints the error and exits with
    EXIT_CONFIG. The message names the file and line, never a value.
    """
    try:
        load_env()
        ResourceNames.from_env()
    except EnvFileError as exc:
        print(f"{prog}: {exc}", file=sys.stderr)
        raise SystemExit(EXIT_CONFIG) from exc
