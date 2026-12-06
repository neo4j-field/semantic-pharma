"""Certified queries: one hand-written ``.sql`` file each, on both arms."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import sqlglot
from sqlglot import exp

from pharma_semantic.databricks import functions, joins
from pharma_semantic.databricks.common import TOOLS_SCHEMA
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.tools import DatabricksTools
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.certified import (
    CERTIFIED_DIR,
    CertifiedQuery,
    load_certified,
)

from .test_tools import Ctx, FakeExecutor, Rows

QUERIES = {q.name: q for q in load_certified()}


@pytest.mark.parametrize("q", QUERIES.values(), ids=lambda q: q.name)
def test_both_arms_serve_each_file_from_its_certified_query(
    q: CertifiedQuery, ctx: BuildContext, arm_n: NeoTools
) -> None:
    edges = joins.join_edges(ctx.kb, ctx.catalog)
    [fn] = [f for f in functions.compile_functions(ctx, edges) if f.name == q.name]
    out = arm_n.get_context({"question": "BOM of RM-221", "role": "SUPPLY_PLANNER"})
    [node] = [n for n in out.result["certified_queries"] if n["name"] == q.name]
    tree = sqlglot.parse_one(q.text, read="databricks")
    markers = q.inputs
    assert isinstance(tree, exp.Select) and q.inputs
    assert (fn.comment, node["text"]) == (q.description, q.text)
    assert [(p.name, p.sql_type) for p in fn.params] == [(m, "STRING") for m in markers]
    bound = tree.transform(
        lambda n: (
            exp.column(n.name, table=q.name) if isinstance(n, exp.Placeholder) else n
        )
    )
    assert sqlglot.parse_one(fn.body, read="databricks") == bound


def _squash(sql: str) -> str:
    return " ".join(sql.split())


@pytest.mark.parametrize("name", ["trace_supply_exposure", "shortest_bom_path"])
def test_function_body_is_the_shared_sql_once_whitespace_is_normalized(
    name: str, compiled: Path
) -> None:
    """Contract P5 and P6 [M2]. A UC SQL function body cannot hold a ``:<input>``
    marker, so each marker reads as ``<function>.<input>``, and nothing else
    changes."""
    lines = (CERTIFIED_DIR / f"{name}.sql").read_text(encoding="utf-8").splitlines()
    shared = "\n".join(line for line in lines if not line.startswith("--"))
    bound = re.sub(r"(?<![:\w]):(\w+)", rf"{name}.\1", shared)
    deployed = (compiled / "sql" / "60_functions.sql").read_text(encoding="utf-8")
    head = f"CREATE OR REPLACE FUNCTION {TOOLS_SCHEMA}.{name}("
    [create] = [s for s in deployed.split(";\n") if head in s]
    assert _squash(create.split("\nRETURN\n", 1)[1]).rstrip(";") == _squash(bound)


@pytest.mark.parametrize(
    ("question", "names"),
    [
        ("Which finished goods use raw material RM-221?", list(QUERIES)),
        ("Which territories sit in each district?", []),
        ("zzz qqq", []),
    ],
    ids=["read", "not-read", "no-concept"],
)
def test_get_context_returns_the_certified_queries_that_read_its_tables(
    arm_n: NeoTools, question: str, names: list[str]
) -> None:
    out = arm_n.get_context({"question": question, "role": "SUPPLY_PLANNER"})
    assert bool(out.result["concepts"]) == (question != "zzz qqq"), out.error
    assert out.result["certified_queries"] == [
        {"name": n, "description": QUERIES[n].description,
         "inputs": [*QUERIES[n].inputs], "text": QUERIES[n].text}
        for n in names
    ]  # fmt: skip


@pytest.mark.parametrize(
    ("name", "tool_input"),
    [
        ("trace_supply_exposure", {"supplier_id": "SUP-014"}),
        ("shortest_bom_path", {"material_id": "RM-221", "finished_good": "FG-1001"}),
    ],
)
def test_p5_and_p6_return_the_contract_shape(
    name: str, tool_input: dict[str, str]
) -> None:
    """Revision 3 of ``docs/b3/tool-contract.md``, "P5 and P6"."""
    executor = FakeExecutor(Rows(["a", "b"], [[1, "x"]]))
    out = DatabricksTools(executor).handlers()[f"uc_{name}"](tool_input, Ctx())
    assert out.result == {
        "certified_query": name,
        "sql": executor.calls[0][0],
        "columns": ["a", "b"],
        "rows": [{"a": 1, "b": "x"}],
        "row_count": 1,
        "truncated": False,
    }
