"""The graph model: node labels with their keys, relationship types and the load plan.

Every node label has one key property with a uniqueness constraint. Loads MERGE on
that key only. Every relationship type is declared with its start and end labels,
so each load statement binds both endpoints before it MERGEs the relationship.
A few relationship types repeat between different label pairs; each pair is a
separate spec and a separate count check.

Concepts and data products are keyed by their stable ``id`` from the shared
knowledge, not by their name, so renaming one updates the node in place and keeps
its relationships. The knowledge names them by name, so the plan builders turn
each name into its id.

The concept-to-concept relationships from ``domain.yaml`` are the one exception.
Their types come from the knowledge source, so one statement loads them all with a
dynamic relationship type.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class NodeSpec:
    label: str
    key: str


@dataclass(frozen=True)
class RelSpec:
    type: str
    start: str
    end: str
    merge_prop: str | None = None
    """A relationship property that is part of its identity, such as a BOM edge's
    ``effFrom``. Two rows between the same nodes with different values stay apart."""

    @property
    def name(self) -> str:
        return f"{self.type}:{self.start}->{self.end}"


NODE_SPECS: tuple[NodeSpec, ...] = (
    # layer provenance
    NodeSpec("Layer", "name"),
    # catalog
    NodeSpec("Database", "name"),
    NodeSpec("Schema", "fqName"),
    NodeSpec("Table", "fqName"),
    NodeSpec("Column", "fqName"),
    # semantics and governance
    NodeSpec("Team", "name"),
    NodeSpec("Role", "name"),
    NodeSpec("Standard", "key"),
    NodeSpec("StandardTerm", "id"),
    NodeSpec("Concept", "id"),
    NodeSpec("SemanticModel", "name"),
    NodeSpec("Join", "id"),
    NodeSpec("Metric", "name"),
    NodeSpec("JoinPath", "name"),
    NodeSpec("BusinessRule", "id"),
    NodeSpec("Policy", "id"),
    NodeSpec("DataProduct", "id"),
    NodeSpec("Report", "name"),
    # reference data
    NodeSpec("ReferenceSet", "name"),
    NodeSpec("ReferenceRow", "id"),
    NodeSpec("SupplyContract", "accountId"),
    NodeSpec("State", "code"),
    NodeSpec("LeadTime", "id"),
    NodeSpec("DecisionTrace", "id"),
    NodeSpec("SqlStep", "id"),
    # supply network copy
    NodeSpec("Material", "id"),
    NodeSpec("Supplier", "id"),
    NodeSpec("Plant", "id"),
    NodeSpec("DistributionCenter", "id"),
    NodeSpec("Wholesaler", "id"),
    # commercial reference
    NodeSpec("PackagedProduct", "ndc11"),
    NodeSpec("MedicinalProduct", "name"),
    NodeSpec("TherapeuticMarket", "name"),
    NodeSpec("Channel", "code"),
    NodeSpec("CoverageTier", "code"),
    NodeSpec("RejectCode", "code"),
    NodeSpec("RejectGroup", "name"),
    NodeSpec("Territory", "id"),
    NodeSpec("District", "id"),
)

REL_SPECS: tuple[RelSpec, ...] = (
    # catalog
    RelSpec("HAS_SCHEMA", "Database", "Schema"),
    RelSpec("HAS_TABLE", "Schema", "Table"),
    RelSpec("HAS_COLUMN", "Table", "Column"),
    RelSpec("REPLACED_BY", "Table", "Table"),
    # org
    RelSpec("MEMBER_OF", "Role", "Team"),
    # domain
    RelSpec("IN_STANDARD", "StandardTerm", "Standard"),
    RelSpec("ALIGNED_WITH", "Concept", "StandardTerm"),
    RelSpec("MAPPED_TO", "Concept", "Table"),
    RelSpec("MAPPED_TO", "Concept", "Column"),
    # semantic models
    RelSpec("HAS_DATASET", "SemanticModel", "Table", "name"),
    RelSpec("HAS_JOIN", "SemanticModel", "Join"),
    RelSpec("HAS_SOURCE_TABLE", "Join", "Table"),
    RelSpec("HAS_TARGET_TABLE", "Join", "Table"),
    RelSpec("HAS_METRIC", "SemanticModel", "Metric"),
    RelSpec("MEASURES", "Metric", "Concept"),
    RelSpec("RATIFIED_BY", "Metric", "Team"),
    RelSpec("COMPUTED_FROM", "Metric", "Column"),
    RelSpec("VARIANT_OF", "Metric", "Metric"),
    # join paths
    RelSpec("FROM_CONCEPT", "JoinPath", "Concept"),
    RelSpec("TO_CONCEPT", "JoinPath", "Concept"),
    RelSpec("USES_COLUMN", "JoinPath", "Column", "ordinal"),
    # governance
    RelSpec("OWNS_RULE", "Team", "BusinessRule"),
    RelSpec("APPLIES_TO", "BusinessRule", "Concept"),
    RelSpec("OWNS_POLICY", "Team", "Policy"),
    RelSpec("RESTRICTS", "Policy", "Table"),
    RelSpec("RESTRICTS", "Policy", "Column"),
    RelSpec("APPLIES_TO", "Policy", "Role"),
    RelSpec("PERMITS", "Policy", "Role"),
    RelSpec("OWNS", "Team", "DataProduct"),
    RelSpec("INCLUDES", "DataProduct", "Table"),
    RelSpec("REALIZES", "DataProduct", "Concept"),
    RelSpec("PUBLISHES", "Team", "Report"),
    RelSpec("READS", "Report", "Table"),
    RelSpec("HAS_METRIC", "Report", "Metric"),
    # reference data
    RelSpec("HAS_ROW", "ReferenceSet", "ReferenceRow"),
    RelSpec("GOVERNED_BY", "ReferenceSet", "BusinessRule"),
    RelSpec("SOURCED_FROM", "ReferenceSet", "Table"),
    RelSpec("SERVES_STATE", "DistributionCenter", "State"),
    RelSpec("HAS_LEAD_TIME", "Material", "LeadTime"),
    RelSpec("APPROVED_SUBSTITUTE", "MedicinalProduct", "MedicinalProduct"),
    RelSpec("MADE_BY", "DecisionTrace", "Role"),
    RelSpec("HAS_STEP", "DecisionTrace", "SqlStep"),
    RelSpec("USED", "DecisionTrace", "Table"),
    RelSpec("USED", "DecisionTrace", "Concept"),
    RelSpec("USED", "DecisionTrace", "DataProduct"),
    RelSpec("USED", "DecisionTrace", "JoinPath"),
    RelSpec("USED", "DecisionTrace", "Metric"),
    # supply network copy
    RelSpec("SUPPLIES", "Supplier", "Material"),
    RelSpec("MAKES", "Plant", "Material"),
    RelSpec("COMPONENT_OF", "Material", "Material", "effFrom"),
    RelSpec("WAS_COMPONENT_OF", "Material", "Material", "effFrom"),
    RelSpec("STOCKS", "DistributionCenter", "Material"),
    RelSpec("SHIPS_TO", "DistributionCenter", "Wholesaler"),
    RelSpec("IS_PACKAGED_AS", "Material", "PackagedProduct"),
    # commercial reference
    RelSpec("PACKAGES", "PackagedProduct", "MedicinalProduct"),
    RelSpec("IN_MARKET", "PackagedProduct", "TherapeuticMarket", "effFrom"),
    RelSpec("IN_GROUP", "RejectCode", "RejectGroup"),
    RelSpec("IN_DISTRICT", "Territory", "District"),
)

INDEXES: tuple[tuple[str, str], ...] = (
    ("Material", "type"),
    ("LeadTime", "materialTyp"),
    ("Table", "platform"),
    ("ReferenceRow", "set"),
)
"""Range indexes on non-key properties that tool queries filter on."""

UNIQUE_PROPS: tuple[tuple[str, str], ...] = (
    ("Concept", "name"),
    ("DataProduct", "name"),
)
"""Non-key properties that must be unique: the names of concepts and data
products, which the knowledge and the tools use to find them."""

SUPERSEDED_CONSTRAINTS: tuple[str, ...] = (
    "concept_name_key",
    "data_product_name_key",
    "concept_id_unique",
    "data_product_id_unique",
)
"""Constraint names that earlier schemas created and the current one replaces.

