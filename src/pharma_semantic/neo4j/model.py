"""The load plan: node and relationship rows, with the key of each node label.

Every node label has one key property with a uniqueness constraint in
``schema.cypher``. Loads MERGE on that key only. Each relationship row carries its
start and end labels, so the load binds both endpoints by label and key before it
MERGEs the relationship, and the checks can count it.

Concepts and data products are keyed by their stable ``id`` from the shared
knowledge, not by their name, so renaming one updates the node in place and keeps
its relationships. The knowledge names them by name, so the plan builders turn
each name into its id.

The concept-to-concept relationships from ``domain.yaml`` are kept apart. Their
types come from the knowledge source, one per row.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

NODE_KEYS: dict[str, str] = {
    # layer provenance
    "Layer": "name",
    # catalog
    "Database": "name",
    "Schema": "fqName",
    "Table": "fqName",
    "Column": "fqName",
    # semantics and governance
    "Team": "name",
    "Role": "name",
    "Standard": "key",
    "StandardTerm": "id",
    "Concept": "id",
    "SemanticModel": "name",
    "Join": "id",
    "Metric": "name",
    "JoinPath": "name",
    "BusinessRule": "id",
    "Policy": "id",
    "DataProduct": "id",
    "Report": "name",
    "CertifiedQuery": "name",
    # reference data
    "ReferenceSet": "name",
    "ReferenceRow": "id",
    "SupplyContract": "accountId",
    "State": "code",
    "LeadTime": "id",
    "DecisionTrace": "id",
    "SqlStep": "id",
    "MedicinalProduct": "name",
}
"""Each node label the layer manages, with its key property, in load order."""


class PlanError(ValueError):
    """A row names an unknown label, has no key or mixes merge properties."""


@dataclass
class LoadPlan:
    """Node and relationship rows grouped by label and type, deduplicated by identity.

    Node rows are ``{"key": value, "props": {...}}``. Adding the same key twice
    merges the property maps. Relationship rows, grouped by ``"TYPE:Start->End"``,
    are ``{"startLabel", "endLabel", "start", "end", "mergeProp", "merge",
    "props"}``. ``mergeProp`` names a relationship property that is part of its
    identity, such as a join path column's ``ordinal``, so two rows between the
    same nodes with different values stay apart.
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
        merge: tuple[str, Any] | None = None,
    ) -> None:
        """Add a relationship row. ``merge`` is ``(property, value)`` when a
        relationship property is part of its identity."""
        name = f"{type_}:{start_label}->{end_label}"
        for label in (start_label, end_label):
            if label not in NODE_KEYS:
                raise PlanError(f"{name}: undeclared node label {label}")
        if start is None or end is None:
            raise PlanError(f"{name}: empty endpoint key")
        merge_prop, value = merge or (None, None)
        rows = self.rels.setdefault(name, {})
        # Each added row is checked, so the first row speaks for the group.
        first = next(iter(rows.values()), None)
        if first is not None and first["mergeProp"] != merge_prop:
            raise PlanError(f"{name}: rows differ in their merge property")
        row = rows.setdefault(
            (start, end, value),
            {
                "startLabel": start_label,
                "endLabel": end_label,
                "start": start,
                "end": end,
                "mergeProp": merge_prop,
                "merge": value,
                "props": {},
            },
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

    def _missing(self, row: Mapping[str, Any]) -> list[str]:
        return [
            f"{label} {key!r}"
            for label, key in (
                (row["startLabel"], row["start"]),
                (row["endLabel"], row["end"]),
            )
            if not self.has_node(label, key)
        ]

    def expected_counts(self) -> dict[str, int]:
        """Distinct nodes per label and relationships per type and label pair.

        Relationships whose endpoints the plan does not hold are left out, because
        the load cannot create them.
        """
        counts: dict[str, int] = {
            label: len(self.nodes.get(label, {})) for label in NODE_KEYS
        }
        for name, rows in self.rels.items():
            counts[name] = sum(1 for row in rows.values() if not self._missing(row))
        for source, type_, target in self.concept_rels:
            if self.has_node("Concept", source) and self.has_node("Concept", target):
                name = f"{type_}:Concept->Concept"
                counts[name] = counts.get(name, 0) + 1
        return counts

    def dangling(self) -> list[str]:
        """Relationship rows whose endpoints are not in the plan, for the build log."""
        out = [
            f"{name}: no {', '.join(missing)}"
            for name, rows in self.rels.items()
            for row in rows.values()
            if (missing := self._missing(row))
        ]
        for source, type_, target in self.concept_rels:
            missing = [c for c in (source, target) if not self.has_node("Concept", c)]
            if missing:
                out.append(f"{type_}:Concept->Concept: no Concept {missing}")
        return sorted(out)


def chunks(rows: list[dict[str, Any]], size: int) -> Iterable[list[dict[str, Any]]]:
    for start in range(0, len(rows), size):
        yield rows[start : start + size]
