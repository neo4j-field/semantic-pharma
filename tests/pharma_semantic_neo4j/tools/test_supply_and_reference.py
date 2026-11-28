"""Arm N reference sets."""

from __future__ import annotations

import json

import pytest

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.tool_contract import ROW_LIMIT

from ..conftest import FakeGraph
from .conftest import ok

REFERENCE_SETS = [
    {"name": "approved_substitutes", "kind": "imported"},
    {
        "name": "market_definition",
        "kind": "warehouse",
        "source": "pharma_demo.biz.mkt_def_driver",
        "key": ["brand"],
        "fields": ["brand", "market"],
        "columns": [
            "pharma_demo.core.product.brand_nm",
            "pharma_demo.biz.mkt_def_driver.mkt_def",
        ],
        "join": "driver.prod_ndc11 = product.prod_ndc11",
    },
]
SUBSTITUTE = {"brand": "LACRIVIA", "substitute": "CYCLOSPORINE OS", "condition": "c"}


@pytest.mark.parametrize(
    ("set_name", "result", "error", "row_reads"),
    [
        ("approved_substitutes", [SUBSTITUTE], None, 1),
        (
            "market_definition",
            {
                "source": "pharma_demo.biz.mkt_def_driver",
                "key": ["brand"],
                "fields": {
                    "brand": "pharma_demo.core.product.brand_nm",
                    "market": "pharma_demo.biz.mkt_def_driver.mkt_def",
                },
                "join": "driver.prod_ndc11 = product.prod_ndc11",
            },
            None,
            0,
        ),
        (
            "nope",
            None,
            "unknown reference set nope; known sets: "
            "approved_substitutes, market_definition",
            0,
        ),
    ],
)
def test_get_reference_by_set_kind(
    set_name: str, result: object, error: str | None, row_reads: int
) -> None:
    """Imported sets return their rows; warehouse sets return the table to query."""
    graph = FakeGraph(
        {
            "reference_sets": REFERENCE_SETS,
            "reference_imported": [{"data": json.dumps(SUBSTITUTE), "ordinal": 0}],
        }
    )
    out = NeoTools(graph).get_reference({"set_name": set_name, "key": "LACRIVIA"})
    assert (out.result, out.error) == (result, error)
    assert out.meta.truncated is False
    reads = graph.called("reference_imported")
    assert (
        reads
        == [{"setName": set_name, "key": "LACRIVIA", "limit": ROW_LIMIT + 1}]
        * row_reads
    )
    assert [n for n, _ in graph.calls if n.startswith("reference_")] == [
        "reference_sets",
        *["reference_imported"] * row_reads,
    ]


def test_get_reference_truncates_at_row_limit() -> None:
    rows = [
        {"data": json.dumps({"brand": str(i)}), "ordinal": i}
        for i in range(ROW_LIMIT + 1)
    ]
    graph = FakeGraph({"reference_sets": REFERENCE_SETS, "reference_imported": rows})
    out = NeoTools(graph).get_reference({"set_name": "approved_substitutes"})
    assert len(ok(out)) == ROW_LIMIT
    assert out.meta.rows_returned == ROW_LIMIT
    assert out.meta.truncated is True
    assert out.to_dict()["meta"]["truncated"] is True
    assert graph.called("reference_imported")[0]["key"] is None

    graph = FakeGraph(
        {"reference_sets": REFERENCE_SETS, "reference_imported": rows[:-1]}
    )
    out = NeoTools(graph).get_reference({"set_name": "approved_substitutes"})
    assert out.meta.truncated is False


def test_get_reference_keys_match_without_case() -> None:
    """The key is passed as given; the imported read lower-cases both sides."""
    text = cypher.query(cypher.TOOLS_FILE, "reference_imported")
    assert "toLower($key)" in text
    graph = FakeGraph({"reference_sets": REFERENCE_SETS})
    NeoTools(graph).get_reference(
        {"set_name": "approved_substitutes", "key": "lacrivia"}
    )
    assert graph.called("reference_imported")[0]["key"] == "lacrivia"
