"""R2 item 25: arm N's list_tables and describe_table show coalesce(description,
comment) from the graph. The other arms keep the frozen tables.json comment."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from typing import Any

import pytest
from neo4j.exceptions import ServiceUnavailable

from pharma_eval.agent.arm_adapters import arm_n_catalog
from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.fakes import FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.registry import ToolContext
from pharma_semantic.shared.tool_contract import Platform

ROWS: list[dict[str, Any]] = [
    {
        "table": "pharma_demo.raw_3p.rxt_wkly",
        "description": "Curated: retail TRx by week and region.",
        "comment": "Weekly retail prescriptions.",
    },
    {
        "table": "SUPPLY_DEMO.dbo.BOM",
        "description": None,
        "comment": "Bill of materials (warehouse comment).",
    },
]


class TableTextGraph:
    """Answers the table_descriptions read, or fails like a lost connection."""

    def __init__(self, rows: list[dict[str, Any]] | None) -> None:
        self.rows = rows

    def read(
        self, query: str, params: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        if self.rows is None:
            raise ServiceUnavailable("no route to Aura")
        return [dict(r) for r in self.rows]

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None:
        raise AssertionError("arm N never writes")


def _base() -> BaseTools:
    backends = {p: FakeSqlBackend(platform=p) for p in Platform}
    return BaseTools(dry_run_catalog(), dict(backends), 0)


def test_arm_n_base_tools_prefer_description_over_comment(ctx: ToolContext) -> None:
    base = _base()
    arm_n = replace(base, catalog=arm_n_catalog(base.catalog, TableTextGraph(ROWS)))

    [both] = arm_n.list_tables({"platform": "databricks"}, ctx).result
    assert both["comment"] == "Curated: retail TRx by week and region."
    only_comment = arm_n.describe_table(
        {"platform": "fabric", "table": "BOM"}, ctx
    ).result
    assert only_comment["comment"] == "Bill of materials (warehouse comment)."

    # The shared base the other arms use keeps the frozen comment.
    [frozen] = base.list_tables({"platform": "databricks"}, ctx).result
    assert frozen["comment"] == "Weekly retail prescriptions."


def test_with_comments_keeps_tables_the_graph_does_not_name() -> None:
    catalog = dry_run_catalog().with_comments(
        {"PHARMA_DEMO.RAW_3P.RXT_WKLY": "From the graph."}
    )
    rx, bom = catalog.tables
    assert bom.comment == "Bill of materials."
    assert rx.comment == "From the graph."
    assert rx.columns == dry_run_catalog().tables[0].columns


def test_arm_n_catalog_read_failure_is_a_config_error() -> None:
    with pytest.raises(ConfigError, match="table descriptions"):
        arm_n_catalog(dry_run_catalog(), TableTextGraph(None))
