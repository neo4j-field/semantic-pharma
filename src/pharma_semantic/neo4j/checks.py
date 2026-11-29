"""Count checks: the loaded graph against the load plan and the catalog.

Plan checks compare every node label and every relationship type and label pair
with what the plan holds. Source checks compare the table and column nodes with
the catalog, so a key collision or a dropped table in the plan shows up as a
mismatch too.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.catalog import CatalogReader
from pharma_semantic.neo4j.graph import Graph
from pharma_semantic.neo4j.model import LoadPlan

PLAN = "plan"
SOURCE = "source"


@dataclass(frozen=True)
class CountCheck:
    name: str
    basis: str
    expected: int
    actual: int

    @property
    def ok(self) -> bool:
        return self.expected == self.actual


def count_label(graph: Graph, label: str) -> int:
    rows = graph.read(cypher.query(cypher.CHECKS_FILE, "count_label"), {"label": label})
    return int(rows[0]["count"])


def count_relationship(graph: Graph, name: str) -> int:
    """Count one ``TYPE:Start->End`` relationship type and label pair, including
    concept-to-concept types."""
    type_, ends = name.split(":", 1)
    start, end = ends.split("->", 1)
    rows = graph.read(
        cypher.query(cypher.CHECKS_FILE, "count_relationship"),
        {"type": type_, "start": start, "end": end},
    )
    return int(rows[0]["count"])


def _actual(graph: Graph, name: str) -> int:
    if ":" in name:
        return count_relationship(graph, name)
    return count_label(graph, name)


def plan_checks(graph: Graph, plan: LoadPlan) -> list[CountCheck]:
    return [
        CountCheck(name, PLAN, expected, _actual(graph, name))
        for name, expected in plan.expected_counts().items()
    ]


def source_checks(graph: Graph, catalog: CatalogReader) -> list[CountCheck]:
    tables = catalog.tables()
    return [
        CountCheck("Table", SOURCE, len(tables), count_label(graph, "Table")),
        CountCheck(
            "Column",
            SOURCE,
            sum(len(t.columns) for t in tables),
            count_label(graph, "Column"),
        ),
    ]


def mismatches(checks: Sequence[CountCheck]) -> list[CountCheck]:
    return [c for c in checks if not c.ok]
