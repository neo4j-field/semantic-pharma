from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_semantic.shared.cli import main


def test_validate_passes_on_fixture(
    fixture_data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["validate", "--manifest", str(fixture_data / "manifest.json")]) == 0
    assert " 0 errors" in capsys.readouterr().out


def test_validate_fails_on_bad_knowledge(
    knowledge_copy: Path, fixture_data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = knowledge_copy / "join_paths.yaml"
    path.write_text(path.read_text().replace("BOM.CHILD_MATERIAL_ID", "BOM.CHILD_ID"))
    code = main(
        [
            "--knowledge",
            str(knowledge_copy),
            "validate",
            "--manifest",
            str(fixture_data / "manifest.json"),
        ]
    )
    assert code == 1
    assert "SUPPLY_DEMO.dbo.BOM.CHILD_ID" in capsys.readouterr().out


def test_contracts_writes_tables_json(fixture_data: Path, tmp_path: Path) -> None:
    out = tmp_path / "contracts"
    args = ["contracts", "--manifest", str(fixture_data / "manifest.json")]
    assert main([*args, "--out", str(out)]) == 0
    payload = json.loads((out / "tables.json").read_text())
    assert len(payload["tables"]) == 43


def test_import_reference(knowledge_copy: Path, fixture_data: Path) -> None:
    args = ["--knowledge", str(knowledge_copy), "import-reference"]
    assert main([*args, "--data", str(fixture_data)]) == 0
    assert (knowledge_copy / "reference" / "prior_decisions.json").is_file()


def test_missing_manifest_exits_2(tmp_path: Path) -> None:
    assert main(["validate", "--manifest", str(tmp_path / "nope.json")]) == 2


def test_validate_rejects_a_duplicate_concept_name(
    knowledge_copy: Path, fixture_data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = knowledge_copy / "domain.yaml"
    text = path.read_text()
    old = "    name: PackagedProduct\n"
    assert old in text
    path.write_text(text.replace(old, "    name: MedicinalProduct\n", 1))
    code = main(
        [
            "--knowledge",
            str(knowledge_copy),
            "validate",
            "--manifest",
            str(fixture_data / "manifest.json"),
        ]
    )
    assert code == 1
    out = capsys.readouterr().out
    assert "ERROR domain.yaml:concepts: concept name 'MedicinalProduct'" in out
    assert "'medicinal-product'" in out and "'packaged-product'" in out
