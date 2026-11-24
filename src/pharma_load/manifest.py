"""Read the generator's ``data/manifest.json``, the C1 table contract."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_load.sqltypes import SqlType, parse_type
from pharma_semantic.shared.tool_contract import Platform


class ManifestError(ValueError):
    """The manifest is missing a field or holds a value the loaders cannot use."""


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


def _field(raw: dict[str, Any], key: str, where: str) -> Any:
    if key not in raw:
        raise ManifestError(f"{where} has no {key!r} field")
    return raw[key]


def _parse_column(raw: dict[str, Any], where: str) -> ColumnSpec:
    name = _field(raw, "name", where)
    try:
        sql_type = parse_type(_field(raw, "type", f"{where} column {name}"))
    except ValueError as err:
        raise ManifestError(f"{where} column {name}: {err}") from err
    return ColumnSpec(name=name, type=sql_type, comment=raw.get("comment") or "")


def _parse_table(raw: dict[str, Any], root: Path) -> TableSpec:
    where = f"table {raw.get('namespace')}.{raw.get('name')}"
    try:
        platform = Platform(_field(raw, "platform", where))
    except ValueError as err:
        raise ManifestError(f"{where}: {err}") from err
    namespace = _field(raw, "namespace", where)
    if len(namespace.split(".")) != 2:
        raise ManifestError(f"{where}: namespace must be <catalog>.<schema>")
    rel_path = _field(raw, "path", where)
    columns = tuple(_parse_column(col, where) for col in _field(raw, "columns", where))
    if not columns:
        raise ManifestError(f"{where} has no columns")
    return TableSpec(
        platform=platform,
        namespace=namespace,
        name=_field(raw, "name", where),
        rel_path=rel_path,
        path=root / rel_path,
        row_count=int(_field(raw, "row_count", where)),
        content_hash=raw.get("content_hash", ""),
        comment=raw.get("comment") or "",
        columns=columns,
    )


def load_manifest(path: Path) -> Manifest:
    """Load a manifest. Table paths resolve against the manifest's folder."""
    try:
        raw = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError) as err:
        raise ManifestError(f"cannot read manifest {path}: {err}") from err
    root = path.parent.resolve()
    tables = tuple(
        _parse_table(table, root) for table in _field(raw, "tables", "manifest")
    )
    names = [table.qualified_name.lower() for table in tables]
    if duplicates := sorted({name for name in names if names.count(name) > 1}):
        raise ManifestError(f"duplicate tables in manifest: {duplicates}")
    knowledge = tuple(
        KnowledgeSpec(
            name=_field(item, "name", "knowledge entry"),
            rel_path=_field(item, "path", "knowledge entry"),
            content_hash=item.get("content_hash", ""),
        )
        for item in raw.get("knowledge", [])
    )
    return Manifest(
        seed=int(_field(raw, "seed", "manifest")),
        as_of=str(_field(raw, "as_of", "manifest")),
        manifest_hash=str(_field(raw, "manifest_hash", "manifest")),
        tables=tables,
        knowledge=knowledge,
        root=root,
    )
