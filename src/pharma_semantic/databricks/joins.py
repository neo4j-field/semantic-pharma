"""Join edges compiled from the semantic model relationships and the join paths.

Relationships are structured, so they compile directly. Join path steps are an
ordered list of columns, not a list of join conditions, so each join path is
mapped to its edges here by name. A join path without a mapping is a compile
error, which keeps new knowledge from being dropped without notice.
"""

from __future__ import annotations

from dataclasses import dataclass

from pharma_semantic.databricks.common import (
    TOOLS_SCHEMA,
    CompileError,
    is_delta,
    uc_column,
    uc_table,
)
from pharma_semantic.shared.knowledge import KnowledgeBase
from pharma_semantic.shared.manifest import Catalog

MANY_TO_ONE = "MANY_TO_ONE"
MANY_TO_MANY = "MANY_TO_MANY"


@dataclass(frozen=True)
class JoinEdge:
    """One equality join between two contract columns."""

    left: str
    """Fully qualified knowledge column reference on the many side."""
    right: str
    cardinality: str
    source: str
    """The relationship or join path the edge comes from."""
    left_expr: str | None = None
    """A SQL expression over the left alias that replaces the plain column."""
    note: str = ""
    right_alias: str | None = None

    @property
    def left_table(self) -> str:
        return uc_column(self.left)[0]

    @property
    def right_table(self) -> str:
        return uc_column(self.right)[0]

    @property
    def declares_fk(self) -> bool:
        """True when UC can hold the edge as an informational FOREIGN KEY."""
        return (
            self.cardinality == MANY_TO_ONE
            and self.left_expr is None
            and is_delta(self.left_table)
            and is_delta(self.right_table)
            and self.left_table != self.right_table
        )


_XREF = "SUPPLY_DEMO.dbo.MATERIAL_NDC_XREF"
PRODUCT = "pharma_demo.core.product"

JOIN_PATH_EDGES: dict[str, tuple[JoinEdge, ...]] = {
    "Material to PackagedProduct (cross-platform)": (
        JoinEdge(
            f"{_XREF}.MATERIAL_ID",
            "SUPPLY_DEMO.dbo.MATERIAL.MATERIAL_ID",
            MANY_TO_ONE,
            "",
        ),
        JoinEdge(
            f"{_XREF}.NDC",
            f"{PRODUCT}.prod_ndc11",
            MANY_TO_ONE,
            "",
            left_expr="REPLACE({alias}.`ndc`, '-', '')",
            note="Fabric NDCs are dashed. Strip the dashes before the join.",
        ),
    ),
    "Supplier to finished goods (multi-level BOM)": (
        JoinEdge(
            "SUPPLY_DEMO.dbo.SUPPLIER_MATERIAL.SUPPLIER_ID",
            "SUPPLY_DEMO.dbo.SUPPLIER.SUPPLIER_ID",
            MANY_TO_ONE,
            "",
        ),
        JoinEdge(
            "SUPPLY_DEMO.dbo.SUPPLIER_MATERIAL.MATERIAL_ID",
            "SUPPLY_DEMO.dbo.BOM.CHILD_MATERIAL_ID",
            MANY_TO_MANY,
            "",
            note=(
                "One BOM level only. Use the function "
                f"{TOOLS_SCHEMA}.trace_supply_exposure for the full walk."
            ),
        ),
        JoinEdge(
            "SUPPLY_DEMO.dbo.BOM.PARENT_MATERIAL_ID",
            "SUPPLY_DEMO.dbo.MATERIAL.MATERIAL_ID",
            MANY_TO_ONE,
            "",
            note="Keep only current edges: EFF_TO on or after the as-of date.",
        ),
    ),
    "PackagedProduct to customers and payers": (
        JoinEdge(
            "pharma_demo.raw_3p.rxt_wkly.prscrbr_me",
            "pharma_demo.core.prescriber.prscrbr_me",
            MANY_TO_ONE,
            "",
        ),
        JoinEdge(
            "pharma_demo.core.prescriber.account_id",
            "pharma_demo.core.account.account_id",
            MANY_TO_ONE,
            "",
        ),
        JoinEdge(
            "pharma_demo.core.account.parent_account_id",
            "pharma_demo.core.account.account_id",
            MANY_TO_ONE,
            "",
            note="Roll clinics up to their health system.",
            right_alias="parent_account",
        ),
        JoinEdge(
            "pharma_demo.raw_3p.rxt_wkly.plan_id",
            "pharma_demo.core.payer_spine.plan_id",
            MANY_TO_ONE,
            "",
        ),
    ),
    "Prescription to TherapeuticMarket": (
        JoinEdge(
            "pharma_demo.raw_3p.rxt_wkly.prod_ndc11",
            "pharma_demo.biz.mkt_def_driver.prod_ndc11",
            MANY_TO_MANY,
            "",
            note="Keep the market rows whose eff_from to eff_to window holds the week.",
        ),
    ),
    "Claim to ClaimRejection group": (
        JoinEdge(
            "pharma_demo.raw_3p.clmlns_adj.rej_rsn_cd",
            "pharma_demo.ref.rej_code.rej_rsn_cd",
            MANY_TO_ONE,
            "",
        ),
    ),
    "SalesRep to Prescriber": (
        JoinEdge(
            "pharma_demo.core.rep_roster.terr_id",
            "pharma_demo.core.prescriber.terr_id",
            MANY_TO_MANY,
            "",
            note="TEAL and CORAL reps cover the prescribers in their territory.",
        ),
        JoinEdge(
            "pharma_demo.core.prescriber.terr_id",
            "pharma_demo.core.territory.terr_id",
            MANY_TO_ONE,
            "",
        ),
        JoinEdge(
            "pharma_demo.core.rep_roster.district_id",
            "pharma_demo.core.territory.district_id",
            MANY_TO_MANY,
            "",
            note="INDIGO reps cover every territory in their district.",
        ),
    ),
    "DistributionCenter to demand": (
        JoinEdge(
            "SUPPLY_DEMO.dbo.DC_INV.DC_ID",
            "SUPPLY_DEMO.dbo.WHSLR_SHIP.DC_ID",
            MANY_TO_MANY,
            "",
            note="Join on DC_ID and MATERIAL_ID together.",
        ),
        JoinEdge(
            "SUPPLY_DEMO.dbo.DC_INV.MATERIAL_ID",
            "SUPPLY_DEMO.dbo.WHSLR_SHIP.MATERIAL_ID",
            MANY_TO_MANY,
            "",
            note="Join on DC_ID and MATERIAL_ID together.",
        ),
    ),
}


