"""The Snowflake load path: dialect SQL, settings and the loader on DuckDB."""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import duckdb
import pytest

from pharma_load import cli
from pharma_load.config import ConfigError, SnowflakeSettings
from pharma_load.dialects import DuckDbDialect, SnowflakeDialect
from pharma_load.engines import DuckDbEngine
from pharma_load.manifest import ColumnSpec, TableSpec, load_manifest
from pharma_load.report import LoadError
from pharma_load.snowflake_loader import SnowflakeLoader
from pharma_load.sqltypes import parse_type
from pharma_semantic.shared.tool_contract import Platform

from .conftest import LocalPlatforms

STAGE = "PHARMA_DEMO.STAGING.LOAD"


def _table(comment: str, columns: list[tuple[str, str, str]]) -> TableSpec:
    return TableSpec(
        platform=Platform.DATABRICKS,
        namespace="pharma_demo.core",
        name="Product",
        rel_path="databricks/core/product.parquet",
        path=Path("/data/databricks/core/product.parquet"),
        row_count=3,
        content_hash="",
        comment=comment,
        columns=tuple(ColumnSpec(n, parse_type(t), c) for n, t, c in columns),
    )


def test_literal_escapes_quotes_and_backslashes() -> None:
    dialect = SnowflakeDialect()
    assert dialect.literal("client's") == "'client''s'"
    assert dialect.literal("a\\b") == "'a\\\\b'"


def test_names_are_upper_case_and_quoted() -> None:
    dialect = SnowflakeDialect()
    assert dialect.quote('we"ird') == '"we""ird"'
    assert (
        dialect.table_ref("pharma_demo", "core", "Product")
        == '"PHARMA_DEMO"."CORE"."PRODUCT"'
    )


def test_create_table_applies_only_manifest_comments() -> None:
    table = _table(
        "One row per NDC, including the client's own.",
        [
            ("ndc11", "STRING", "11-digit NDC"),
            ("price", "DECIMAL(18,6)", ""),
            ("units", "INT", ""),
            ("big", "BIGINT", ""),
            ("rate", "DOUBLE", ""),
            ("day", "DATE", ""),
        ],
    )
    (sql,) = SnowflakeDialect().create_table_sql(table)
    assert sql == (
        'CREATE OR REPLACE TABLE "PHARMA_DEMO"."CORE"."PRODUCT" (\n'
        "  \"NDC11\" VARCHAR COMMENT '11-digit NDC',\n"
        '  "PRICE" NUMBER(18,6),\n'
        '  "UNITS" NUMBER(10,0),\n'
        '  "BIG" NUMBER(19,0),\n'
        '  "RATE" FLOAT,\n'
        '  "DAY" DATE\n'
        ")\n"
        "COMMENT = 'One row per NDC, including the client''s own.'"
    )


def test_copy_into_casts_every_column_from_the_staged_file() -> None:
    table = _table("", [("ndc11", "STRING", ""), ("units", "INT", "")])
    sql = SnowflakeDialect().insert_from_parquet_sql(
        table, f"@{STAGE}/databricks/core/product.parquet"
    )
    assert sql == (
        'COPY INTO "PHARMA_DEMO"."CORE"."PRODUCT" ("NDC11", "UNITS") FROM (\n'
        '  SELECT $1:"ndc11"::VARCHAR, $1:"units"::NUMBER(10,0)\n'
        "  FROM @PHARMA_DEMO.STAGING.LOAD/databricks/core/product.parquet\n"
        ")\n"
        "FILE_FORMAT = (TYPE = PARQUET) FORCE = TRUE ON_ERROR = ABORT_STATEMENT"
    )


@pytest.mark.parametrize(
    ("raw", "precision", "scale", "expected"),
    [
        ("TEXT", None, None, "STRING"),
        ("NUMBER", 10, 0, "INT"),
        ("NUMBER", 19, 0, "BIGINT"),
        ("NUMBER", 18, 6, "DECIMAL(18,6)"),
        ("FLOAT", None, None, "DOUBLE"),
        ("DATE", None, None, "DATE"),
        ("TIMESTAMP_LTZ", None, None, "TIMESTAMP"),
        ("BOOLEAN", None, None, "BOOLEAN"),
    ],
)
def test_canonical_type_maps_back_to_the_manifest_name(
    raw: str, precision: int | None, scale: int | None, expected: str
) -> None:
    assert SnowflakeDialect().canonical_type(raw, precision, scale) == expected


def test_metadata_queries_read_the_information_schema() -> None:
    dialect = SnowflakeDialect()
    columns = dialect.columns_sql("pharma_demo", "core", "product")
    assert 'FROM "PHARMA_DEMO".INFORMATION_SCHEMA.COLUMNS' in columns
    assert "TABLE_SCHEMA = 'CORE'" in columns
    assert "TABLE_NAME = 'PRODUCT'" in columns
    assert "COMMENT" in columns
    tables = dialect.list_tables_sql("pharma_demo", "core")
    assert 'FROM "PHARMA_DEMO".INFORMATION_SCHEMA.TABLES' in tables


