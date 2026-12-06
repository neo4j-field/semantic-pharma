"""Arm N describe_object: contract pair P2, without the fields lane A adds.

The result has the keys of arm D's describe result. A table gives its comment
and columns, a metric adds its definition, and a certified query adds its
inputs and text.
"""

from __future__ import annotations

from typing import Any

import pytest

from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.tool_contract import ToolResult

from ..conftest import FakeGraph
from .conftest import ok

EMPTY = {"tags": {}, "constraints": [], "found": True, "truncated": False}


def column(name: str, **props: object) -> dict[str, object]:
    base = {"name": name, "description": None, "comment": None}
    return base | {"data_type": "STRING", "not_null": False} | props


TABLE: dict[str, Any] = {
    "rank": 0,
    "name": "cat.s.orders",
    "description": "Curated orders text.",
    "comment": "Warehouse comment.",
    "columns": [
        column("id", data_type="BIGINT", not_null=True, comment="Order id."),
        column("site", description="Curated site.", comment="Raw site."),
        column("note"),
    ],
    "definition": None,
    "inputs": [],
}
METRIC: dict[str, Any] = {
    "rank": 1,
    "name": "on_time_rate",
    "description": "Share of orders on time.",
    "comment": None,
    "columns": [],
    "definition": "SUM(on_time) / COUNT(*)",
    "inputs": [],
}
QUERY: dict[str, Any] = {
    "rank": 2,
    "name": "shortest_bom_path",
    "description": "The shortest bill of materials path.",
    "comment": None,
    "columns": [],
    "definition": "SELECT 1 WHERE m = :material_id AND f = :finished_good",
    "inputs": ["material_id", "finished_good"],
}


def want(
    name: str, data_type: str, nullable: str, comment: str | None
) -> dict[str, object]:
    """One column of the result, in arm D's column shape."""
    return {
        "name": name,
        "type": data_type,
        "nullable": nullable,
        "comment": comment,
        "tags": {},
    }


def describe(
    rows: list[dict[str, Any]], obj: object = "x"
) -> tuple[ToolResult, FakeGraph]:
    graph = FakeGraph({"describe_object": rows})
    return NeoTools(graph).describe_object({"object": obj}), graph


def test_a_table_gives_its_comment_and_columns_in_order() -> None:
    out, graph = describe([TABLE], "CAT.S.ORDERS")
    assert graph.calls == [("describe_object", {"objectName": "CAT.S.ORDERS"})]
    assert ok(out) == EMPTY | {
        "object": "cat.s.orders",
        "type": "TABLE",
        "comment": "Curated orders text.",
        "columns": [
            want("id", "BIGINT", "NO", "Order id."),
            want("site", "STRING", "YES", "Curated site."),
            want("note", "STRING", "YES", None),
        ],
        "definition": None,
        "parameters": [],
    }


def test_a_table_without_a_description_gives_its_warehouse_comment() -> None:
    out, _ = describe([TABLE | {"description": None}])
    assert ok(out)["comment"] == "Warehouse comment."


def test_a_metric_adds_its_definition() -> None:
    out, _ = describe([METRIC])
    assert ok(out) == EMPTY | {
        "object": "on_time_rate",
        "type": "METRIC",
        "comment": "Share of orders on time.",
        "columns": [],
        "definition": "SUM(on_time) / COUNT(*)",
        "parameters": [],
    }


def test_a_certified_query_adds_its_inputs_and_text() -> None:
    out, _ = describe([QUERY])
    assert ok(out) == EMPTY | {
        "object": "shortest_bom_path",
        "type": "CERTIFIED_QUERY",
        "comment": "The shortest bill of materials path.",
        "columns": [],
        "definition": QUERY["definition"],
        "parameters": [{"name": "material_id"}, {"name": "finished_good"}],
    }


def test_the_first_match_wins() -> None:
    """The statement orders a table before a metric before a certified query."""
    out, _ = describe([TABLE, METRIC])
    assert ok(out)["type"] == "TABLE"


def test_an_unknown_object_is_not_found() -> None:
    out, _ = describe([], "nope")
    assert ok(out) == {
        "object": "nope",
        "type": None,
        "comment": None,
        "tags": {},
        "columns": [],
        "constraints": [],
        "definition": None,
        "parameters": [],
        "found": False,
        "truncated": False,
    }


def test_the_input_is_trimmed() -> None:
    """Review N4: the lookup and an unknown object's name use the trimmed input."""
    out, graph = describe([], " \tcat.s.orders\n")
    assert graph.calls == [("describe_object", {"objectName": "cat.s.orders"})]
    assert ok(out)["object"] == "cat.s.orders"


@pytest.mark.parametrize("args", [{}, {"object": ""}, {"object": " \t"}, {"object": 3}])
def test_bad_input_is_an_error(args: dict[str, Any]) -> None:
    graph = FakeGraph({"describe_object": [TABLE]})
    out = NeoTools(graph).describe_object(args)
    assert out.result is None and out.error
    assert graph.calls == []


def test_registered() -> None:
    assert "describe_object" in NeoTools(FakeGraph()).registry()
