"""Names, SQL quoting and the plan types shared by every compiler in this package."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Any

from pharma_semantic.shared.errors import ConfigError
from pharma_semantic.shared.manifest import DATABRICKS_PREFIX, FABRIC_NAMESPACE
from pharma_semantic.shared.tags_constraints import (
    CERTIFICATION_TAG as CERTIFICATION_TAG,
)
from pharma_semantic.shared.tags_constraints import CERTIFIED as CERTIFIED
from pharma_semantic.shared.tags_constraints import DEPRECATED as DEPRECATED
from pharma_settings.resources import DEFAULT_NAMES

LAYER_CATALOG = DEFAULT_NAMES.semantic_catalog
METRICS_SCHEMA = f"{LAYER_CATALOG}.metrics"
REF_SCHEMA = f"{LAYER_CATALOG}.ref"
TOOLS_SCHEMA = f"{LAYER_CATALOG}.tools"
MEMORY_SCHEMA = f"{LAYER_CATALOG}.memory"
TABLE_DOCS = f"{REF_SCHEMA}.table_docs"
"""Table and column docs for every ratified table, foreign tables included."""
TABLE_DOCS_FUNCTION = f"{TOOLS_SCHEMA}.table_docs"
"""Reads ``TABLE_DOCS`` with the owner's rights. ``uc_describe`` calls it."""
JOIN_PATHS_FUNCTION = f"{TOOLS_SCHEMA}.join_paths"
"""The approved join paths, one row per step. ``uc_join_path`` reads it."""
LAYER_SCHEMAS: dict[str, str] = {
    METRICS_SCHEMA: "Metric views compiled from the shared semantic model.",
    REF_SCHEMA: "Reference sets, policies and table status from the shared knowledge.",
    TOOLS_SCHEMA: "UC SQL functions for the certified supply queries, reference "
    "sets and policy checks, plus governance functions and the table docs lookup.",
    MEMORY_SCHEMA: "Decision memory seeded from the shared knowledge.",
}


class CompileError(ConfigError):
    """The shared knowledge cannot be compiled into the Databricks layer."""


def sql_str(value: str) -> str:
    """Quote ``value`` as a Databricks SQL string literal.

    Spark SQL joins adjacent literals, so a doubled quote does not escape. Use
    backslash escapes instead.
    """
    escaped = value.replace("\\", "\\\\").replace("'", "\\'").replace("\n", "\\n")
    return f"'{escaped}'"


def ident(name: str) -> str:
    """Quote one identifier part with backticks."""
    return "`" + name.replace("`", "``") + "`"


def uc_table(ref: str) -> str:
    """Return the Unity Catalog name for a knowledge table reference.

    Databricks tables keep their name. Fabric tables map to the federated
    ``supply_demo.dbo.<table>`` name in lower case.
    """
    if ref.startswith(f"{FABRIC_NAMESPACE}."):
        return ref.lower()
    if ref.startswith(f"{DATABRICKS_PREFIX}."):
        return ref
    raise CompileError(f"not a contract table reference: {ref}")


def uc_column(ref: str) -> tuple[str, str]:
    """Split a column reference into its UC table name and column name."""
    table, _, column = ref.rpartition(".")
    uc = uc_table(table)
    return uc, column.lower() if uc != table else column


def is_delta(uc_name: str) -> bool:
    """Delta tables live in ``pharma_demo``. Federated tables are foreign tables."""
    return uc_name.startswith(f"{DATABRICKS_PREFIX}.")


def hex_id(*parts: str) -> str:
    """A stable 32-character hex id for a Genie or plan entry."""
    data = "\x1f".join(parts).encode("utf-8")
    return hashlib.md5(data, usedforsecurity=False).hexdigest()


def scoped_metadata_id(
    name: str, semantic_catalog: str, *, separator: str = "-"
) -> str:
    """Scope a Domain, Page or governed tag identity to a renamed catalog."""
    if semantic_catalog == LAYER_CATALOG:
        return name
    suffix = hex_id(semantic_catalog, name)
    # Domain IDs and Page names must fit in one RFC 1034 label.
    prefix = name[: 63 - len(separator) - len(suffix)].rstrip(separator)
    return f"{prefix}{separator}{suffix}"


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")


@dataclass(frozen=True)
class Statement:
    """One SQL statement in the deploy plan, without a trailing semicolon."""

    section: str
    sql: str


@dataclass(frozen=True)
class ApiCall:
    """One REST call in the deploy plan. Values in ``{{...}}`` resolve at deploy."""

    section: str
    method: str
    path: str
    body: dict[str, Any] = field(default_factory=dict)
    update_method: str | None = None
    update_path: str | None = None
    """Where the same body goes when the object already exists, so a re-run updates
    it instead of creating a duplicate."""


def render_sql_file(header: str, statements: list[Statement]) -> str:
    lines = [f"-- {line}" if line else "--" for line in header.strip().splitlines()]
    body = "\n\n".join(f"{s.sql.rstrip()};" for s in statements)
    return "\n".join(lines) + "\n\n" + body + "\n"
