"""Contract C1: the generator's ``data/manifest.json`` and name resolution against it.

A table reference is ``<namespace>.<table>`` and a column reference adds
``.<column>``. Namespaces always have two parts: ``pharma_demo.<schema>`` for
Databricks, ``SUPPLY_DEMO.dbo`` for Fabric and ``supply_demo.dbo`` for the
federated view of the Fabric tables in Unity Catalog.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_semantic.shared.tool_contract import Platform

DATABRICKS_PREFIX = "pharma_demo"
FABRIC_NAMESPACE = "SUPPLY_DEMO.dbo"
FEDERATED_NAMESPACE = "supply_demo.dbo"


@dataclass(frozen=True)
class ColumnEntry:
    name: str
    type: str
    comment: str = ""


@dataclass(frozen=True)
class TableEntry:
    platform: Platform
    namespace: str
    name: str
    path: str
    row_count: int
    content_hash: str
    comment: str
    columns: tuple[ColumnEntry, ...]

    @property
    def fq_name(self) -> str:
        return f"{self.namespace}.{self.name}"

    @property
    def federated_name(self) -> str | None:
        if self.platform is Platform.FABRIC:
            return f"{FEDERATED_NAMESPACE}.{self.name.lower()}"
        return None

    def column(self, name: str) -> ColumnEntry | None:
        return next((c for c in self.columns if c.name == name), None)


@dataclass(frozen=True)
class KnowledgeEntry:
    name: str
    path: str
    content_hash: str


@dataclass(frozen=True)
class Manifest:
    seed: int
    as_of: str
    manifest_hash: str
    tables: tuple[TableEntry, ...]
    knowledge: tuple[KnowledgeEntry, ...]

    def knowledge_entry(self, name: str) -> KnowledgeEntry | None:
        return next((k for k in self.knowledge if k.name == name), None)


class ManifestError(ValueError):
    """The manifest file is missing a field or has a malformed entry."""


def _table(raw: dict[str, Any]) -> TableEntry:
    return TableEntry(
        platform=Platform(raw["platform"]),
        namespace=raw["namespace"],
        name=raw["name"],
        path=raw["path"],
        row_count=int(raw["row_count"]),
        content_hash=raw["content_hash"],
        comment=raw.get("comment") or "",
        columns=tuple(
            ColumnEntry(c["name"], c["type"], c.get("comment") or "")
            for c in raw["columns"]
        ),
    )


def parse_manifest(raw: dict[str, Any]) -> Manifest:
    try:
        return Manifest(
            seed=int(raw["seed"]),
            as_of=raw["as_of"],
            manifest_hash=raw["manifest_hash"],
            tables=tuple(_table(t) for t in raw["tables"]),
            knowledge=tuple(
                KnowledgeEntry(k["name"], k["path"], k["content_hash"])
                for k in raw.get("knowledge", [])
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ManifestError(f"malformed manifest: {exc!r}") from exc


def load_manifest(path: Path) -> Manifest:
    with path.open(encoding="utf-8") as handle:
        return parse_manifest(json.load(handle))


@dataclass(frozen=True)
class Resolved:
    table: TableEntry
    column: ColumnEntry | None = None


class Catalog:
    """Resolves fully qualified table and column references against a manifest.

    Databricks and Fabric references must match the manifest spelling exactly.
    Federated references (``supply_demo.dbo.<table>``) are the lower-case form of
    the Fabric names.
    """

    def __init__(self, manifest: Manifest) -> None:
        self.manifest = manifest
        self._tables = {t.fq_name: t for t in manifest.tables}
        self._federated = {
            t.federated_name: t for t in manifest.tables if t.federated_name
        }

    def table(self, ref: str) -> TableEntry | None:
        return self._tables.get(ref) or self._federated.get(ref)

    def resolve(self, ref: str) -> Resolved | None:
        """Resolve a table or column reference, or return None if it is unknown."""
        parts = ref.split(".")
        if len(parts) == 3:
            table = self.table(ref)
            return Resolved(table) if table else None
        if len(parts) != 4:
            return None
        table_ref, column_name = ".".join(parts[:3]), parts[3]
        table = self.table(table_ref)
        if table is None:
            return None
        if table_ref in self._federated:
            column = next(
                (c for c in table.columns if c.name.lower() == column_name), None
            )
        else:
            column = table.column(column_name)
        return Resolved(table, column) if column else None

    def short_names(self) -> dict[str, TableEntry]:
        """Databricks tables keyed by ``<schema>.<table>``, as prose cites them."""
        return {
            f"{t.namespace.split('.', 1)[1]}.{t.name}": t
            for t in self.manifest.tables
            if t.platform is Platform.DATABRICKS
        }
