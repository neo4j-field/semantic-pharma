"""The C4 snapshot: literals and a hash that does not depend on row order."""

from __future__ import annotations

import random
from datetime import date, datetime
from typing import Any

import pytest
from neo4j.time import Date

from pharma_semantic.neo4j.snapshot import (
    HEADER,
    SnapshotError,
    export,
    literal,
    props_literal,
)

from .conftest import FakeGraph

NODES: dict[str, list[dict[str, Any]]] = {
    "MedicinalProduct": [
        {"props": {"name": "LACRIVIA", "type": "RAW"}},
        {"props": {"name": 'Pack\'s "30"', "type": "FG", "x": None}},
    ],
    "Concept": [
        {"props": {"id": "supplier", "name": "Supplier", "aliases": ["vendor"]}}
    ],
}
RELS: dict[str, list[dict[str, Any]]] = {
    "APPROVED_SUBSTITUTE": [
        {
            "source": "LACRIVIA",
            "target": 'Pack\'s "30"',
            "props": {"effFrom": Date(2024, 1, 1)},
        },
        {"source": "OCULON", "target": "LACRIVIA", "props": {"qtyPer": 1.5}},
    ],
}
CONCEPT_RELS = [
    {"source": "supplier", "relType": "SUPPLIES", "target": "material"},
    {"source": "material", "relType": "COMPONENT_OF", "target": "material"},
]


def graph(shuffle: random.Random | None = None) -> FakeGraph:
    def order(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
        rows = list(rows)
        if shuffle is not None:
            shuffle.shuffle(rows)
        return rows

    return FakeGraph(
        {
            "snapshot_nodes": lambda p: order(NODES.get(p["label"], [])),
            "snapshot_relationships": lambda p: (
                order(RELS.get(p["type"], []))
                if (p["start"], p["end"]) == ("MedicinalProduct", "MedicinalProduct")
                else []
            ),
            "snapshot_concept_relationships": lambda p: order(CONCEPT_RELS),
        }
    )


def test_export_is_deterministic() -> None:
    first = export(graph())
    for seed in range(5):
        again = export(graph(random.Random(seed)))
        assert again.text == first.text
        assert again.sha256 == first.sha256


def test_export_text() -> None:
    lines = export(graph()).text.splitlines()
    assert lines[0] == HEADER
    assert (
        "CREATE (:MedicinalProduct {name: 'Pack\\'s \\\"30\\\"', type: 'FG'});" in lines
    )
    assert (
        "MATCH (a:MedicinalProduct {name: 'LACRIVIA'}), "
        "(b:MedicinalProduct {name: 'Pack\\'s \\\"30\\\"'}) "
        "CREATE (a)-[:APPROVED_SUBSTITUTE {effFrom: date('2024-01-01')}]->(b);"
    ) in lines
    assert (
        "MATCH (a:Concept {id: 'supplier'}), (b:Concept {id: 'material'}) "
        "CREATE (a)-[:SUPPLIES]->(b);"
    ) in lines
    # Nodes come before relationships.
    first_match = next(i for i, line in enumerate(lines) if line.startswith("MATCH"))
    assert all(not line.startswith("MATCH") for line in lines[:first_match])
    assert all(line.startswith("MATCH") for line in lines[first_match:])


def test_snapshot_changes_with_content() -> None:
    before = export(graph()).sha256
    NODES["MedicinalProduct"].append({"props": {"name": "RM-999"}})
    try:
        assert export(graph()).sha256 != before
    finally:
        NODES["MedicinalProduct"].pop()


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (None, "null"),
        (True, "true"),
        (7, "7"),
        (0.25, "0.25"),
        ("a'b\nc", "'a\\'b\\nc'"),
        (date(2026, 9, 30), "date('2026-09-30')"),
        (Date(2026, 9, 30), "date('2026-09-30')"),
        (datetime(2026, 9, 30, 12, 0), "datetime('2026-09-30T12:00:00')"),
        ([1, "x"], "[1, 'x']"),
    ],
)
def test_literal(value: Any, expected: str) -> None:
    assert literal(value) == expected


def test_literal_rejects_unknown_values() -> None:
    with pytest.raises(SnapshotError):
        literal(float("nan"))
    with pytest.raises(SnapshotError):
        literal({"a": 1})


def test_props_literal_sorts_keys_and_drops_nulls() -> None:
    assert props_literal({"b": 1, "a": None, "my key": "x"}) == "{b: 1, `my key`: 'x'}"


def test_write(tmp_path: Any) -> None:
    snap = export(graph())
    out = tmp_path / "snapshot" / "layer.cypher"
    snap.write(out)
    assert out.read_text(encoding="utf-8") == snap.text
