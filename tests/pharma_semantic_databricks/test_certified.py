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
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.certified import CertifiedQuery, load_certified

QUERIES = {q.name: q for q in load_certified()}


def _bound(q: CertifiedQuery) -> exp.Expression:
    """The text with each ``:<input>`` read as ``<query>.<input>``."""
    return sqlglot.parse_one(q.text, read="databricks").transform(
        lambda n: (
            exp.column(n.name, table=q.name) if isinstance(n, exp.Placeholder) else n
        )
    )


def test_both_arms_serve_each_file_from_its_certified_query(
    ctx: BuildContext, arm_n_plan: LoadPlan
) -> None:
    assert list(QUERIES) == ["shortest_bom_path", "trace_supply_exposure"]
    edges = joins.join_edges(ctx.kb, ctx.catalog)
    compiled = {f.name: f for f in functions.compile_functions(ctx, edges)}
    for name, q in QUERIES.items():
        fn = compiled[name]
        assert fn.comment == q.description
        assert [(p.name, p.sql_type) for p in fn.params] == [
            (i, "STRING") for i in q.inputs
        ]
        assert sqlglot.parse_one(fn.body, read="databricks") == _bound(q), name
        assert arm_n_plan.nodes["CertifiedQuery"][name]["props"]["text"] == q.text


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
    assert out.error is None, out.error
    assert bool(out.result["concepts"]) == (question != "zzz qqq")
    assert out.result["certified_queries"] == [
        {k: getattr(QUERIES[n], k) for k in ("name", "description", "text")}
        | {"inputs": [*QUERIES[n].inputs]}
        for n in names
    ]
