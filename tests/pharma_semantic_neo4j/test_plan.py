"""The load plan: knowledge coverage, BOM validity and the parquet source."""

from __future__ import annotations

import dataclasses
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import BuildInputs, build_plan
from pharma_semantic.neo4j.catalog import table_aliases
from pharma_semantic.neo4j.model import NODE_KEYS, REL_SPECS, LoadPlan, PlanError
from pharma_semantic.neo4j.reference import ReferenceDataError
from pharma_semantic.neo4j.sources import MemorySource, ParquetSource, SourceError
from pharma_semantic.neo4j.supply import SUPPLY_TABLES, compile_supply
from pharma_semantic.shared.knowledge import load_knowledge
from pharma_semantic.shared.manifest import Catalog, Manifest

from .conftest import make_inputs, rename_concept

SUPPLY_LABELS = {
    "Material",
    "Supplier",
    "Plant",
    "DistributionCenter",
    "Wholesaler",
    "PackagedProduct",
}


def keys(plan: LoadPlan, label: str) -> set[object]:
    return set(plan.nodes.get(label, {}))


def test_every_knowledge_element_has_a_node(
    inputs: BuildInputs, plan: LoadPlan
) -> None:
    kb = inputs.kb
    assert keys(plan, "Concept") == {c.id for c in kb.concepts}
    assert keys(plan, "Metric") == set(kb.metrics())
    assert keys(plan, "SemanticModel") == {m.name for m in kb.semantic_models}
    assert keys(plan, "JoinPath") == {j.name for j in kb.join_paths}
    assert keys(plan, "BusinessRule") == {r.id for r in kb.business_rules}
    assert keys(plan, "Policy") == {p.id for p in kb.policies}
    assert keys(plan, "Standard") == {s.key for s in kb.standards}
    assert keys(plan, "DataProduct") == {d.id for d in kb.data_products}
    assert keys(plan, "Report") == {r.name for r in kb.reports}
    assert keys(plan, "Team") == {t.name for t in kb.teams}
    assert keys(plan, "Role") == {r.name for r in kb.roles}
    assert keys(plan, "ReferenceSet") == {s.name for s in kb.imported_sets} | {
        s.name for s in kb.warehouse_sets
    }
    assert keys(plan, "Table") == {t.fq_name for t in inputs.manifest.tables}
    assert len(keys(plan, "Column")) == sum(
        len(t.columns) for t in inputs.manifest.tables
    )


def test_concepts_and_data_products_are_keyed_by_id_and_carry_their_names(
    inputs: BuildInputs, plan: LoadPlan
) -> None:
    # schema.cypher makes name unique on both labels, so every node needs its name.
    for label, items in (
        ("Concept", inputs.kb.concepts),
        ("DataProduct", inputs.kb.data_products),
    ):
        names = {k: row["props"]["name"] for k, row in plan.nodes[label].items()}
        assert names == {item.id: item.name for item in items}, label
        assert len(set(names.values())) == len(names), label


def test_schema_keys_concepts_and_data_products_by_id() -> None:
    schema = cypher.load_file(cypher.SCHEMA_FILE)
    for label, name, prop in (
        ("Concept", "constraint_concept_id_key", "id"),
        ("DataProduct", "constraint_data_product_id_key", "id"),
        ("Concept", "constraint_concept_name_unique", "name"),
        ("DataProduct", "constraint_data_product_name_unique", "name"),
    ):
        assert schema[name].strip().endswith(f"REQUIRE n.{prop} IS UNIQUE"), name
        assert f"FOR (n:{label})" in schema[name], name


@pytest.mark.parametrize("label", ["Concept", "DataProduct"])
def test_load_merges_matches_and_prunes_by_id(label: str) -> None:
    statements = cypher.load_file(cypher.LOAD_FILE)
    assert f"MERGE (n:{label} {{id: row.key}})" in statements[f"node_{label}"]
    assert "NOT n.id IN $keys" in statements[f"prune_{label}"]
    bound = re.compile(rf":{label} \{{(\w+):")
    matched = [
        (name, prop)
        for name, text in statements.items()
        for prop in bound.findall(text)
    ]
    assert matched
    assert {prop for _, prop in matched} == {"id"}, matched


def test_a_renamed_concept_keeps_its_key_and_links(
    tmp_path: Path, plan: LoadPlan
) -> None:
    root = tmp_path / "renamed"
    renamed = build_plan(rename_concept(root, "PurchaseOrder", "SupplyOrder"))
    row = renamed.nodes["Concept"]["purchase-order"]
    assert row["props"]["name"] == "SupplyOrder"
    assert set(renamed.nodes["Concept"]) == set(plan.nodes["Concept"])
    assert renamed.rels == plan.rels
    assert renamed.concept_rels == plan.concept_rels


