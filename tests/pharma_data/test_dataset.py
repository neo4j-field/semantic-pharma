"""Manifest, table set, master data copies and seed determinism."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from pharma_data.generate import generate
from pharma_data.spec import DATABRICKS, FABRIC, KNOWLEDGE_FILES, SPECS

Query = Callable[[str], list[tuple[Any, ...]]]


def test_manifest_header(manifest: dict[str, Any]) -> None:
    assert manifest["seed"] == 42
    assert manifest["as_of"] == "2026-09-30"
    assert len(manifest["manifest_hash"]) == 64


def test_table_set_is_43(manifest: dict[str, Any]) -> None:
    tables = manifest["tables"]
    platforms = [t["platform"] for t in tables]
    assert len(tables) == 43
    assert platforms.count(DATABRICKS) == 29
    assert platforms.count(FABRIC) == 14
    keys = {f"{t['namespace'].split('.')[-1]}.{t['name']}" for t in tables}
    assert keys == set(SPECS)


def test_row_counts_match_parquet(
    manifest: dict[str, Any], data_dir: Path, q: Query
) -> None:
    for table in manifest["tables"]:
        assert table["row_count"] > 0, table["name"]
        assert len(table["content_hash"]) == 64
        path = str(data_dir / table["path"])
        count = q(f"SELECT count(*) FROM read_parquet('{path}')")[0][0]
        assert count == table["row_count"], table["name"]


def test_knowledge_files(manifest: dict[str, Any], data_dir: Path) -> None:
    names = [k["name"] for k in manifest["knowledge"]]
    assert names == list(KNOWLEDGE_FILES)
    for name in KNOWLEDGE_FILES:
        records = json.loads((data_dir / "knowledge" / f"{name}.json").read_text())
        assert records, name


@pytest.mark.parametrize(
    ("table", "rows"),
    [
        ("pharma_demo.core.product", 12),
        ("pharma_demo.biz.mkt_def_driver", 12),
        ("pharma_demo.ref.rej_code", 16),
        ("pharma_demo.ref.chnl", 6),
        ("pharma_demo.ref.cvg_tier", 5),
        ("supply_demo.dbo.PLANT", 4),
        ("supply_demo.dbo.DC", 3),
        ("supply_demo.dbo.WHSLR", 5),
        ("pharma_demo.core.territory", 24),
    ],
)
def test_listed_master_data_in_full(q: Query, table: str, rows: int) -> None:
    assert q(f"SELECT count(*) FROM {table}")[0][0] == rows


def test_every_territory_has_prescribers(q: Query) -> None:
    empty = q(
        "SELECT t.terr_id FROM pharma_demo.core.territory t "
        "LEFT JOIN pharma_demo.core.prescriber p USING (terr_id) "
        "GROUP BY 1 HAVING count(p.prscrbr_me) = 0"
    )
    assert empty == []


def test_seed_42_is_deterministic(manifest: dict[str, Any], tmp_path: Path) -> None:
    again = generate(42, tmp_path)
    assert again["manifest_hash"] == manifest["manifest_hash"]
    second = json.loads((tmp_path / "manifest.json").read_text())
    first_hashes = {t["name"]: t["content_hash"] for t in manifest["tables"]}
    second_hashes = {t["name"]: t["content_hash"] for t in second["tables"]}
    assert first_hashes == second_hashes
    assert second["knowledge"] == manifest["knowledge"]
