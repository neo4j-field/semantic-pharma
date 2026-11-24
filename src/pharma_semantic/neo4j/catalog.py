"""Metadata harvest: Database, Schema, Table and Column nodes for both platforms.

A ``CatalogReader`` lists the tables with their columns. ``ManifestCatalogReader``
reads them from the C1 manifest, which is what tests and the local build use.
A live reader over ``information_schema`` on Databricks and Fabric would implement
the same interface once the platforms are loaded.

Table comments follow ``contracts/tables.json``: the frozen warehouse comment when
it was recovered, otherwise the manifest comment. Status, replacement and the
curated description come from the shared knowledge.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol

from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.shared.knowledge import KnowledgeBase
from pharma_semantic.shared.manifest import Manifest, TableEntry
from pharma_semantic.shared.tool_contract import Platform

RATIFIED = "ratified"


class CatalogReader(Protocol):
    def tables(self) -> Sequence[TableEntry]: ...


class ManifestCatalogReader:
    def __init__(self, manifest: Manifest) -> None:
        self._manifest = manifest

    def tables(self) -> Sequence[TableEntry]:
        return self._manifest.tables


def table_aliases(entry: TableEntry) -> list[str]:
    """Lower-case names that ``check_policy`` resolves to this table."""
    schema = entry.namespace.split(".", 1)[1]
    names = {entry.fq_name.lower(), f"{schema}.{entry.name}".lower()}
    if entry.federated_name:
        names.add(entry.federated_name)
    if entry.platform is Platform.FABRIC:
        names.add(entry.name.lower())
    return sorted(names)


def _comment(entry: TableEntry, kb: KnowledgeBase) -> str | None:
    meta = kb.metadata_of(entry.fq_name)
    if meta is not None and meta.comment_recovered:
        return meta.comment
    return entry.comment or None


def compile_catalog(plan: LoadPlan, reader: CatalogReader, kb: KnowledgeBase) -> None:
    descriptions = {d.table: d for d in kb.table_descriptions}
    for entry in reader.tables():
        database, schema = entry.namespace.split(".", 1)
        platform = entry.platform.value
        plan.node("Database", database, {"platform": platform})
        plan.node(
            "Schema",
            entry.namespace,
            {"name": schema, "database": database, "platform": platform},
        )
        plan.rel("HAS_SCHEMA", "Database", database, "Schema", entry.namespace)

        status = kb.status_of(entry.fq_name)
        described = descriptions.get(entry.fq_name)
        meta = kb.metadata_of(entry.fq_name)
        not_null = set(meta.not_null) if meta else set()
        plan.node(
            "Table",
            entry.fq_name,
            {
                "name": entry.name,
                "platform": platform,
                "namespace": entry.namespace,
                "federatedName": entry.federated_name,
                "path": entry.path,
                "rowCount": entry.row_count,
                "contentHash": entry.content_hash,
                "comment": _comment(entry, kb),
                "description": described.description if described else None,
                "status": status.status if status else RATIFIED,
                "statusReason": status.reason if status else None,
                "aliases": table_aliases(entry),
            },
        )
        plan.rel("HAS_TABLE", "Schema", entry.namespace, "Table", entry.fq_name)
        if status is not None and status.replaced_by:
            plan.rel("REPLACED_BY", "Table", entry.fq_name, "Table", status.replaced_by)

        for ordinal, column in enumerate(entry.columns, start=1):
            fq_column = f"{entry.fq_name}.{column.name}"
            plan.node(
                "Column",
                fq_column,
                {
                    "name": column.name,
                    "table": entry.fq_name,
                    "dataType": column.type,
                    "ordinal": ordinal,
                    "comment": column.comment or None,
                    "description": (
                        described.columns.get(column.name) if described else None
                    ),
                    "notNull": column.name in not_null,
                },
            )
            plan.rel("HAS_COLUMN", "Table", entry.fq_name, "Column", fq_column)
