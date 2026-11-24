from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_semantic.shared.knowledge import ImportedSet, load_knowledge
from pharma_semantic.shared.manifest import load_manifest
from pharma_semantic.shared.reference import (
    ReferenceImportError,
    check_rows,
    import_reference,
)
from pharma_semantic.shared.validate import validate


def test_import_writes_every_set(knowledge_copy: Path, fixture_data: Path) -> None:
    kb = load_knowledge(knowledge_copy)
    written = {f.name: f.rows for f in import_reference(kb, fixture_data)}
    assert written == {
        "supply_contracts": 5,
        "dc_service_regions": 3,
        "list_prices": 5,
        "lead_times": 17,
        "approved_substitutes": 2,
        "prior_decisions": 1,
    }
    index = json.loads((knowledge_copy / "reference" / "index.json").read_text())
    manifest = load_manifest(fixture_data / "manifest.json")
    assert index["manifest_hash"] == manifest.manifest_hash
    lead = json.loads((knowledge_copy / "reference" / "lead_times.json").read_text())
    fg = next(r for r in lead if r.get("material_id") == "FG-1001")
    assert fg["qc_days"] == 14


def test_validator_is_clean_after_import(
    knowledge_copy: Path, fixture_data: Path
) -> None:
    kb = load_knowledge(knowledge_copy)
    import_reference(kb, fixture_data)
    report = validate(kb, load_manifest(fixture_data / "manifest.json"))
    assert report.errors == []
    assert not [w for w in report.warnings if "reference" in w]


def test_hash_mismatch_writes_nothing(knowledge_copy: Path, data_copy: Path) -> None:
    path = data_copy / "knowledge" / "list_prices.json"
    path.write_text(path.read_text().replace("420", "421"))
    kb = load_knowledge(knowledge_copy)
    with pytest.raises(ReferenceImportError, match="list_prices: sha256"):
        import_reference(kb, data_copy)
    assert not (knowledge_copy / "reference").exists()


def test_missing_manifest_entry(knowledge_copy: Path, data_copy: Path) -> None:
    manifest_path = data_copy / "manifest.json"
    raw = json.loads(manifest_path.read_text())
    raw["knowledge"] = [k for k in raw["knowledge"] if k["name"] != "prior_decisions"]
    manifest_path.write_text(json.dumps(raw))
    with pytest.raises(ReferenceImportError, match="prior_decisions: no entry"):
        import_reference(load_knowledge(knowledge_copy), data_copy)


def test_row_checks() -> None:
    spec = ImportedSet(
        name="lead_times",
        source="test",
        key=("material_typ", "material_id"),
        fields=("material_typ", "material_id", "make_days", "note"),
        optional=("material_typ", "material_id", "make_days", "note"),
    )
    rows = [
        {"material_typ": "FG", "make_days": 1},
        {"material_typ": "FG", "make_days": 2},
        {"make_days": 3},
        {"material_id": "RM-221", "lead_days": 6},
    ]
    errors = check_rows(spec, rows)
    assert any("[1]: duplicate key" in e for e in errors)
    assert any("[2]: key" in e and "is empty" in e for e in errors)
    assert any("[3]: unknown fields ['lead_days']" in e for e in errors)
    required = ImportedSet("dc", "test", ("dc",), ("dc", "states"))
    assert check_rows(required, [{"dc": "DC-EAST"}]) == [
        "dc[0]: missing fields ['states']"
    ]
    assert check_rows(required, {"dc": "DC-EAST"}) == [
        "dc: expected a JSON list of objects"
    ]
