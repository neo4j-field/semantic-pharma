"""Import of the knowledge-only reference data from the generator's ``data/knowledge/``.

The generator writes one JSON list per imported set and lists each file in the
manifest's ``knowledge`` block with a sha256 of the file bytes. The import checks
each hash and each row against ``reference_sets.yaml``, then writes the rows to
``<knowledge>/reference/<name>.json`` with an ``index.json`` that records the
manifest hash the rows came from.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_semantic.shared.knowledge import ImportedSet, KnowledgeBase
from pharma_semantic.shared.manifest import Manifest, load_manifest

REFERENCE_SUBDIR = "reference"
INDEX_FILE = "index.json"


class ReferenceImportError(ValueError):
    """The reference data failed a hash or row check. Nothing was written."""

    def __init__(self, errors: list[str]) -> None:
        super().__init__("; ".join(errors))
        self.errors = errors


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check_rows(spec: ImportedSet, rows: Any) -> list[str]:
    """Return every problem with ``rows`` as an instance of ``spec``."""
    if not isinstance(rows, list):
        return [f"{spec.name}: expected a JSON list of objects"]
    errors: list[str] = []
    allowed, required = set(spec.fields), set(spec.required)
    seen: set[tuple[Any, ...]] = set()
    for i, row in enumerate(rows):
        where = f"{spec.name}[{i}]"
        if not isinstance(row, dict):
            errors.append(f"{where}: expected an object")
            continue
        if missing := sorted(required - row.keys()):
            errors.append(f"{where}: missing fields {missing}")
        if unknown := sorted(row.keys() - allowed):
            errors.append(f"{where}: unknown fields {unknown}")
        key = tuple(json.dumps(row.get(k), sort_keys=True) for k in spec.key)
        if all(row.get(k) is None for k in spec.key):
            errors.append(f"{where}: key {list(spec.key)} is empty")
        elif key in seen:
            errors.append(f"{where}: duplicate key {list(spec.key)} = {key}")
        seen.add(key)
    return errors


@dataclass(frozen=True)
class ImportedFile:
    name: str
    path: Path
    rows: int
    content_hash: str


def _read_set(
    spec: ImportedSet, manifest: Manifest, data_dir: Path, errors: list[str]
) -> list[Any] | None:
    entry = manifest.knowledge_entry(spec.name)
    if entry is None:
        errors.append(f"{spec.name}: no entry in the manifest knowledge block")
        return None
    path = data_dir / entry.path
    if not path.is_file():
        errors.append(f"{spec.name}: file {path} does not exist")
        return None
    if (actual := sha256_file(path)) != entry.content_hash:
        errors.append(
            f"{spec.name}: sha256 {actual} does not match manifest {entry.content_hash}"
        )
        return None
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        errors.append(f"{spec.name}: invalid JSON in {path}: {exc}")
        return None
    if problems := check_rows(spec, rows):
        errors.extend(problems)
        return None
    return list(rows)


def import_reference(kb: KnowledgeBase, data_dir: Path) -> list[ImportedFile]:
    """Check every imported set under ``data_dir`` and copy it into the knowledge dir.

    Raises ``ReferenceImportError`` with every problem found, before writing anything.
    """
    manifest = load_manifest(data_dir / "manifest.json")
    errors: list[str] = []
    loaded = {
        s.name: _read_set(s, manifest, data_dir, errors) for s in kb.imported_sets
    }
    if errors:
        raise ReferenceImportError(errors)

    out_dir = kb.root / REFERENCE_SUBDIR
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for spec in kb.imported_sets:
        rows = loaded[spec.name] or []
        path = out_dir / f"{spec.name}.json"
        path.write_text(
            json.dumps(rows, indent=2, sort_keys=True) + "\n", encoding="utf-8"
        )
        entry = manifest.knowledge_entry(spec.name)
        assert entry is not None  # checked by _read_set
        written.append(ImportedFile(spec.name, path, len(rows), entry.content_hash))
    index = {
        "manifest_hash": manifest.manifest_hash,
        "as_of": manifest.as_of,
        "sets": [
            {"name": f.name, "rows": f.rows, "content_hash": f.content_hash}
            for f in written
        ],
    }
    (out_dir / INDEX_FILE).write_text(
        json.dumps(index, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    return written


def load_imported(kb: KnowledgeBase) -> dict[str, list[Any]]:
    """Read the imported sets already written under ``<knowledge>/reference/``."""
    out_dir = kb.root / REFERENCE_SUBDIR
    return {
        s.name: json.loads((out_dir / f"{s.name}.json").read_text(encoding="utf-8"))
        for s in kb.imported_sets
        if (out_dir / f"{s.name}.json").is_file()
    }
