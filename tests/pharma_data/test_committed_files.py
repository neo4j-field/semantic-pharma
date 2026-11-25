"""The committed files built from the seed-42 data equal a fresh offline build.

Commit 1c06e5f rewrote ``golden_answers.json`` and ``contracts/tables.json`` with
one record per line to keep them under the file length limit, while the builders
still write ``indent=2``. Those two files are compared after both are parsed and
written again in one layout, so key order and value types such as ``1`` against
``true`` or ``1.0`` still count. Every other file is compared byte for byte.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_data.golden.build import (
    ANSWERS_FILE,
    CHANGES_FILE,
    HOLDOUT_FILE,
    build_holdout,
)
from pharma_semantic.shared.contracts import TABLES_CONTRACT, write_tables_contract
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR, load_knowledge
from pharma_semantic.shared.manifest import load_manifest

REPO = Path(__file__).resolve().parents[2]
GOLDEN = REPO / "eval" / "golden"
CONTRACTS = REPO / "contracts"


@pytest.fixture(scope="module")
def holdout_dir(data_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("committed_holdout")
    build_holdout(data_dir, out)
    return out


@pytest.fixture(scope="module")
def contracts_dir(data_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("committed_contracts")
    manifest = load_manifest(data_dir / "manifest.json")
    write_tables_contract(manifest, load_knowledge(DEFAULT_KNOWLEDGE_DIR), out)
    return out


def _layout(path: Path) -> str:
    """The file's JSON in one layout: key order and value types are kept."""
    return json.dumps(json.loads(path.read_text(encoding="utf-8")), indent=1)


def _same_json(fresh: Path, committed: Path) -> None:
    assert _layout(fresh) == _layout(committed), (
        f"{committed.relative_to(REPO)} differs from a fresh build"
    )


def _same_bytes(fresh: Path, committed: Path) -> None:
    assert fresh.read_bytes() == committed.read_bytes(), (
        f"{committed.relative_to(REPO)} differs from a fresh build"
    )


def test_golden_key_matches_a_fresh_build(golden_dir: Path) -> None:
    _same_json(golden_dir / ANSWERS_FILE, GOLDEN / ANSWERS_FILE)


def test_check_rule_log_matches_a_fresh_build(golden_dir: Path) -> None:
    _same_bytes(golden_dir / CHANGES_FILE, GOLDEN / CHANGES_FILE)


def test_holdout_key_matches_a_fresh_build(holdout_dir: Path) -> None:
    _same_bytes(holdout_dir / HOLDOUT_FILE, GOLDEN / HOLDOUT_FILE)


def test_tables_contract_matches_a_fresh_build(contracts_dir: Path) -> None:
    _same_json(contracts_dir / TABLES_CONTRACT, CONTRACTS / TABLES_CONTRACT)


def test_golden_dir_holds_only_built_files() -> None:
    built = {ANSWERS_FILE, CHANGES_FILE, HOLDOUT_FILE}
    assert {p.name for p in GOLDEN.iterdir() if p.is_file()} == built
