"""Exit codes and default paths that the pharma-* command line tools share.

The paths are relative to the repository root, where the commands run.
"""

from __future__ import annotations

from pathlib import Path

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
