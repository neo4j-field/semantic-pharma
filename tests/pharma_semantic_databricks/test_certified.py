"""Certified queries: one hand-written ``.sql`` file each, on both arms."""

from __future__ import annotations

import pytest
import sqlglot
from sqlglot import exp

from pharma_semantic.databricks import functions, joins
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.certified import CertifiedQuery, load_certified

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
         "inputs": [*QUERIES[n].inputs], "text": QUERIES[n].text,
         "key": f"certified_queries:{n}"}
        for n in names
    ]  # fmt: skip
