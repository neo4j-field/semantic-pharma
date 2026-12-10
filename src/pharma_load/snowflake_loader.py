"""Load every commercial table into Snowflake.

Each parquet file is put in an internal stage. Each table is then created or
replaced with the manifest's types and only the manifest's table and column
comments, and filled with ``COPY INTO`` from the staged file. Running the load
again overwrites the staged files and replaces the tables, so it is idempotent.

The manifest still files these tables under the ``databricks`` platform, so the
loader selects them by that name.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Protocol

from pharma_load.dialects import SnowflakeDialect
from pharma_load.engines import EngineError, SqlEngine
from pharma_load.manifest import Manifest
from pharma_load.report import LoadError, LoadReport, precheck_parquet
from pharma_semantic.shared.tool_contract import Platform

log = logging.getLogger(__name__)


class StageFiles(Protocol):
    """The part of a Snowflake stage the loader uses."""

    def prepare(self) -> None: ...

    def put(self, local_file: Path, staged_path: str) -> None: ...


class SqlStageFiles:
    """``StageFiles`` that runs ``PUT`` and the stage DDL on a connection."""

    def __init__(self, engine: SqlEngine, stage: str) -> None:
        self._engine = engine
        self._stage = stage
        self._dialect = SnowflakeDialect()

    def prepare(self) -> None:
        database, schema, _ = self._stage.split(".")
        self._engine.execute(self._dialect.create_database_sql(database))
        self._engine.execute(self._dialect.create_schema_sql(database, schema))
        self._engine.execute(self._dialect.create_stage_sql(self._stage))

    def put(self, local_file: Path, staged_path: str) -> None:
        self._engine.execute(self._dialect.put_sql(local_file, staged_path))


class SnowflakeLoader:
    def __init__(self, stage_files: StageFiles, engine: SqlEngine, stage: str) -> None:
        self._files = stage_files
        self._engine = engine
        self._stage = stage

    def staged_path(self, rel_path: str) -> str:
        return f"@{self._stage}/{rel_path.lstrip('/')}"

    def load(self, manifest: Manifest) -> LoadReport:
        tables = manifest.for_platform(Platform.DATABRICKS)
        precheck_parquet(tables)
        dialect = self._engine.dialect
        report = LoadReport(
            platform="snowflake",
            manifest_hash=manifest.manifest_hash,
            method="put+copy-into",
        )
        try:
            self._files.prepare()
            for catalog, schema in sorted({(t.catalog, t.schema) for t in tables}):
                self._engine.execute(dialect.create_schema_sql(catalog, schema))
            for table in tables:
                staged = self.staged_path(table.rel_path)
                log.info("staging %s at %s", table.qualified_name, staged)
                self._files.put(table.path, staged)
                for statement in dialect.create_table_sql(table):
                    self._engine.execute(statement)
                self._engine.execute(dialect.insert_from_parquet_sql(table, staged))
                report.tables.append(table.qualified_name)
        except EngineError as err:
            raise LoadError(f"Snowflake load failed: {err}") from err
        return report
