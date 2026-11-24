"""Count checks: the loaded graph against the load plan and the source tables.

Plan checks compare every node label and relationship spec with what the plan
holds. Source checks compare the instance-level nodes and relationships with the
row counts of the tables they come from, so a key collision or a dropped row in
the plan shows up as a mismatch too.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.catalog import CatalogReader
from pharma_semantic.neo4j.graph import Graph
from pharma_semantic.neo4j.model import REL_BY_NAME, LoadPlan
from pharma_semantic.neo4j.sources import TableSource
from pharma_semantic.neo4j.supply import COMMERCIAL_TABLES, SUPPLY_TABLES

PLAN = "plan"
SOURCE = "source"

NODE_SOURCES = {
    "Material": SUPPLY_TABLES["material"],
    "Supplier": SUPPLY_TABLES["supplier"],
    "Plant": SUPPLY_TABLES["plant"],
    "DistributionCenter": SUPPLY_TABLES["dc"],
    "Wholesaler": SUPPLY_TABLES["wholesaler"],
    "PackagedProduct": COMMERCIAL_TABLES["product"],
    "RejectCode": COMMERCIAL_TABLES["reject_code"],
    "Channel": COMMERCIAL_TABLES["channel"],
    "CoverageTier": COMMERCIAL_TABLES["coverage_tier"],
    "Territory": COMMERCIAL_TABLES["territory"],
}
"""Node labels with one node per row of a source table."""

REL_SOURCES: dict[tuple[str, ...], str] = {
    ("SUPPLIES:Supplier->Material",): SUPPLY_TABLES["supplier_material"],
    ("MAKES:Plant->Material",): SUPPLY_TABLES["plant_material"],
    (
        "COMPONENT_OF:Material->Material",
        "WAS_COMPONENT_OF:Material->Material",
    ): SUPPLY_TABLES["bom"],
}
"""Relationship specs whose counts add up to the rows of a source table."""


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
    """Count one ``TYPE:Start->End`` spec, including concept-to-concept types."""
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


def source_checks(
    graph: Graph, source: TableSource, catalog: CatalogReader
) -> list[CountCheck]:
    tables = catalog.tables()
    out = [
        CountCheck("Table", SOURCE, len(tables), count_label(graph, "Table")),
        CountCheck(
            "Column",
            SOURCE,
            sum(len(t.columns) for t in tables),
            count_label(graph, "Column"),
        ),
    ]
    for label, table in NODE_SOURCES.items():
        out.append(
            CountCheck(
                label, SOURCE, len(source.rows(table)), count_label(graph, label)
            )
        )
    for names, table in REL_SOURCES.items():
        assert all(n in REL_BY_NAME for n in names)
        out.append(
            CountCheck(
                " + ".join(names),
                SOURCE,
                len(source.rows(table)),
                sum(count_relationship(graph, n) for n in names),
            )
        )
    return out


def mismatches(checks: Sequence[CountCheck]) -> list[CountCheck]:
    return [c for c in checks if not c.ok]