@pytest.mark.parametrize(
    ("file", "old", "new"),
    [
        ("domain.yaml", "name: ClaimRejection", "name: Claim"),
        ("data_products.yaml", "name: Supply Network", "name: Field Force"),
    ],
)
def test_a_shared_name_fails_the_plan(
    tmp_path: Path, file: str, old: str, new: str
) -> None:
    inputs = make_inputs(tmp_path)
    path = tmp_path / "knowledge" / file
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1
    path.write_text(text.replace(old, new), encoding="utf-8")
    kb = load_knowledge(tmp_path / "knowledge")
    with pytest.raises(PlanError, match="is used by ids"):
        build_plan(dataclasses.replace(inputs, kb=kb))


def test_policy_nodes_carry_only_the_arm_facing_text(
    inputs: BuildInputs, plan: LoadPlan
) -> None:
    for policy in inputs.kb.policies:
        props = plan.nodes["Policy"][policy.id]["props"]
        assert props["text"] == policy.text
        assert "implementation_note" not in props
        assert all("pharma_semantic" not in str(v) for v in props.values()), policy.id


def test_knowledge_relationships_resolve(inputs: BuildInputs, plan: LoadPlan) -> None:
    kb = inputs.kb
    assert len(plan.concept_rel_rows()) == len(kb.concept_relationships)
    counts = plan.expected_counts()
    assert counts["MEASURES:Metric->Concept"] == len(kb.metric_links)
    assert counts["APPLIES_TO:Policy->Role"] == sum(
        len(p.applies_to_roles) for p in kb.policies
    )
    # Only supply-network endpoints the fixture rows do not hold may be missing.
    for line in plan.dangling():
        assert any(f"no {label} " in line for label in SUPPLY_LABELS), line


def test_table_status_and_replacements(inputs: BuildInputs, plan: LoadPlan) -> None:
    tables = plan.nodes["Table"]
    for status in inputs.kb.table_status:
        assert tables[status.table]["props"]["status"] == status.status
    replaced = {
        (r["start"], r["end"]) for r in plan.rel_rows("REPLACED_BY:Table->Table")
    }
    assert replaced == {
        (s.table, s.replaced_by) for s in inputs.kb.table_status if s.replaced_by
    }


def test_reference_rows_and_decision_trace(plan: LoadPlan) -> None:
    rows = plan.nodes["ReferenceRow"]
    row = rows["approved_substitutes|LACRIVIA"]["props"]
    assert json.loads(row["data"])["substitute"] == "CYCLOSPORINE OS"
    trace = plan.nodes["DecisionTrace"]["DT-Q14-001"]["props"]
    assert trace["role"] == "SUPPLY_PLANNER"
    used = {
        name.split("->")[1]: [r["end"] for r in plan.rel_rows(name)]
        for name in plan.rels
        if name.startswith("USED:")
    }
    assert "SUPPLY_DEMO.dbo.SUPPLIER" in used["Table"]
    # The decision names them; the plan links them by id.
    assert used["Concept"] == ["supplier"]
    assert used["DataProduct"] == ["supply-network"]
    assert plan.has_node("LeadTime", "material:RM-221")
    assert plan.has_node("LeadTime", "type:FILL")


SOURCE_LABELS = {
    "Material", "Supplier", "Plant", "DistributionCenter", "Wholesaler",
    "PackagedProduct", "TherapeuticMarket", "Channel", "CoverageTier",
    "RejectCode", "RejectGroup", "Territory", "District",
}  # fmt: skip
"""Labels the load once built from Fabric and Databricks source rows."""


def test_plan_holds_no_source_rows(inputs: BuildInputs, plan: LoadPlan) -> None:
    assert "source" not in {f.name for f in dataclasses.fields(BuildInputs)}
    assert not SOURCE_LABELS & (set(NODE_KEYS) | set(plan.nodes))
    assert all(SOURCE_LABELS.isdisjoint((s.start, s.end)) for s in REL_SPECS)
    # Medicinal products come only from the imported approved substitutes.
    substitutes = inputs.imported["approved_substitutes"]
    names = {r[k] for r in substitutes for k in ("brand", "substitute") if r.get(k)}
    assert keys(plan, "MedicinalProduct") == names
    assert plan.dangling() == []


def test_missing_reference_import_fails(inputs: BuildInputs) -> None:
    empty = BuildInputs(
        manifest=inputs.manifest,
        kb=inputs.kb,
        catalog=inputs.catalog,
        source=inputs.source,
        imported={},
    )
    with pytest.raises(ReferenceDataError, match="import-reference"):
        build_plan(empty)


def test_bom_edges_split_on_validity(plan: LoadPlan) -> None:
    current = {
        (r["start"], r["end"]) for r in plan.rel_rows("COMPONENT_OF:Material->Material")
    }
    expired = plan.rel_rows("WAS_COMPONENT_OF:Material->Material")
    assert [(r["start"], r["end"]) for r in expired] == [("RM-221", "FG-2001")]
    assert expired[0]["props"]["effTo"] == date(2025, 12, 31)
    # A future edge is loaded as current; the tools filter on effFrom.
    assert ("RM-221", "FG-2002") in current
    assert ("RM-221", "FG-2001") not in current


