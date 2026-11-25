"""Read the generator's ``data/manifest.json``, the C1 table contract.

Parsing is shared with the semantic layers through
:func:`pharma_semantic.shared.manifest.parse_manifest`. This module adds what the
loaders need on top: parsed SQL types, file paths resolved against the manifest's
folder and the checks a load depends on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from pharma_load.sqltypes import SqlType, parse_type
from pharma_semantic.shared.manifest import (
    ColumnEntry,
    TableEntry,
    parse_manifest,
)
from pharma_semantic.shared.manifest import (
    ManifestError as ManifestError,
)
from pharma_semantic.shared.tool_contract import Platform
from pharma_settings.resources import ResourceNames


@dataclass(frozen=True)
class ColumnSpec:
    name: str
    type: SqlType
    comment: str


@dataclass(frozen=True)
class TableSpec:
    platform: Platform
    namespace: str
    name: str
    rel_path: str
    path: Path
    row_count: int
    content_hash: str
    comment: str
    columns: tuple[ColumnSpec, ...]

    @property
    def catalog(self) -> str:
        return self.namespace.split(".")[0]

    @property
    def schema(self) -> str:
        return self.namespace.split(".")[1]

    @property
    def qualified_name(self) -> str:
        return f"{self.namespace}.{self.name}"


@dataclass(frozen=True)
class KnowledgeSpec:
    name: str
    rel_path: str
    content_hash: str


@dataclass(frozen=True)
class Manifest:
    seed: int
    as_of: str
    manifest_hash: str
    tables: tuple[TableSpec, ...]
    knowledge: tuple[KnowledgeSpec, ...]
    root: Path

    def for_platform(self, platform: Platform) -> list[TableSpec]:
        return [table for table in self.tables if table.platform is platform]


def _column_spec(column: ColumnEntry, where: str) -> ColumnSpec:
    try:
        sql_type = parse_type(column.type)
    except ValueError as err:
        raise ManifestError(f"{where} column {column.name}: {err}") from err
    return ColumnSpec(name=column.name, type=sql_type, comment=column.comment)


def _table_spec(entry: TableEntry, root: Path, resources: ResourceNames) -> TableSpec:
    where = f"table {entry.fq_name}"
    if len(entry.namespace.split(".")) != 2:
        raise ManifestError(f"{where}: namespace must be <catalog>.<schema>")
    columns = tuple(_column_spec(column, where) for column in entry.columns)
    if not columns:
        raise ManifestError(f"{where} has no columns")
    return TableSpec(
        platform=entry.platform,
        namespace=resources.physical(entry.namespace),
        name=entry.name,
        rel_path=entry.path,
        path=root / entry.path,
        row_count=entry.row_count,
        content_hash=entry.content_hash,
        comment=entry.comment,
        columns=columns,
    )


def load_manifest(path: Path, *, resources: ResourceNames | None = None) -> Manifest:
    """Load a manifest. Table paths resolve against the manifest's folder."""
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as err:
        raise ManifestError(f"cannot read manifest {path}: {err}") from err
    parsed = parse_manifest(raw, require_hashes=False)
    root = path.parent.resolve()
    targets = resources or ResourceNames.from_env()
    tables = tuple(_table_spec(table, root, targets) for table in parsed.tables)
    names = [table.qualified_name.lower() for table in tables]
    if duplicates := sorted({name for name in names if names.count(name) > 1}):
        raise ManifestError(f"duplicate tables in manifest: {duplicates}")
    knowledge = tuple(
        KnowledgeSpec(item.name, item.path, item.content_hash)
        for item in parsed.knowledge
    )
    return Manifest(
        seed=parsed.seed,
        as_of=str(parsed.as_of),
        manifest_hash=str(parsed.manifest_hash),
        tables=tables,
        knowledge=knowledge,
        root=root,
    )
