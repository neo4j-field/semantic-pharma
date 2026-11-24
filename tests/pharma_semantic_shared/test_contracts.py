from __future__ import annotations

from typing import Any

import pytest

from pharma_semantic.shared.contracts import build_tables_contract
from pharma_semantic.shared.knowledge import KnowledgeBase
from pharma_semantic.shared.manifest import Manifest


@pytest.fixture
def tables(manifest: Manifest, kb: KnowledgeBase) -> dict[str, dict[str, Any]]:
    contract = build_tables_contract(manifest, kb)
    assert contract["manifest_hash"] == manifest.manifest_hash
    return {t["fq_name"]: t for t in contract["tables"]}


def test_every_manifest_table_is_in_the_contract(
    tables: dict[str, dict[str, Any]],
) -> None:
    assert len(tables) == 43
    assert sum(t["platform"] == "fabric" for t in tables.values()) == 14


def test_frozen_not_null_and_comments(tables: dict[str, dict[str, Any]]) -> None:
    purch = tables["SUPPLY_DEMO.dbo.PURCH_ORD"]
    nullable = {c["name"]: c["nullable"] for c in purch["columns"]}
    assert nullable["PO_ID"] == "NO"
    assert nullable["SUPPLIER_ID"] == "YES"
    assert purch["comment"] is None
    assert purch["federated_name"] == "supply_demo.dbo.purch_ord"
    assert tables["pharma_demo.raw_3p.rxt_wkly"]["comment"] is None
    assert tables["pharma_demo.ref.chnl"]["comment"] == "Channel code lookup."
    assert all(c["comment"] is None for t in tables.values() for c in t["columns"])


def test_governance_block(tables: dict[str, dict[str, Any]]) -> None:
    old = tables["pharma_demo.mart.pyr_shr_wk_old"]["governance"]
    assert old == {"status": "deprecated", "replaced_by": "pharma_demo.mart.pyr_shr_wk"}
    assert tables["pharma_demo.sandbox.pull_for_jen"]["governance"]["status"] == (
        "sandbox"
    )
    assert tables["pharma_demo.core.product"]["governance"]["status"] == "ratified"