def test_bom_edge_on_as_of_date_is_current() -> None:
    plan = LoadPlan()
    bom = {
        "CHILD_MATERIAL_ID": "A",
        "PARENT_MATERIAL_ID": "B",
        "QTY_PER": 1,
        "EFF_FROM": "2024-01-01",
        "EFF_TO": "2026-09-30",
    }
    compile_supply(plan, MemorySource({SUPPLY_TABLES["bom"]: [bom]}), date(2026, 9, 30))
    assert len(plan.rel_rows("COMPONENT_OF:Material->Material")) == 1
    plan = LoadPlan()
    compile_supply(plan, MemorySource({SUPPLY_TABLES["bom"]: [bom]}), date(2026, 10, 1))
    assert len(plan.rel_rows("WAS_COMPONENT_OF:Material->Material")) == 1


def test_same_edge_with_two_validity_windows_stays_two_edges() -> None:
    plan = LoadPlan()
    rows: list[dict[str, Any]] = [
        {
            "CHILD_MATERIAL_ID": "A",
            "PARENT_MATERIAL_ID": "B",
            "EFF_FROM": "2020-01-01",
            "EFF_TO": "2022-12-31",
        },
        {
            "CHILD_MATERIAL_ID": "A",
            "PARENT_MATERIAL_ID": "B",
            "EFF_FROM": "2023-01-01",
            "EFF_TO": None,
        },
    ]
    compile_supply(plan, MemorySource({SUPPLY_TABLES["bom"]: rows}), date(2026, 9, 30))
    assert len(plan.rel_rows("WAS_COMPONENT_OF:Material->Material")) == 1
    assert len(plan.rel_rows("COMPONENT_OF:Material->Material")) == 1


def test_parquet_source_reads_bom(manifest: Manifest, tmp_path: Path) -> None:
    entry = Catalog(manifest).table(SUPPLY_TABLES["bom"])
    assert entry is not None
    path = tmp_path / entry.path
    path.parent.mkdir(parents=True)
    pq.write_table(
        pa.table(
            {
                "CHILD_MATERIAL_ID": ["RM-1", "RM-1"],
                "PARENT_MATERIAL_ID": ["FG-1", "FG-2"],
                "QTY_PER": pa.array(
                    [Decimal("1.5"), Decimal("2.0")], type=pa.decimal128(9, 3)
                ),
                "EFF_FROM": [date(2024, 1, 1), date(2020, 1, 1)],
                "EFF_TO": [None, date(2021, 1, 1)],
            }
        ),
        path,
    )
    source = ParquetSource(manifest, tmp_path)
    rows = source.rows(SUPPLY_TABLES["bom"])
    assert rows[0]["QTY_PER"] == 1.5
    assert rows[0]["EFF_TO"] is None
    assert rows[1]["EFF_TO"] == date(2021, 1, 1)
    # The other supply tables have no parquet file here, so plan from the BOM rows.
    plan = LoadPlan()
    compile_supply(plan, MemorySource({SUPPLY_TABLES["bom"]: rows}), date(2026, 9, 30))
    assert [r["end"] for r in plan.rel_rows("COMPONENT_OF:Material->Material")] == [
        "FG-1"
    ]
    assert [r["end"] for r in plan.rel_rows("WAS_COMPONENT_OF:Material->Material")] == [
        "FG-2"
    ]
    with pytest.raises(SourceError, match="does not exist"):
        source.rows(SUPPLY_TABLES["material"])
    with pytest.raises(SourceError, match="not in the manifest"):
        source.rows("nope.nope")


def test_plan_rejects_undeclared_shapes() -> None:
    plan = LoadPlan()
    with pytest.raises(PlanError):
        plan.node("Nope", "x")
    with pytest.raises(PlanError):
        plan.rel("SUPPLIES", "Material", "a", "Supplier", "b")
    with pytest.raises(PlanError):
        plan.rel("COMPONENT_OF", "Material", "a", "Material", "b")


def test_table_aliases(manifest: Manifest) -> None:
    by_name = {t.fq_name: t for t in manifest.tables}
    dbx = table_aliases(by_name["pharma_demo.raw_3p.pathpt_lvl"], True)
    assert "raw_3p.pathpt_lvl" in dbx
    assert "pathpt_lvl" in dbx
    fabric = table_aliases(by_name["SUPPLY_DEMO.dbo.SUPPLIER"], True)
    assert "supplier" in fabric
    shared = table_aliases(by_name["pharma_demo.core.account"], False)
    assert "account" not in shared
    assert "core.account" in shared


def test_bare_names_alias_only_unique_tables(plan: LoadPlan) -> None:
    aliases = {row["key"]: row["props"]["aliases"] for row in plan.node_rows("Table")}
    owners: dict[str, list[str]] = {}
    for table, names in aliases.items():
        for name in names:
            owners.setdefault(name, []).append(table)
    assert all(len(tables) == 1 for tables in owners.values())
    assert "pathpt_lvl" in aliases["pharma_demo.raw_3p.pathpt_lvl"]
