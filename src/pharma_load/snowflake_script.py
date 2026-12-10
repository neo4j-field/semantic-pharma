"""Snowsight scripts: the load as SQL a person pastes into a worksheet.

``pharma-load snowflake`` needs a working CLI login. When the account blocks
that login, these scripts do the same load by hand. Each script builds its
statements with ``SnowflakeDialect``, so the tables match the CLI load exactly.
The parquet files are uploaded to the stage in the Snowsight UI, at the stage
root, so the scripts read flat file names instead of the loader's folders.

Three scripts come out. The commercial tables load into their own schemas. The
Fabric supply tables are copied into one ``SUPPLY`` schema. A third script makes
one ``VG`` schema of views over both, because a Neo4j Aura Virtual Graph data
source reads a single schema.
"""

from __future__ import annotations

from collections.abc import Collection, Sequence
from dataclasses import replace
from pathlib import Path

from pharma_load.dialects import SnowflakeDialect
from pharma_load.manifest import Manifest, TableSpec
from pharma_load.report import LoadError
from pharma_semantic.shared.tool_contract import Platform

SUPPLY_SCHEMA = "SUPPLY"
SUPPLY_STAGE = "SUPPLY_LOAD"
STAGING_SCHEMA = "STAGING"
VIEW_SCHEMA = "VG"
SKIPPED_SCHEMAS = frozenset({"SANDBOX"})
# Backup and superseded copies of real tables. They stay in Snowflake but out of VG.
DECOY_TABLES = frozenset({"PYR_SHR_WK_OLD", "CLMLNS_ADJ_BKP_2025"})

_DIALECT = SnowflakeDialect()


def _load_statements(tables: Sequence[TableSpec], stage: str) -> list[str]:
    out: list[str] = []
    for table in tables:
        out += [statement + ";" for statement in _DIALECT.create_table_sql(table)]
        copy = _DIALECT.insert_from_parquet_sql(table, f"@{stage}/{table.name}.parquet")
        out += [copy + ";", ""]
    return out


def commercial_load_script(tables: Sequence[TableSpec], stage: str) -> str:
    """Create the schemas and stage, load every commercial table, count the rows."""
    database, staging_schema, _ = stage.split(".")
    out = [
        "-- Run in a Snowsight SQL worksheet. Role: ACCOUNTADMIN.",
        "-- Step 1 creates the objects. Upload the parquet files to the stage root",
        "-- before running step 2.",
        "",
        "-- STEP 1",
        _DIALECT.create_database_sql(database) + ";",
        _DIALECT.create_schema_sql(database, staging_schema) + ";",
        _DIALECT.create_stage_sql(stage) + ";",
    ]
    schemas = sorted({(t.catalog, t.schema) for t in tables})
    out += [_DIALECT.create_schema_sql(c, s) + ";" for c, s in schemas]
    out += ["", "-- STEP 2 (after the upload)"]
    out += _load_statements(tables, stage)
    out += [
        "-- STEP 3: row counts, compare with the manifest",
        "SELECT table_schema, table_name, row_count",
        f'FROM "{database}".INFORMATION_SCHEMA.TABLES',
        f"WHERE table_schema NOT IN ('INFORMATION_SCHEMA', '{staging_schema}')",
        "ORDER BY 1, 2;",
    ]
    return "\n".join(out) + "\n"


def supply_load_script(
    tables: Sequence[TableSpec], database: str, schema: str = SUPPLY_SCHEMA
) -> str:
    """Copy the Fabric tables into one Snowflake schema, from their own stage."""
    stage = f"{database}.{STAGING_SCHEMA}.{SUPPLY_STAGE}"
    moved = [replace(t, namespace=f"{database}.{schema}") for t in tables]
    out = [
        "-- Run in a Snowsight SQL worksheet. Role: ACCOUNTADMIN.",
        f"-- Copies the {len(moved)} supply tables into the {schema} schema.",
        "-- Step 1 creates the objects. Upload the parquet files to the stage root",
        "-- before running step 2.",
        "",
        "-- STEP 1",
        _DIALECT.create_schema_sql(database, STAGING_SCHEMA) + ";",
        _DIALECT.create_schema_sql(database, schema) + ";",
        _DIALECT.create_stage_sql(stage) + ";",
        "",
        "-- STEP 2 (after the upload)",
        *_load_statements(moved, stage),
        "-- STEP 3: row counts",
        "SELECT table_name, row_count",
        f'FROM "{database}".INFORMATION_SCHEMA.TABLES',
        f"WHERE table_schema = '{schema.upper()}'",
        "ORDER BY 1;",
    ]
    return "\n".join(out) + "\n"


def vg_views_script(
    commercial: Sequence[TableSpec],
    supply: Sequence[TableSpec],
    database: str,
    schema: str = SUPPLY_SCHEMA,
    excluded: Collection[str] = DECOY_TABLES,
) -> str:
    """One ``VG`` schema of views, so a single Aura data source sees every table."""
    sources = [
        (t.schema.upper(), t.name.upper())
        for t in commercial
        if t.schema.upper() not in SKIPPED_SCHEMAS and t.name.upper() not in excluded
    ]
    sources += [(schema.upper(), t.name.upper()) for t in supply]
    names = [name for _, name in sources]
    clashes = sorted({n for n in names if names.count(n) > 1})
    if clashes:
        raise LoadError(f"VG view names used by more than one table: {clashes}")
    out = [
        "-- Run in a Snowsight SQL worksheet. Role: ACCOUNTADMIN.",
        "-- One schema of views for a Neo4j Aura Virtual Graph data source.",
        f"-- Skips the {', '.join(sorted(SKIPPED_SCHEMAS))} schema and backup tables.",
        f"CREATE SCHEMA IF NOT EXISTS {database}.{VIEW_SCHEMA};",
    ]
    # The SQL is written to a file for a person to review. Nothing here executes it.
    out += [
        f'CREATE OR REPLACE VIEW {database}.{VIEW_SCHEMA}."{name}" '  # noqa: S608
        f'AS SELECT * FROM {database}.{source}."{name}";'
        for source, name in sources
    ]
    out.append(
        f"SELECT TABLE_NAME FROM {database}.INFORMATION_SCHEMA.VIEWS "  # noqa: S608
        f"WHERE TABLE_SCHEMA='{VIEW_SCHEMA}' ORDER BY 1;"
    )
    return "\n".join(out) + "\n"


def upload_list(tables: Sequence[TableSpec]) -> str:
    """Each local parquet file with its expected row count, to check an upload."""
    lines = ["local file,rows"] + [f"{t.path},{t.row_count}" for t in tables]
    return "\n".join(lines) + "\n"


def write_scripts(manifest: Manifest, stage: str, out_dir: Path) -> list[Path]:
    """Write every script and upload list under ``out_dir``; return the paths."""
    database = stage.split(".", maxsplit=1)[0].upper()
    commercial = manifest.for_platform(Platform.DATABRICKS)
    supply = manifest.for_platform(Platform.FABRIC)
    files = {
        "snowflake_load.sql": commercial_load_script(commercial, stage),
        "snowflake_upload_files.csv": upload_list(commercial),
        "snowflake_supply_load.sql": supply_load_script(supply, database),
        "snowflake_supply_upload_files.csv": upload_list(supply),
        "snowflake_vg_views.sql": vg_views_script(commercial, supply, database),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, text in files.items():
        path = out_dir / name
        path.write_text(text, encoding="utf-8")
        paths.append(path)
    return paths
