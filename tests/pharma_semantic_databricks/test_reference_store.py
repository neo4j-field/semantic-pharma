"""Arm D's own store: a reference table for each kind of knowledge P1 serves.

Contract P1, own store. The compiled load SQL runs in DuckDB. sqlglot reads it
with Databricks' string rules, so each backslash escape means what Databricks
reads, and the SQL is never changed to suit DuckDB.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

import duckdb
import pytest
import sqlglot
from sqlglot import exp

from pharma_semantic.databricks.common import LAYER_CATALOG
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.reference_load import (
    COLUMN_DOCS,
    KNOWLEDGE_TABLES,
    load_statements,
)
from pharma_semantic.shared.knowledge import KnowledgeBase

KINDS = (
    "platforms",
    "semantic_models",
    "metric_links",
    "business_rules",
    "standards",
    "concepts",
    "concept_relationships",
    "data_products",
    "reports",
    "teams",
    "roles",
)
# ref.roles came first, for check_policy, which reads the role name as ``role``.
RENAMED = {"roles": {"name": "role"}}
ODD = "it's a \\ back\nslash"
"""An apostrophe, a backslash and a newline (acceptance rule 8)."""


def _load_sql(compiled: Path) -> list[str]:
    return [p.read_text() for p in sorted(compiled.glob("sql/50_reference_load*.sql"))]


def _duck(scripts: Iterable[str]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute(f"ATTACH ':memory:' AS {LAYER_CATALOG}")
    for schema in ("ref", "memory"):
        con.execute(f"CREATE SCHEMA {LAYER_CATALOG}.{schema}")
    for script in scripts:
        for duck in sqlglot.transpile(script, read="databricks", write="duckdb"):
            con.execute(duck)
    return con


def _sorted(rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    return sorted(rows, key=lambda r: json.dumps(r, sort_keys=True))


def _rows(con: duckdb.DuckDBPyConnection, kind: str) -> list[dict[str, Any]]:
    sql = f"SELECT * FROM {LAYER_CATALOG}.ref.{kind}"  # noqa: S608 - names from KINDS
    cur = con.execute(sql)
    names = [d[0] for d in cur.description]
    return _sorted(dict(zip(names, r, strict=True)) for r in cur.fetchall())


def _items(kb: KnowledgeBase, kind: str) -> list[dict[str, Any]]:
    rename = RENAMED.get(kind, {})
    items = (json.loads(json.dumps(asdict(i))) for i in getattr(kb, kind))
    return _sorted({rename.get(k, k): v for k, v in i.items()} for i in items)


@pytest.fixture(scope="module")
def store(compiled: Path) -> duckdb.DuckDBPyConnection:
    return _duck(_load_sql(compiled))


@pytest.mark.parametrize("kind", KINDS)
def test_each_knowledge_table_holds_every_item(
    kind: str, ctx: BuildContext, store: duckdb.DuckDBPyConnection
) -> None:
    assert _items(ctx.kb, kind), kind
    assert _rows(store, kind) == _items(ctx.kb, kind)


def test_the_load_reads_literals_with_databricks_string_rules(
    ctx: BuildContext,
) -> None:
    teams = (replace(ctx.kb.teams[0], description=ODD), *ctx.kb.teams[1:])
    kb = replace(ctx.kb, teams=teams)
    con = _duck(s.sql for s in load_statements(replace(ctx, kb=kb)))
    assert ODD in [row["description"] for row in _rows(con, "teams")]
    assert _rows(con, "teams") == _items(kb, "teams")


def test_each_knowledge_table_and_column_has_a_comment(compiled: Path) -> None:
    tables = {f"{LAYER_CATALOG}.ref.{kind}" for kind in KINDS}
    seen = set()
    for script in _load_sql(compiled):
        for tree in sqlglot.parse(script, read="databricks"):
            if not isinstance(tree, exp.Create):
                continue
            if (name := tree.this.this.sql("databricks")) not in tables:
                continue
            seen.add(name)
            assert tree.find(exp.SchemaCommentProperty), name
            cols = tree.this.expressions
            bare = [c.name for c in cols if not c.find(exp.CommentColumnConstraint)]
            assert not bare, (name, bare)
    assert seen == tables


def test_no_knowledge_table_comment_names_a_contract_rule() -> None:
    """D's agent reads these comments, so each says what the table holds and
    names no contract revision (dbx-layer-6 review NIT 3)."""
    for text in [*KNOWLEDGE_TABLES.values(), *COLUMN_DOCS.values()]:
        assert "contract" not in text.lower() and "revision" not in text, text