Before commit 38e967b, Concept and DataProduct were keyed by ``name`` and their
``id`` was a unique property. A database built then still holds these names, and
``CREATE CONSTRAINT ... IF NOT EXISTS`` skips a new constraint when an equivalent
one exists under another name. The schema step therefore drops each of these
first. No current constraint may reuse one of these names."""

NODE_KEYS: dict[str, str] = {s.label: s.key for s in NODE_SPECS}
REL_BY_NAME: dict[str, RelSpec] = {s.name: s for s in REL_SPECS}
CONCEPT_REL = "CONCEPT_RELATIONSHIP"
"""Plan name for the concept-to-concept relationships loaded with a dynamic type."""


class PlanError(ValueError):
    """A batch names an undeclared label or relationship, or a row has no key."""


@dataclass
class LoadPlan:
    """Node and relationship rows grouped by spec, deduplicated by identity.

    Node rows are ``{"key": value, "props": {...}}``. Adding the same key twice
    merges the property maps. Relationship rows are
    ``{"start": key, "end": key, "merge": value | None, "props": {...}}``.
    """

    nodes: dict[str, dict[Any, dict[str, Any]]] = field(default_factory=dict)
    rels: dict[str, dict[tuple[Any, ...], dict[str, Any]]] = field(default_factory=dict)
    concept_rels: dict[tuple[str, str, str], dict[str, Any]] = field(
        default_factory=dict
    )

    def node(
        self, label: str, key: Any, props: Mapping[str, Any] | None = None
    ) -> None:
        if label not in NODE_KEYS:
            raise PlanError(f"undeclared node label {label}")
        if key is None or key == "":
            raise PlanError(f"{label}: empty key")
        rows = self.nodes.setdefault(label, {})
        row = rows.setdefault(key, {"key": key, "props": {}})
        row["props"].update(props or {})

    def rel(
        self,
        type_: str,
        start_label: str,
        start: Any,
        end_label: str,
        end: Any,
        props: Mapping[str, Any] | None = None,
        merge: Any = None,
    ) -> None:
        name = f"{type_}:{start_label}->{end_label}"
        spec = REL_BY_NAME.get(name)
        if spec is None:
            raise PlanError(f"undeclared relationship {name}")
        if start is None or end is None:
            raise PlanError(f"{name}: empty endpoint key")
        if (spec.merge_prop is None) != (merge is None):
            raise PlanError(f"{name}: merge value must match the spec")
        rows = self.rels.setdefault(name, {})
        row = rows.setdefault(
            (start, end, merge),
            {"start": start, "end": end, "merge": merge, "props": {}},
        )
        row["props"].update(props or {})

    def concept_rel(self, source: str, type_: str, target: str) -> None:
        self.concept_rels[(source, type_, target)] = {
            "start": source,
            "type": type_,
            "end": target,
        }

    def node_rows(self, label: str) -> list[dict[str, Any]]:
        return [
            self.nodes[label][k] for k in sorted(self.nodes.get(label, {}), key=str)
        ]

    def rel_rows(self, name: str) -> list[dict[str, Any]]:
        rows = self.rels.get(name, {})
        return [rows[k] for k in sorted(rows, key=lambda k: tuple(map(str, k)))]

    def concept_rel_rows(self) -> list[dict[str, Any]]:
        return [self.concept_rels[k] for k in sorted(self.concept_rels)]

    def has_node(self, label: str, key: Any) -> bool:
        return key in self.nodes.get(label, {})

    def expected_counts(self) -> dict[str, int]:
        """Distinct nodes per label and relationships per spec, as the plan holds them.

        Relationships whose endpoints the plan does not hold are left out, because
        the load cannot create them.
        """
        counts: dict[str, int] = {
            s.label: len(self.nodes.get(s.label, {})) for s in NODE_SPECS
        }
        for spec in REL_SPECS:
            counts[spec.name] = sum(
                1
                for row in self.rels.get(spec.name, {}).values()
                if self.has_node(spec.start, row["start"])
                and self.has_node(spec.end, row["end"])
            )
        for source, type_, target in self.concept_rels:
            if self.has_node("Concept", source) and self.has_node("Concept", target):
                name = f"{type_}:Concept->Concept"
                counts[name] = counts.get(name, 0) + 1
        return counts

    def dangling(self) -> list[str]:
        """Relationship rows whose endpoints are not in the plan, for the build log."""
        out = []
        for spec in REL_SPECS:
            for row in self.rels.get(spec.name, {}).values():
                missing = [
                    f"{label} {key!r}"
                    for label, key in (
                        (spec.start, row["start"]),
                        (spec.end, row["end"]),
                    )
                    if not self.has_node(label, key)
                ]
                if missing:
                    out.append(f"{spec.name}: no {', '.join(missing)}")
        for source, type_, target in self.concept_rels:
            missing = [c for c in (source, target) if not self.has_node("Concept", c)]
            if missing:
                out.append(f"{type_}:Concept->Concept: no Concept {missing}")
        return sorted(out)


def chunks(rows: list[dict[str, Any]], size: int) -> Iterable[list[dict[str, Any]]]:
    for start in range(0, len(rows), size):
        yield rows[start : start + size]
