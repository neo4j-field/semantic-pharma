"""``pharma-infra teardown smoke|all``.

A stub until the port of infra/smoke/teardown_*.sh lands.
"""

from __future__ import annotations

import argparse


def register(
    platforms: argparse._SubParsersAction[argparse.ArgumentParser],
    flags: argparse.ArgumentParser,
) -> None:
    """Adds no command until the port lands."""
