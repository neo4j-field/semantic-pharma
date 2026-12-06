"""Arm N describe_object: one graph row in the keys of arm D's describe result.

Contract pair P2 of docs/b3/tool-contract.md. The graph holds no tags or
constraints, so those keys are always empty.
"""

from __future__ import annotations

from typing import Any

from pharma_semantic.neo4j.graph import Row

TYPES = ("TABLE", "METRIC", "CERTIFIED_QUERY")
"""The object type for each ``rank`` the describe_object statement returns."""


def _column(col: Row) -> dict[str, Any]:
    return {
        "name": col["name"],
        "type": col["data_type"],
        "nullable": "NO" if col["not_null"] else "YES",
        "comment": col["description"] or col["comment"],
        "tags": {},
    }


def object_description(obj: str, row: Row | None) -> dict[str, Any]:
    """The description of ``row``, the first match for ``obj``, or a result
    with ``found`` false when nothing matched."""
    out: dict[str, Any] = {
        "object": obj,
        "type": None,
        "comment": None,
        "tags": {},
        "columns": [],
        "constraints": [],
        "definition": None,
        "parameters": [],
        "found": row is not None,
        "truncated": False,
    }
    if row is None:
        return out
    return out | {
        "object": row["name"],
        "type": TYPES[row["rank"]],
        "comment": row["description"] or row["comment"],
        "columns": [_column(c) for c in row["columns"]],
        "definition": row["definition"],
        "parameters": [{"name": name} for name in row["inputs"]],
    }
