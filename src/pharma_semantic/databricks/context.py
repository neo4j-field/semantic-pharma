"""The inputs every compiler reads: knowledge, manifest and reference rows."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_semantic.databricks.common import uc_table
from pharma_semantic.shared.knowledge import (
    DEFAULT_KNOWLEDGE_DIR,
    KnowledgeBase,
    load_knowledge,
)
from pharma_semantic.shared.manifest import Catalog, Manifest, TableEntry, load_manifest
from pharma_semantic.shared.reference import (
    ReferenceImportError,
    _read_set,
    load_imported,
)


@dataclass(frozen=True)
class BuildContext:
    kb: KnowledgeBase
    manifest: Manifest
    reference: dict[str, list[dict[str, Any]]]
    """Rows of each imported reference set, keyed by set name."""

    @property
    def catalog(self) -> Catalog:
        return Catalog(self.manifest)

    @property
    def as_of(self) -> str:
        return self.manifest.as_of

    def status(self, table: str) -> str:
        entry = self.kb.status_of(table)
        return entry.status if entry else "ratified"

    def tables(self) -> list[TableEntry]:
        """Every contract table, ordered by its UC name."""
        return sorted(self.manifest.tables, key=lambda t: uc_table(t.fq_name))

    def ratified_tables(self) -> list[TableEntry]:
        return [t for t in self.tables() if self.status(t.fq_name) == "ratified"]


def _read_reference(
    kb: KnowledgeBase, manifest: Manifest, data_dir: Path | None
) -> dict[str, list[dict[str, Any]]]:
    if data_dir is None:
        rows = load_imported(kb)
    else:
        errors: list[str] = []
        loaded = {
            s.name: _read_set(s, manifest, data_dir, errors) for s in kb.imported_sets
        }
        if errors:
            raise ReferenceImportError(errors)
        rows = {name: list(r or []) for name, r in loaded.items()}
    if missing := sorted({s.name for s in kb.imported_sets} - rows.keys()):
        raise ReferenceImportError([f"{name}: no imported rows" for name in missing])
    return rows


def load_context(
    manifest_path: Path,
    knowledge_dir: Path = DEFAULT_KNOWLEDGE_DIR,
    data_dir: Path | None = None,
) -> BuildContext:
    """Load the knowledge, the manifest and the imported reference rows.

    With ``data_dir`` the rows come from the generator's ``data/knowledge/`` files,
    checked against the manifest hashes. Without it they come from the rows that
    ``pharma-knowledge import-reference`` already wrote under the knowledge dir.
    """
    kb = load_knowledge(knowledge_dir)
    manifest = load_manifest(manifest_path)
    return BuildContext(kb, manifest, _read_reference(kb, manifest, data_dir))