def _relationship_edges(kb: KnowledgeBase) -> list[JoinEdge]:
    edges = []
    for model in kb.semantic_models:
        sources = {d.name: d.source for d in model.datasets}
        keys = {d.name: set(d.primary_key) for d in model.datasets}
        for rel in model.relationships:
            for left, right in zip(rel.from_columns, rel.to_columns, strict=True):
                unique = keys[rel.to_dataset] == {right}
                edges.append(
                    JoinEdge(
                        f"{sources[rel.from_dataset]}.{left}",
                        f"{sources[rel.to_dataset]}.{right}",
                        MANY_TO_ONE if unique else MANY_TO_MANY,
                        rel.name,
                    )
                )
    return edges


def join_edges(kb: KnowledgeBase, catalog: Catalog) -> list[JoinEdge]:
    """Every join edge, deduplicated on its two columns and left expression.

    Raises ``CompileError`` for a join path without a mapping and for any column
    that does not resolve against the manifest.
    """
    edges = _relationship_edges(kb)
    for path in kb.join_paths:
        if path.name not in JOIN_PATH_EDGES:
            raise CompileError(f"join path {path.name!r} has no Databricks mapping")
        edges.extend(
            JoinEdge(
                e.left,
                e.right,
                e.cardinality,
                path.name,
                e.left_expr,
                e.note,
                e.right_alias,
            )
            for e in JOIN_PATH_EDGES[path.name]
        )
    unique: dict[tuple[str, str, str | None], JoinEdge] = {}
    for edge in edges:
        for ref in (edge.left, edge.right):
            resolved = catalog.resolve(ref)
            if resolved is None or resolved.column is None:
                raise CompileError(
                    f"{edge.source}: column {ref} is not in the manifest"
                )
        unique.setdefault((edge.left, edge.right, edge.left_expr), edge)
    return list(unique.values())


def primary_keys(
    kb: KnowledgeBase, edges: list[JoinEdge]
) -> dict[str, tuple[str, ...]]:
    """Primary keys of Delta tables: declared ones plus the targets of FK edges."""
    keys: dict[str, tuple[str, ...]] = {}
    for model in kb.semantic_models:
        for d in model.datasets:
            if d.primary_key and is_delta(uc_table(d.source)):
                keys[d.source] = d.primary_key
    for edge in edges:
        if edge.declares_fk:
            table, column = uc_column(edge.right)
            keys.setdefault(table, (column,))
    return dict(sorted(keys.items()))
