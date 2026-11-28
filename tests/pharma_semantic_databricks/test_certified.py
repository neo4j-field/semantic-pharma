"""Certified queries: one hand-written ``.sql`` file each, wrapped in a UC function."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp

from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.functions import CERTIFIED_DIR, compile_functions
from pharma_semantic.databricks.joins import join_edges

FILES = sorted(CERTIFIED_DIR.glob("*.sql"))
SOURCE_CATALOGS = {"pharma_demo", "supply_demo"}


def _parse(sql: str) -> exp.Expression:
    [tree] = sqlglot.parse(sql, read="databricks")
    assert tree is not None
    return tree


def test_the_certified_set_is_the_trace_and_the_bom_path() -> None:
    assert [p.name for p in FILES] == [
        "shortest_bom_path.sql",
        "trace_supply_exposure.sql",
    ]


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_each_file_is_one_select_over_source_tables(path: Path) -> None:
    trees = sqlglot.parse(path.read_text(), read="databricks")
    assert len(trees) == 1
    [tree] = trees
    assert isinstance(tree, exp.Select)
    assert list(tree.find_all(exp.Placeholder))
    ctes = {cte.alias for cte in tree.find_all(exp.CTE)}
    tables = [t for t in tree.find_all(exp.Table) if t.name not in ctes or t.catalog]
    assert tables
    for table in tables:
        assert table.catalog in SOURCE_CATALOGS, table.sql()
        if table.catalog == "supply_demo":
            assert table.db == "dbo", table.sql()


def test_arm_d_wraps_each_file_in_a_uc_function(ctx: BuildContext) -> None:
    compiled = {
        f.name: f for f in compile_functions(ctx, join_edges(ctx.kb, ctx.catalog))
    }
    for path in FILES:
        fn = compiled[path.stem]
        tree = _parse(path.read_text())
        markers = [p.name for p in tree.find_all(exp.Placeholder)]
        assert [p.name for p in fn.params] == list(dict.fromkeys(markers))
        assert {p.sql_type for p in fn.params} == {"STRING"}
        bound = tree.transform(
            lambda node, name=fn.name: (
                exp.column(node.name, table=name)
                if isinstance(node, exp.Placeholder)
                else node
            )
        )
        assert _parse(fn.body) == bound
        assert fn.comment
    assert set(compiled) == {
        *(p.stem for p in FILES),
        "get_reference",
        "check_policy",
    }