def test_stage_and_database_statements() -> None:
    dialect = SnowflakeDialect()
    assert dialect.create_database_sql("pharma_demo") == (
        'CREATE DATABASE IF NOT EXISTS "PHARMA_DEMO"'
    )
    assert dialect.create_schema_sql("pharma_demo", "core") == (
        'CREATE SCHEMA IF NOT EXISTS "PHARMA_DEMO"."CORE"'
    )
    assert dialect.create_stage_sql("PHARMA_DEMO.STAGING.LOAD") == (
        'CREATE STAGE IF NOT EXISTS "PHARMA_DEMO"."STAGING"."LOAD" '
        "FILE_FORMAT = (TYPE = PARQUET)"
    )
    assert dialect.put_sql(
        Path("/data/databricks/core/product.parquet"),
        f"@{STAGE}/databricks/core/product.parquet",
    ) == (
        "PUT 'file:///data/databricks/core/product.parquet' "
        "@PHARMA_DEMO.STAGING.LOAD/databricks/core "
        "AUTO_COMPRESS = FALSE OVERWRITE = TRUE"
    )


def test_settings_need_a_connection_name_and_a_stage() -> None:
    env = {
        "SNOWFLAKE_CONNECTION_NAME": "pharma",
        "PHARMA_SNOWFLAKE_STAGE": STAGE,
    }
    settings = SnowflakeSettings.from_env(env)
    assert settings.connection_name == "pharma"
    assert settings.stage == STAGE
    assert settings.warehouse is None
    with pytest.raises(ConfigError, match="SNOWFLAKE_CONNECTION_NAME"):
        SnowflakeSettings.from_env({"PHARMA_SNOWFLAKE_STAGE": STAGE})


@pytest.mark.parametrize("stage", ["LOAD", "A.B", "OTHER_DB.STAGING.LOAD"])
def test_settings_reject_a_stage_outside_the_data_database(stage: str) -> None:
    env = {"SNOWFLAKE_CONNECTION_NAME": "pharma", "PHARMA_SNOWFLAKE_STAGE": stage}
    with pytest.raises(ConfigError, match="PHARMA_SNOWFLAKE_STAGE"):
        SnowflakeSettings.from_env(env)


class _LocalStage:
    """A Snowflake stage that is a local folder."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.puts: list[str] = []
        self.prepared = 0

    def prepare(self) -> None:
        self.prepared += 1

    def local(self, staged_path: str) -> str:
        return str(self.root / staged_path.removeprefix("@"))

    def put(self, local_file: Path, staged_path: str) -> None:
        target = Path(self.local(staged_path))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(local_file, target)
        self.puts.append(staged_path)


def _loader(
    platforms: LocalPlatforms, stage: _LocalStage
) -> tuple[SnowflakeLoader, duckdb.DuckDBPyConnection]:
    connection = duckdb.connect(str(platforms.dbx_db))
    engine = DuckDbEngine(connection, DuckDbDialect(path_resolver=stage.local))
    return SnowflakeLoader(stage, engine, STAGE), connection


def test_load_creates_every_table_and_is_repeatable(
    platforms: LocalPlatforms, tmp_path: Path
) -> None:
    manifest = load_manifest(platforms.manifest_path)
    stage = _LocalStage(tmp_path / "stage")
    loader, connection = _loader(platforms, stage)
    with connection:
        first = loader.load(manifest)
        second = loader.load(manifest)
        expected = manifest.for_platform(Platform.DATABRICKS)
        assert first.platform == "snowflake"
        assert first.manifest_hash == manifest.manifest_hash
        assert second.tables == first.tables
        assert len(first.tables) == len(expected)
        for table in expected:
            ref = f"{table.catalog}.{table.schema}.{table.name}"
            sql = f"SELECT count(*) FROM {ref}"  # noqa: S608
            rows = connection.execute(sql).fetchone()
            assert rows == (table.row_count,)
        assert stage.prepared == 2
        staged = {path.split("/", 1)[1] for path in stage.puts}
        assert staged == {table.rel_path for table in expected}


def test_load_stops_before_any_upload_when_parquet_disagrees(
    platforms: LocalPlatforms, tmp_path: Path
) -> None:
    manifest = load_manifest(platforms.manifest_path)
    victim = manifest.for_platform(Platform.DATABRICKS)[0]
    victim.path.unlink()
    stage = _LocalStage(tmp_path / "stage")
    loader, connection = _loader(platforms, stage)
    with connection, pytest.raises(LoadError):
        loader.load(manifest)
    assert stage.puts == []


def test_cli_loads_snowflake_and_writes_a_run_log(
    platforms: LocalPlatforms, tmp_path: Path
) -> None:
    stage = _LocalStage(tmp_path / "stage")

    @contextmanager
    def engine() -> Iterator[DuckDbEngine]:
        with duckdb.connect(str(platforms.dbx_db)) as connection:
            yield DuckDbEngine(connection, DuckDbDialect(path_resolver=stage.local))

    clients = replace(
        platforms.clients(),
        snowflake_engine=engine,
        snowflake_stage_files=lambda _engine: stage,
        snowflake_stage=lambda: STAGE,
    )
    log_dir = tmp_path / "logs"
    code = cli.main(
        [
            "snowflake",
            "--manifest",
            str(platforms.manifest_path),
            "--log-dir",
            str(log_dir),
        ],
        clients,
    )
    assert code == 0
    (record,) = [json.loads(p.read_text()) for p in log_dir.glob("snowflake-*.json")]
    assert record["result"]["platform"] == "snowflake"
    assert record["result"]["ok"] is True


def test_cli_reports_missing_snowflake_clients(
    platforms: LocalPlatforms, tmp_path: Path
) -> None:
    code = cli.main(
        ["snowflake", "--manifest", str(platforms.manifest_path)],
        platforms.clients(),
    )
    assert code == 2
