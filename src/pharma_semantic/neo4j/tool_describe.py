"""Arm N describe_object: one graph row in revision 3's P2 shape.

Contract pair P2 of docs/b3/tool-contract.md. Tags and constraints come from the
shared ``tags_and_constraints`` (revision 3.1): tags as ``{key: value}`` on the
object and on each column, and constraints as ``{type, columns, references}``.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from pharma_semantic.neo4j.graph import Row
from pharma_semantic.shared.tags_constraints import TagsAndConstraints

from .tool_warehouse import Input

TYPES = ("TABLE", "METRIC", "CERTIFIED_QUERY")
"""The object type for each ``rank`` the describe_object statement returns."""
FACTS = ("allowed_values", "unit", "status")
"""Lane A's column facts, each given only when the shared knowledge declares it."""
NO_TAGS = TagsAndConstraints((), (), (), ())
"""A certified query's tags and constraints: it is no table or metric."""


def _column(col: Row, facts: TagsAndConstraints) -> dict[str, Any]:
    tags = {t.key: t.value for t in facts.column_tags if t.column == col["name"]}
    return {
        "name": col["name"],
        "type": col["data_type"],
        "nullable": "NO" if col["not_null"] else "YES",
        "comment": col["description"] or col["comment"],
        "tags": tags,
    } | {k: col[k] for k in FACTS if col[k]}


def constraints(facts: TagsAndConstraints) -> list[dict[str, Any]]:
    """The primary key, if any, then each foreign key in the shared order."""
    primary = {"type": "PRIMARY KEY", "columns": [*facts.primary_key]}
    keys = [primary | {"references": None}] if facts.primary_key else []
    return keys + [
        {"type": "FOREIGN KEY", "columns": [f.column], "references": f.references}
        for f in facts.foreign_keys
    ]


def object_description(
    obj: str,
    row: Row | None,
    inputs: Sequence[Input] = (),
    facts: TagsAndConstraints = NO_TAGS,
) -> dict[str, Any]:
    """The description of ``row``, the first match for ``obj``, or a result
    with ``found`` false when nothing matched. ``inputs`` are a certified
    query's inputs in the shared input schema, and ``facts`` the object's
    shared tags and constraints."""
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
        "tags": {t.key: t.value for t in facts.tags},
        "columns": [_column(c, facts) for c in row["columns"]],
        "constraints": constraints(facts),
        "definition": row["definition"],
        "parameters": [
            {"name": i.name, "type": i.type, "required": i.required} for i in inputs
        ],
    }
