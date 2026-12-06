"""Arm N describe_object: contract pair P2.

The result has the keys of revision 3's P2 shape. A table gives its comment,
its warehouse comment when that differs, and columns with lane A's facts. A
metric adds its definition, and a certified query adds its text and its
parameters from the shared input schema (revision 3.1).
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
    facts: dict[str, object] = {"allowed_values": [], "unit": None, "status": None}
    return base | {"data_type": "STRING", "not_null": False} | facts | props


TABLE: dict[str, Any] = {
    "rank": 0,
    "name": "cat.s.orders",
    "description": "Curated orders text.",
    "comment": "Warehouse comment.",
    "warehouse_comment": "Frozen warehouse comment.",
    "columns": [
        column("id", data_type="BIGINT", not_null=True, comment="Order id."),
        column("site", description="Curated site.", comment="Raw site."),
        column("note"),
        column("qty", allowed_values=["1", "2"], unit="case", status="certified"),
    ],
    "definition": None,
}
METRIC: dict[str, Any] = {
    "rank": 1,
    "name": "on_time_rate",
    "description": "Share of orders on time.",
    "comment": None,
    "warehouse_comment": None,
    "columns": [],
    "definition": "SUM(on_time) / COUNT(*)",
}
QUERY: dict[str, Any] = {
    "rank": 2,
    "name": "shortest_bom_path",
    "description": "The shortest bill of materials path.",
    "comment": None,
    "warehouse_comment": None,
    "columns": [],
    "definition": "SELECT 1 WHERE m = :material_id AND f = :finished_good",
}


def want(
    name: str, data_type: str, nullable: str, comment: str | None, **facts: object
) -> dict[str, object]:
    """One column of the result: revision 3's column shape, plus each of lane
    A's facts the shared knowledge declares."""
    return {
        "name": name,
        "type": data_type,
        "nullable": nullable,
        "comment": comment,
        "tags": {},
    } | facts


def describe(
    rows: list[dict[str, Any]], obj: object = "x"
) -> tuple[ToolResult, FakeGraph]:
    graph = FakeGraph({"describe_object": rows})
    return NeoTools(graph).describe_object({"object": obj}), graph


def test_a_table_gives_its_comment_and_columns_in_order() -> None:
    """An unratified metric is never served (revision 3), so the statement
    matches ratified metrics only."""
    out, graph = describe([TABLE], "CAT.S.ORDERS")
    call = {"objectName": "CAT.S.ORDERS", "ratified": "ratified"}
    assert graph.calls == [("describe_object", call)]
    assert ok(out) == EMPTY | {
        "object": "cat.s.orders",
        "type": "TABLE",
        "comment": "Curated orders text.",
        "warehouse_comment": "Frozen warehouse comment.",
        "columns": [
            want("id", "BIGINT", "NO", "Order id."),
            want("site", "STRING", "YES", "Curated site."),
            want("note", "STRING", "YES", None),
            want(
                "qty",
                "STRING",
                "YES",
                None,
                allowed_values=["1", "2"],
                unit="case",
                status="certified",
            ),
        ],
        "definition": None,
        "parameters": [],
    }


def test_a_table_without_a_description_gives_its_warehouse_comment() -> None:
    out, _ = describe([TABLE | {"description": None}])
    assert ok(out)["comment"] == "Warehouse comment."


@pytest.mark.parametrize("frozen", ["Curated orders text.", None])
def test_a_warehouse_comment_equal_to_the_comment_is_null(frozen: str | None) -> None:
    """Revision 3: warehouse_comment is given only when it differs from comment."""
    out, _ = describe([TABLE | {"warehouse_comment": frozen}])
    assert ok(out)["warehouse_comment"] is None


def test_a_metric_adds_its_definition() -> None:
    out, _ = describe([METRIC])
    assert ok(out) == EMPTY | {
        "object": "on_time_rate",
        "type": "METRIC",
        "comment": "Share of orders on time.",
        "warehouse_comment": None,
        "columns": [],
        "definition": "SUM(on_time) / COUNT(*)",
        "parameters": [],
    }


def test_a_certified_query_adds_its_inputs_and_text() -> None:
    """Revision 3.1, P2 parameters: name, type and required, from the shared
    input schema in its order."""
    out, _ = describe([QUERY])
    assert ok(out) == EMPTY | {
        "object": "shortest_bom_path",
        "type": "CERTIFIED_QUERY",
        "comment": "The shortest bill of materials path.",
        "warehouse_comment": None,
        "columns": [],
        "definition": QUERY["definition"],
        "parameters": [
            {"name": "material_id", "type": "string", "required": True},
            {"name": "finished_good", "type": "string", "required": True},
        ],
    }


def test_an_optional_input_is_not_required() -> None:
    query = QUERY | {"name": "trace_supply_exposure"}
    out, _ = describe([query])
    assert ok(out)["parameters"] == [
        {"name": "supplier_id", "type": "string", "required": True},
        {"name": "material_id", "type": "string", "required": False},
    ]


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
        "warehouse_comment": None,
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
    call = {"objectName": "cat.s.orders", "ratified": "ratified"}
    assert graph.calls == [("describe_object", call)]
    assert ok(out)["object"] == "cat.s.orders"


@pytest.mark.parametrize("args", [{}, {"object": ""}, {"object": " \t"}, {"object": 3}])
def test_bad_input_is_an_error(args: dict[str, Any]) -> None:
    graph = FakeGraph({"describe_object": [TABLE]})
    out = NeoTools(graph).describe_object(args)
    assert out.result is None and out.error
    assert graph.calls == []


def test_registered() -> None:
    assert "describe_object" in NeoTools(FakeGraph()).registry()
