"""Certified queries: one hand-written ``.sql`` file each, wrapped in a UC function."""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp

from pharma_semantic.databricks import functions
from pharma_semantic.databricks.common import CompileError
from pharma_semantic.databricks.context import BuildContext

FILES = sorted(functions.CERTIFIED_DIR.glob("*.sql"))


def test_the_certified_set_is_the_trace_and_the_bom_path(
    ctx: BuildContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert [p.stem for p in FILES] == ["shortest_bom_path", "trace_supply_exposure"]
    monkeypatch.setattr(functions, "CERTIFIED_DIR", functions.CERTIFIED_DIR / "x")
    with pytest.raises(CompileError, match="no certified query files"):
        functions.compile_functions(ctx, [])


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_each_file_is_one_select_over_source_tables(path: Path) -> None:
    [tree] = sqlglot.parse(path.read_text(), read="databricks")
    assert isinstance(tree, exp.Select)
    assert list(tree.find_all(exp.Placeholder))
    ctes = {cte.alias for cte in tree.find_all(exp.CTE)}
    tables = [t for t in tree.find_all(exp.Table) if t.catalog or t.name not in ctes]
    assert tables
    for t in tables:
        assert t.catalog == "pharma_demo" or (t.catalog, t.db) == ("supply_demo", "dbo")


@pytest.mark.parametrize("path", FILES, ids=lambda p: p.stem)
def test_arm_d_wraps_each_file_in_a_uc_function(path: Path) -> None:
    fn = functions.certified_function(path)
    tree = sqlglot.parse_one(path.read_text(), read="databricks")
    markers = dict.fromkeys(p.name for p in tree.find_all(exp.Placeholder))
    assert fn.name == path.stem
    assert fn.comment
    assert [(p.name, p.sql_type) for p in fn.params] == [(m, "STRING") for m in markers]
    bound = tree.transform(
        lambda n: (
            exp.column(n.name, table=path.stem) if isinstance(n, exp.Placeholder) else n
        )
    )
    assert sqlglot.parse_one(fn.body, read="databricks") == bound
