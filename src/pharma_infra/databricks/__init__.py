"""``pharma-infra databricks``: warehouse, catalogs, principals, grants, smoke tests."""

from __future__ import annotations

import argparse

from pharma_infra.core.cli import add_group
from pharma_infra.databricks import (
    catalogs,
    federation,
    grants,
    principals,
    smoke,
    warehouse,
)

MODULES = (
    warehouse,
    catalogs,
    principals,
    grants,
    federation,
    smoke,
)


def register(
    platforms: argparse._SubParsersAction[argparse.ArgumentParser],
    flags: argparse.ArgumentParser,
) -> None:
    group = add_group(platforms, flags, "databricks", "Azure Databricks")
    for module in MODULES:
        module.register(group)
