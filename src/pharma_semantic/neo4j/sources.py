"""Row sources for the instance-level loads: the supply network copy and the
commercial reference tables.

``ParquetSource`` reads the generator's parquet files at the manifest paths.
``MemorySource`` serves rows from a dict for tests. Values come back as plain
Python: decimals become floats so the driver can send them.
"""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

import pyarrow.parquet as pq

from pharma_semantic.shared.manifest import Catalog, Manifest

SourceRow = dict[str, Any]


class SourceError(LookupError):
    """A source table is unknown to the manifest or its file is missing."""


class TableSource(Protocol):
    def rows(self, table: str) -> list[SourceRow]:
        """Every row of a table, by its fully qualified C1 name."""
        ...


def _plain(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


class ParquetSource:
    def __init__(self, manifest: Manifest, data_dir: Path) -> None:
        self._catalog = Catalog(manifest)
        self._data_dir = data_dir

    def rows(self, table: str) -> list[SourceRow]:
        entry = self._catalog.table(table)
        if entry is None:
            raise SourceError(f"{table} is not in the manifest")
        path = self._data_dir / entry.path
        if not path.is_file():
            raise SourceError(f"{table}: parquet file {path} does not exist")
        return [
            {k: _plain(v) for k, v in row.items()}
            for row in pq.read_table(path).to_pylist()
        ]


class MemorySource:
    """Rows held in memory. An unknown table has no rows."""

    def __init__(self, tables: Mapping[str, list[SourceRow]]) -> None:
        self._tables = {name: [dict(r) for r in rows] for name, rows in tables.items()}

    def rows(self, table: str) -> list[SourceRow]:
        return [
            {k: _plain(v) for k, v in r.items()} for r in self._tables.get(table, [])
        ]
