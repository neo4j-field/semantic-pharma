"""Arm N reference sets."""

from __future__ import annotations

import json

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.tools import (
    NeoTools,
)
from pharma_semantic.shared.tool_contract import ROW_LIMIT

from ..conftest import FakeGraph
from .conftest import (
    ok,
)

REFERENCE_SETS = [
    {"name": "approved_substitutes", "kind": "imported"},
    {"name": "channels", "kind": "imported"},
    {"name": "mkt", "kind": "warehouse", "source": "t", "key": ["brand"],
     "fields": ["brand"], "columns": ["t.b"], "join": "j"},
]  # fmt: skip
SUBSTITUTE = {"brand": "LACRIVIA", "substitute": "CYCLOSPORINE OS", "condition": "c"}
WAREHOUSE = {"source": "t", "key": ["brand"], "fields": {"brand": "t.b"}, "join": "j"}
UNKNOWN = "unknown reference set nope; known sets: approved_substitutes, channels, mkt"


def test_get_reference_by_set_kind() -> None:
    graph = FakeGraph(
        {
            "reference_sets": REFERENCE_SETS,
            "reference_imported": [{"data": json.dumps(SUBSTITUTE), "ordinal": 0}],
        }
    )
    for set_name, result, error in [
        ("approved_substitutes", [SUBSTITUTE], None),
        ("mkt", WAREHOUSE, None),
        ("nope", None, UNKNOWN),
    ]:
        out = NeoTools(graph).get_reference({"set_name": set_name, "key": "LACRIVIA"})
        assert (out.result, out.error) == (result, error), set_name
        assert out.meta.truncated is False
    assert len(graph.called("reference_imported")) == 1


def test_get_reference_truncates_at_row_limit() -> None:
    rows = [{"data": "{}", "ordinal": i} for i in range(ROW_LIMIT + 1)]
    graph = FakeGraph({"reference_sets": REFERENCE_SETS, "reference_imported": rows})
    out = NeoTools(graph).get_reference({"set_name": "channels"})
    assert len(ok(out)) == ROW_LIMIT
    assert out.meta.rows_returned == ROW_LIMIT
    assert out.meta.truncated is True
    assert out.to_dict()["meta"]["truncated"] is True
    assert graph.called("reference_imported")[0] == {
        "setName": "channels",
        "key": None,
        "limit": ROW_LIMIT + 1,
    }

    graph = FakeGraph(
        {"reference_sets": REFERENCE_SETS, "reference_imported": rows[:-1]}
    )
    out = NeoTools(graph).get_reference({"set_name": "channels"})
    assert out.meta.truncated is False


def test_get_reference_keys_match_without_case() -> None:
    """The key is passed as given; every keyed statement lower-cases both sides."""
    keyed = [
        "reference_imported",
    ]
    for name in keyed:
        text = cypher.query(cypher.TOOLS_FILE, name)
        assert "toLower($key)" in text, name
    graph = FakeGraph({"reference_sets": REFERENCE_SETS})
    NeoTools(graph).get_reference(
        {"set_name": "approved_substitutes", "key": "lacrivia"}
    )
    assert graph.called("reference_imported")[0]["key"] == "lacrivia"
