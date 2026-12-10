"""Snowsight scripts: the SQL pasted into a worksheet in place of the CLI load."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_load import cli
from pharma_load.manifest import ColumnSpec, TableSpec, load_manifest
from pharma_load.report import LoadError
from pharma_load.snowflake_script import (
    commercial_load_script,
    supply_load_script,
    upload_list,
    vg_views_script,
    write_scripts,
)
from pharma_load.sqltypes import parse_type
from pharma_semantic.shared.tool_contract import Platform

from .conftest import LocalPlatforms

DB = "PHARMA_DEMO"
STAGE = f"{DB}.STAGING.LOAD"


def _table(platform: Platform, namespace: str, name: str, rows: int = 3) -> TableSpec:
    folder = namespace.split(".")[1]
    return TableSpec(
        platform=platform,
        namespace=namespace,
        name=name,
        rel_path=f"{platform}/{folder}/{name}.parquet",
        path=Path(f"/data/{platform}/{folder}/{name}.parquet"),
        row_count=rows,
        content_hash="",
        comment="",
        columns=(ColumnSpec("id", parse_type("STRING"), ""),),
    )


def _commercial() -> list[TableSpec]:
    return [
        _table(Platform.DATABRICKS, "pharma_demo.core", "product"),
        _table(Platform.DATABRICKS, "pharma_demo.mart", "pyr_shr_wk_old"),
        _table(Platform.DATABRICKS, "pharma_demo.sandbox", "pull_for_jen"),
    ]


def _supply() -> list[TableSpec]:
    return [
        _table(Platform.FABRIC, "SUPPLY_DEMO.dbo", "MATERIAL"),
        _table(Platform.FABRIC, "SUPPLY_DEMO.dbo", "BOM"),
    ]


def test_commercial_script_has_three_steps_and_reads_flat_staged_files() -> None:
    sql = commercial_load_script(_commercial(), STAGE)
    assert sql.index("-- STEP 1") < sql.index("-- STEP 2") < sql.index("-- STEP 3")
    assert 'CREATE SCHEMA IF NOT EXISTS "PHARMA_DEMO"."SANDBOX";' in sql
    assert 'CREATE STAGE IF NOT EXISTS "PHARMA_DEMO"."STAGING"."LOAD"' in sql
    assert f"FROM @{STAGE}/product.parquet" in sql
    assert "PUT " not in sql


def test_supply_script_moves_fabric_tables_into_the_supply_schema() -> None:
    sql = supply_load_script(_supply(), DB)
    assert 'CREATE SCHEMA IF NOT EXISTS "PHARMA_DEMO"."SUPPLY";' in sql
    assert '"PHARMA_DEMO"."STAGING"."SUPPLY_LOAD"' in sql
    assert 'CREATE OR REPLACE TABLE "PHARMA_DEMO"."SUPPLY"."MATERIAL"' in sql
    assert f"FROM @{DB}.STAGING.SUPPLY_LOAD/MATERIAL.parquet" in sql
    assert "SUPPLY_DEMO" not in sql
    assert "dbo" not in sql.lower()


def test_views_skip_sandbox_and_named_decoys_but_keep_supply() -> None:
    sql = vg_views_script(
        _commercial(), _supply(), DB, excluded=frozenset({"PYR_SHR_WK_OLD"})
    )
    assert 'VG."PRODUCT" AS SELECT * FROM PHARMA_DEMO.CORE."PRODUCT";' in sql
    assert 'VG."BOM" AS SELECT * FROM PHARMA_DEMO.SUPPLY."BOM";' in sql
    assert "PYR_SHR_WK_OLD" not in sql
    assert "PULL_FOR_JEN" not in sql
    assert sql.count("CREATE OR REPLACE VIEW") == 3
    assert sql.rstrip().endswith("ORDER BY 1;")


def test_views_refuse_two_tables_with_one_name() -> None:
    clash = [
        _table(Platform.DATABRICKS, "pharma_demo.core", "material"),
        *_supply(),
    ]
    with pytest.raises(LoadError, match="MATERIAL"):
        vg_views_script(clash, _supply(), DB, excluded=frozenset())


def test_upload_list_gives_the_local_file_and_row_count() -> None:
    lines = upload_list(_supply()).splitlines()
    assert lines[0] == "local file,rows"
    assert lines[1].endswith("MATERIAL.parquet,3")
    assert len(lines) == 3


def test_write_scripts_writes_all_five_files(
    platforms: LocalPlatforms, tmp_path: Path
) -> None:
    manifest = load_manifest(platforms.manifest_path)
    out = tmp_path / "out"
    written = write_scripts(manifest, "PHARMA_DEMO.STAGING.LOAD", out)
    assert {p.name for p in written} == {
        "snowflake_load.sql",
        "snowflake_upload_files.csv",
        "snowflake_supply_load.sql",
        "snowflake_supply_upload_files.csv",
        "snowflake_vg_views.sql",
    }
    assert all(p.read_text().strip() for p in written)


def test_cli_writes_the_scripts_without_a_connection(
    platforms: LocalPlatforms, tmp_path: Path
) -> None:
    out = tmp_path / "sql"
    code = cli.main(
        [
            "snowflake-sql",
            "--manifest",
            str(platforms.manifest_path),
            "--stage",
            STAGE,
            "--out-dir",
            str(out),
            "--log-dir",
            str(tmp_path / "logs"),
        ],
        platforms.clients(),
    )
    assert code == 0
    assert (out / "snowflake_load.sql").is_file()
    assert (out / "snowflake_vg_views.sql").is_file()
