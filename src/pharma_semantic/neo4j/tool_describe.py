"""Arm N describe_object: one graph row in revision 3's P2 shape.

Contract pair P2 of docs/b3/tool-contract.md. Tags and constraints wait for the
shared function of revision 3.1, so those keys are empty for now.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pharma_semantic.neo4j.graph import Row

from .tool_warehouse import Input

TYPES = ("TABLE", "METRIC", "CERTIFIED_QUERY")
"""The object type for each ``rank`` the describe_object statement returns."""
FACTS = ("allowed_values", "unit", "status")
"""Lane A's column facts, each given only when the shared knowledge declares it."""


def _column(col: Row) -> dict[str, Any]:
    return {
        "name": col["name"],
        "type": col["data_type"],
        "nullable": "NO" if col["not_null"] else "YES",
        "comment": col["description"] or col["comment"],
        "tags": {},
    } | {k: col[k] for k in FACTS if col[k]}


def object_description(
    obj: str, row: Row | None, inputs: Sequence[Input] = ()
) -> dict[str, Any]:
    """The description of ``row``, the first match for ``obj``, or a result
    with ``found`` false when nothing matched. ``inputs`` are a certified
    query's inputs in the shared input schema."""
    out: dict[str, Any] = {
        "object": obj,
        "type": None,
        "comment": None,
        "warehouse_comment": None,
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
    comment = row["description"] or row["comment"]
    frozen = row["warehouse_comment"]
    return out | {
        "object": row["name"],
        "type": TYPES[row["rank"]],
        "comment": comment,
        "warehouse_comment": frozen if frozen != comment else None,
        "columns": [_column(c) for c in row["columns"]],
        "definition": row["definition"],
        "parameters": [
            {"name": i.name, "type": i.type, "required": i.required} for i in inputs
        ],
    }
