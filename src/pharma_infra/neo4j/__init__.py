"""``pharma-infra neo4j``: the Aura instance and the local Docker database."""

from __future__ import annotations

import argparse

from pharma_infra.core.cli import add_group
from pharma_infra.neo4j import aura, local

MODULES = (
    aura,
    local,
)


def register(
    platforms: argparse._SubParsersAction[argparse.ArgumentParser],
    flags: argparse.ArgumentParser,
) -> None:
    group = add_group(platforms, flags, "neo4j", "Neo4j for arm N")
    for module in MODULES:
        module.register(group)
