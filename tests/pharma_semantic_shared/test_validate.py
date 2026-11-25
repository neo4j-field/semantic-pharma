from __future__ import annotations

import json
from pathlib import Path

from pharma_semantic.shared.knowledge import KnowledgeBase, load_knowledge
from pharma_semantic.shared.manifest import Catalog, Manifest, load_manifest
from pharma_semantic.shared.validate import validate


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text()
    assert old in text, f"{old!r} not in {path.name}"
    path.write_text(text.replace(old, new, 1))


def test_fixture_manifest_passes(kb: KnowledgeBase, manifest: Manifest) -> None:
    report = validate(kb, manifest)
    assert report.errors == []
    assert report.refs_checked > 400


def test_catalog_resolves_all_three_spellings(manifest: Manifest) -> None:
    catalog = Catalog(manifest)
    assert catalog.resolve("pharma_demo.core.product.prod_ndc11") is not None
    assert catalog.resolve("SUPPLY_DEMO.dbo.BOM.CHILD_MATERIAL_ID") is not None
    assert catalog.resolve("supply_demo.dbo.bom.child_material_id") is not None
    assert catalog.resolve("pharma_demo.core.PRODUCT") is None
    assert catalog.resolve("SUPPLY_DEMO.dbo.bom") is None
    assert catalog.resolve("pharma_demo.raw_3p.spp_dispense") is None


def test_bad_column_in_domain_is_an_error(
    knowledge_copy: Path, manifest: Manifest
) -> None:
    _edit(knowledge_copy / "domain.yaml", "[prscrbr_me, npi,", "[prscrbr_me, npi_nbr,")
    report = validate(load_knowledge(knowledge_copy), manifest)
    assert any("pharma_demo.core.prescriber.npi_nbr" in e for e in report.errors)


def test_bad_metric_column_is_an_error(
    knowledge_copy: Path, manifest: Manifest
) -> None:
    _edit(
        knowledge_copy / "semantic_model.yaml",
        "claims.abndn_flg = 'Y'",
        "claims.abandon = 'Y'",
    )
    report = validate(load_knowledge(knowledge_copy), manifest)
    assert any("clmlns_adj.abandon" in e for e in report.errors)


def test_short_names_in_prose_are_checked(
    knowledge_copy: Path, manifest: Manifest
) -> None:
    _edit(
        knowledge_copy / "business_rules.yaml",
        "core.account.parent_account_id",
        "core.account.parent_id",
    )
    report = validate(load_knowledge(knowledge_copy), manifest)
    assert any("core.account.parent_id is not a column" in e for e in report.errors)


def test_snowflake_names_are_flagged(knowledge_copy: Path, manifest: Manifest) -> None:
    _edit(knowledge_copy / "policies.yaml", "Summarize or aggregate", "Use Snowflake")
    report = validate(load_knowledge(knowledge_copy), manifest)
    assert any("Snowflake" in e for e in report.errors)


def test_unknown_role_and_concept_are_errors(
    knowledge_copy: Path, manifest: Manifest
) -> None:
    _edit(
        knowledge_copy / "policies.yaml",
        "permits_roles: [FIELD_SALES",
        "permits_roles: [REP",
    )
    _edit(knowledge_copy / "business_rules.yaml", "[Account, Wholesaler]", "[Customer]")
    report = validate(load_knowledge(knowledge_copy), manifest)
    assert any("unknown role 'REP'" in e for e in report.errors)
    assert any("unknown concept 'Customer'" in e for e in report.errors)


def test_missing_manifest_table_is_an_error(
    kb: KnowledgeBase, fixture_data: Path, tmp_path: Path
) -> None:
    raw = json.loads((fixture_data / "manifest.json").read_text())
    raw["tables"] = [t for t in raw["tables"] if t["name"] != "MATERIAL_NDC_XREF"]
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(raw))
    report = validate(kb, load_manifest(path))
    assert any("SUPPLY_DEMO.dbo.MATERIAL_NDC_XREF" in e for e in report.errors)


def test_sandbox_table_needs_status(knowledge_copy: Path, manifest: Manifest) -> None:
    _edit(
        knowledge_copy / "table_status.yaml",
        '  - {table: "${PHARMA_DBX_DATA_CATALOG}.sandbox.pull_for_jen", '
        "status: sandbox}\n",
        "",
    )
    report = validate(load_knowledge(knowledge_copy), manifest)
    assert any("pull_for_jen: sandbox table" in e for e in report.errors)


def test_duplicate_concept_name_names_both_entries(
    knowledge_copy: Path, manifest: Manifest
) -> None:
    _edit(
        knowledge_copy / "domain.yaml",
        "    name: PackagedProduct\n",
        "    name: MedicinalProduct\n",
    )
    report = validate(load_knowledge(knowledge_copy), manifest)
    dupes = [e for e in report.errors if "is used by two entries" in e]
    assert dupes == [
        "domain.yaml:concepts: concept name 'MedicinalProduct' is used by two "
        "entries, [0] with id 'medicinal-product' and [1] with id 'packaged-product'"
    ]


def test_duplicate_data_product_name_names_both_entries(
    knowledge_copy: Path, manifest: Manifest
) -> None:
    _edit(
        knowledge_copy / "data_products.yaml",
        "    name: Market Access\n",
        "    name: Commercial Demand\n",
    )
    report = validate(load_knowledge(knowledge_copy), manifest)
    dupes = [e for e in report.errors if "is used by two entries" in e]
    assert dupes == [
        "data_products.yaml:data_products: data product name 'Commercial Demand' "
        "is used by two entries, [0] with id 'commercial-demand' and [1] with id "
        "'market-access'"
    ]
