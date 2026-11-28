"""Certified queries: one hand-written ``.sql`` file each, on both arms.

Arm D wraps each file in a UC function. Arm N loads each one as a node, and
``get_context`` returns the ones that read the question's tables.
"""

from __future__ import annotations

import pytest
import sqlglot
from sqlglot import exp

from pharma_semantic.databricks import functions, joins
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.certified import load_certified

QUERIES = {q.name: q for q in load_certified()}


def test_both_arms_serve_each_file_from_its_certified_query(
    ctx: BuildContext, arm_n: NeoTools
) -> None:
    assert list(QUERIES) == ["shortest_bom_path", "trace_supply_exposure"]
    edges = joins.join_edges(ctx.kb, ctx.catalog)
    compiled = {f.name: f for f in functions.compile_functions(ctx, edges)}
    out = arm_n.get_context({"question": "BOM of RM-221", "role": "SUPPLY_PLANNER"})
    node_text = {q["name"]: q["text"] for q in out.result["certified_queries"]}
    for name, q in QUERIES.items():
        fn = compiled[name]
        assert (fn.comment, node_text[name]) == (q.description, q.text)
        assert [(p.name, p.sql_type) for p in fn.params] == [
            (i, "STRING") for i in q.inputs
        ]
        # The body is the text with each :<input> read as <query>.<input>.
        bound = sqlglot.parse_one(q.text, read="databricks").transform(
            lambda n, q=q: (
                exp.column(n.name, q.name) if isinstance(n, exp.Placeholder) else n
            )
        )
        assert sqlglot.parse_one(fn.body, read="databricks") == bound, name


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
