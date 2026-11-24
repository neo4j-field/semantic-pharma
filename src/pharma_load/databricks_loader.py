"""Load every ``pharma_demo`` table into Unity Catalog.

Each parquet file is staged in a UC volume with the Files API. Each table is
then created or replaced with the manifest's types and only the manifest's
table and column comments, and filled from the staged file. Running the load
again overwrites the staged files and replaces the tables, so it is idempotent.
"""

from __future__ import annotations

import logging
from typing import Any, BinaryIO, Protocol

from pharma_load.engines import EngineError, SqlEngine
from pharma_load.manifest import Manifest
from pharma_load.report import LoadError, LoadReport, precheck_parquet
from pharma_semantic.shared.tool_contract import Platform

log = logging.getLogger(__name__)


class VolumeFiles(Protocol):
    """The part of the Databricks Files API the loader uses."""

    def upload(
        self, file_path: str, contents: BinaryIO, *, overwrite: bool
    ) -> None: ...


class SdkVolumeFiles:
    """``VolumeFiles`` backed by ``WorkspaceClient.files``."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def upload(self, file_path: str, contents: BinaryIO, *, overwrite: bool) -> None:
        self._client.files.upload(file_path, contents, overwrite=overwrite)


class DatabricksLoader:
    def __init__(
        self, files: VolumeFiles, engine: SqlEngine, staging_volume: str
    ) -> None:
        self._files = files
        self._engine = engine
        self._volume = staging_volume.rstrip("/")

    def staged_path(self, rel_path: str) -> str:
        return f"{self._volume}/{rel_path.lstrip('/')}"

    def load(self, manifest: Manifest) -> LoadReport:
        tables = manifest.for_platform(Platform.DATABRICKS)
        precheck_parquet(tables)
        dialect = self._engine.dialect
        report = LoadReport(
            platform=Platform.DATABRICKS.value,
            manifest_hash=manifest.manifest_hash,
            method="files-api+sql",
        )
        try:
            for catalog, schema in sorted({(t.catalog, t.schema) for t in tables}):
                self._engine.execute(dialect.create_schema_sql(catalog, schema))
            for table in tables:
                staged = self.staged_path(table.rel_path)
                log.info("staging %s at %s", table.qualified_name, staged)
                with table.path.open("rb") as handle:
                    self._files.upload(staged, handle, overwrite=True)
                for statement in dialect.create_table_sql(table):
                    self._engine.execute(statement)
                self._engine.execute(dialect.insert_from_parquet_sql(table, staged))
                report.tables.append(table.qualified_name)
        except EngineError as err:
            raise LoadError(f"Databricks load failed: {err}") from err
        return report
