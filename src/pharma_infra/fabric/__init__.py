"""``pharma-infra fabric``: capacity, workspace, principals, smoke tests, load."""

from __future__ import annotations

import argparse

from pharma_infra.core.cli import add_group
from pharma_infra.fabric import capacity, load, principals, smoke, workspace

MODULES = (
    capacity,
    workspace,
    principals,
    smoke,
    load,
)


def register(
    platforms: argparse._SubParsersAction[argparse.ArgumentParser],
    flags: argparse.ArgumentParser,
) -> None:
    group = add_group(platforms, flags, "fabric", "Microsoft Fabric")
    for module in MODULES:
        module.register(group)
