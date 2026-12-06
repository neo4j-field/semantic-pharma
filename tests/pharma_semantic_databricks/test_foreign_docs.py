"""Docs for foreign catalog tables, which Unity Catalog will not comment.

The Fabric tables reach Databricks through a read-only OneLake foreign catalog.
COMMENT ON fails there with PERMISSION_DENIED, while SET TAG works. Their docs go
to ref.table_docs, which uc_describe reads through an owner-rights function, and
to the Genie space as table and column descriptions.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any

import pytest

from pharma_eval.agent.sql_guard import check_read_only
from pharma_semantic.databricks import functions, reference_load, tools, uc_metadata
from pharma_semantic.databricks.common import (
    TABLE_DOCS,
    TABLE_DOCS_FUNCTION,
    CompileError,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.reference_load import sql_literal
from pharma_semantic.shared.manifest import TableEntry
from pharma_semantic.shared.tool_contract import Platform, ToolResult

FACT_COLUMNS = ["section", "name", "data_type", "comment", "value"]
DOC_COLUMNS = ["name", "comment"]


@dataclass
class Rows:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


@dataclass
class Principal:
    name: str = "sp-supply-planner"


@dataclass
class Ctx:
    principal: Principal = field(default_factory=Principal)


class FakeError(Exception):
    pass


@dataclass
class FakeExecutor:
    """Returns fixed fact rows, or fixed doc rows for a ``table_docs`` call, and
    records the SQL it was given. ``docs_fail`` is raised by a docs call."""

    result: Rows
    docs: Rows = field(default_factory=lambda: Rows(DOC_COLUMNS, []))
    docs_fail: str | None = None
    calls: list[str] = field(default_factory=list)

    def execute(
        self,
        sql: str,
        principal: Any,
        max_rows: int,
        timeout_s: int,
        *,
        parameters: Mapping[str, object] | None = None,
    ) -> Rows:
        self.calls.append(sql)
        if TABLE_DOCS_FUNCTION not in sql:
            return self.result
        if self.docs_fail is not None:
            raise FakeError(self.docs_fail)
        return self.docs


def _foreign(ctx: BuildContext) -> list[TableEntry]:
    return [t for t in ctx.ratified_tables() if ctx.is_foreign(t)]


def _docs(ctx: BuildContext) -> dict[str, uc_metadata.TableDoc]:
    _, docs = uc_metadata.comment_statements(ctx)
    return {d.uc_name: d for d in docs}


def test_foreign_tables_come_from_the_platform_spec(ctx: BuildContext) -> None:
    for entry in ctx.tables():
        assert ctx.is_foreign(entry) is (entry.platform is Platform.FABRIC)
    assert _foreign(ctx)


def test_uc_describe_knows_the_foreign_catalogs_of_the_platform_specs(
    ctx: BuildContext,
) -> None:
    expected = {
        p.federated_namespace.split(".", 1)[0].lower()
        for p in ctx.kb.platforms
        if p.federated_namespace is not None
    }
    assert expected == tools.FOREIGN_CATALOGS
    for entry in ctx.tables():
        assert tools.is_foreign_object(uc_table(entry.fq_name)) is ctx.is_foreign(entry)


def test_a_platform_without_a_federated_namespace_is_not_foreign(
    ctx: BuildContext,
) -> None:
    platforms = tuple(replace(p, federated_namespace=None) for p in ctx.kb.platforms)
    local = replace(ctx, kb=replace(ctx.kb, platforms=platforms))
    assert not any(local.is_foreign(t) for t in local.tables())
    statements, _ = uc_metadata.comment_statements(local)
    assert any("supply_demo.dbo." in s.sql for s in statements)


def test_a_platform_missing_from_the_specs_is_an_error(ctx: BuildContext) -> None:
    local = replace(ctx, kb=replace(ctx.kb, platforms=()))
    with pytest.raises(CompileError, match=r"platforms\.yaml"):
        local.is_foreign(ctx.tables()[0])


def test_no_comment_on_targets_a_foreign_table(
    ctx: BuildContext, plan: dict[str, Any]
) -> None:
    foreign = {uc_table(t.fq_name) for t in _foreign(ctx)}
    target = re.compile(
        r"COMMENT ON (?:TABLE|COLUMN) ([A-Za-z0-9_]+\.[A-Za-z0-9_]+\.\w+)"
    )
    commented = {
        m.group(1)
        for step in plan["steps"]
        if step["kind"] == "sql"
        for m in target.finditer(step["sql"])
    }
    assert commented
    assert not commented & foreign


def test_foreign_tables_keep_their_tags(
    ctx: BuildContext, plan: dict[str, Any]
) -> None:
    tagged = {
        m.group(1)
        for step in plan["steps"]
        if step["kind"] == "sql"
        for m in re.finditer(r"SET TAG ON TABLE (\S+)", step["sql"])
    }
    certified = set(uc_metadata.certification(ctx))
    foreign = {uc_table(t.fq_name) for t in _foreign(ctx)} & certified
    assert foreign
    assert foreign <= tagged


def test_managed_tables_keep_their_comments(ctx: BuildContext) -> None:
    statements, _ = uc_metadata.comment_statements(ctx)
    for entry in ctx.ratified_tables():
        if ctx.is_foreign(entry):
            continue
        doc = _docs(ctx)[uc_table(entry.fq_name)]
        if doc.comment:
            assert any(
                s.sql.startswith(f"COMMENT ON TABLE {doc.uc_name} IS")
                for s in statements
            )


def test_table_docs_cover_every_foreign_table_and_documented_column(
    ctx: BuildContext,
) -> None:
    rows = {(r[0], r[1]): r[2] for r in uc_metadata.doc_rows(ctx)}
    docs = _docs(ctx)
    columns = 0
    for entry in _foreign(ctx):
        doc = docs[uc_table(entry.fq_name)]
        assert doc.comment
        assert rows[(doc.uc_name, None)] == doc.comment
        for col, text in doc.columns.items():
            assert rows[(doc.uc_name, col.lower())] == text
            columns += 1
    assert columns


def test_table_docs_are_loaded_in_reference_load(ctx: BuildContext) -> None:
    loads = reference_load.load_statements(ctx)
    create = [
        s for s in loads if s.sql.startswith(f"CREATE OR REPLACE TABLE {TABLE_DOCS} ")
    ]
    insert = [s for s in loads if s.sql.startswith(f"INSERT INTO {TABLE_DOCS} ")]
    assert len(create) == len(insert) == 1
    assert {s.section for s in create + insert} == {"reference_load"}
    for row in uc_metadata.doc_rows(ctx):
        values = "(" + ", ".join(sql_literal(v) for v in row) + ")"
        assert values in insert[0].sql


def test_docs_function_reads_the_table_docs_as_its_owner(all_sql: str) -> None:
    fn = functions.docs_function()
    assert fn.fq_name == TABLE_DOCS_FUNCTION
    assert f"FROM {TABLE_DOCS} AS d" in fn.body
    assert fn.create_sql() in all_sql


def test_roles_get_no_select_on_the_table_docs(space: dict[str, Any]) -> None:
    # pharma-infra databricks grants gives SELECT on the pharma_semantic tables
    # that the Genie space lists.
    # The docs stay behind the function, which runs with its owner's rights.
    assert TABLE_DOCS not in {t["identifier"] for t in space["data_sources"]["tables"]}


def _foreign_facts(
    ctx: BuildContext, entry: TableEntry, comments: bool
) -> list[list[Any]]:
    """Fact rows for ``entry``: UC comments only when ``comments`` is set."""
    doc = _docs(ctx)[uc_table(entry.fq_name)]
    rows: list[list[Any]] = [
        [
            "object",
            entry.name.lower(),
            "FOREIGN",
            doc.comment if comments else None,
            None,
        ]
    ]
    for c in entry.columns:
        text = doc.columns.get(c.name) if comments else None
        rows.append(["column", c.name.lower(), "string", text, "YES"])
    rows.append(["table_tag", "system.certification_status", None, None, "certified"])
    return rows


def _doc_rows(ctx: BuildContext, entry: TableEntry) -> list[list[Any]]:
    uc_name = uc_table(entry.fq_name)
    return [
        [name, text]
        for table, name, text in uc_metadata.doc_rows(ctx)
        if table == uc_name
    ]


def _describe(
    rows: list[list[Any]],
    obj: str,
    docs: list[list[Any]] | None = None,
    docs_fail: str | None = None,
) -> tuple[ToolResult, FakeExecutor]:
    executor = FakeExecutor(
        Rows(FACT_COLUMNS, rows), Rows(DOC_COLUMNS, docs or []), docs_fail
    )
    tool = tools.DatabricksTools(executor, (FakeError,))
    out = tool.uc_describe({"object": obj}, Ctx())
    assert out.error is None
    return out, executor


def test_uc_describe_returns_the_docs_of_a_foreign_table(ctx: BuildContext) -> None:
    entry = _foreign(ctx)[0]
    obj = uc_table(entry.fq_name)
    facts = _foreign_facts(ctx, entry, comments=False)
    from_docs, executor = _describe(facts, obj, _doc_rows(ctx, entry))
    commented, _ = _describe(_foreign_facts(ctx, entry, comments=True), obj)
    facts_sql, docs_sql = executor.calls
    assert TABLE_DOCS_FUNCTION not in facts_sql
    assert f"FROM {TABLE_DOCS_FUNCTION}('{obj}')" in docs_sql
    for sql in executor.calls:
        check_read_only(sql)
    assert [s.sql for s in from_docs.meta.sql] == executor.calls
    assert from_docs.meta.rows_returned == len(facts) + len(_doc_rows(ctx, entry))
    assert from_docs.result["comment"]
    assert any(c["comment"] for c in from_docs.result["columns"])
    assert from_docs.result == commented.result


def test_uc_describe_of_a_managed_table_never_reads_the_docs() -> None:
    rows: list[list[Any]] = [
        ["object", "account", "MANAGED", None, None],
        ["column", "acct_id", "string", None, "NO"],
    ]
    out, executor = _describe(rows, "pharma_demo.core.account", [[None, "Doc comment"]])
    [sql] = executor.calls
    assert TABLE_DOCS_FUNCTION not in sql
    assert len(out.meta.sql) == 1
    assert out.result["comment"] is None
    assert "docs_unavailable" not in out.result


def test_uc_describe_prefers_the_uc_comment() -> None:
    rows: list[list[Any]] = [
        ["object", "bom", "FOREIGN", "UC comment", None],
        ["column", "material_id", "string", "UC column comment", "NO"],
        ["column", "state", "string", None, "YES"],
    ]
    docs: list[list[Any]] = [
        [None, "Doc comment"],
        ["material_id", "Doc column comment"],
        ["state", "Doc state comment"],
    ]
    out, _ = _describe(rows, "supply_demo.dbo.bom", docs)
    result = out.result
    assert result["comment"] == "UC comment"
    assert [c["comment"] for c in result["columns"]] == [
        "UC column comment",
        "Doc state comment",
    ]
    assert set(result) == {
        "object",
        "type",
        "comment",
        "tags",
        "columns",
        "constraints",
        "definition",
        "parameters",
        "found",
        "truncated",
    }


def test_uc_describe_finds_a_foreign_table_known_only_from_its_docs() -> None:
    out, _ = _describe([], "supply_demo.dbo.bom", [[None, "Doc comment"]])
    assert out.result["found"] is True
    assert out.result["comment"] == "Doc comment"
    assert out.result["columns"] == []


def test_uc_describe_reports_a_foreign_object_with_no_facts_or_docs() -> None:
    out, _ = _describe([], "supply_demo.dbo.nothing")
    assert out.result["found"] is False
    assert out.result["comment"] is None


def test_uc_describe_keeps_the_facts_when_the_docs_function_is_missing(
    ctx: BuildContext,
) -> None:
    entry = _foreign(ctx)[0]
    obj = uc_table(entry.fq_name)
    facts = _foreign_facts(ctx, entry, comments=False)
    missing = f"UNRESOLVED_ROUTINE: {TABLE_DOCS_FUNCTION} cannot be found"
    out, executor = _describe(facts, obj, docs_fail=missing)
    assert len(executor.calls) == 2
    assert out.result["found"] is True
    assert out.result["docs_unavailable"] == missing
    assert out.result["comment"] is None
    assert len(out.result["columns"]) == len(entry.columns)
    ok, failed = out.meta.sql
    assert ok.error is None and ok.rows_returned == len(facts)
    assert failed.error == missing
    assert out.meta.rows_returned == len(facts)


def test_uc_describe_leaves_function_comments_alone() -> None:
    rows: list[list[Any]] = [["function", "check_policy", "TABLE", "", "SELECT 1"]]
    out, executor = _describe(
        rows, "pharma_semantic.tools.check_policy", [[None, "Doc comment"]]
    )
    assert len(executor.calls) == 1
    assert out.result["type"] == "FUNCTION"
    assert out.result["comment"] == ""
    result = tools.describe_result(
        "supply_demo.dbo.fn", FACT_COLUMNS, rows, DOC_COLUMNS, [[None, "Doc comment"]]
    )
    assert result["comment"] == ""


def test_genie_space_carries_the_table_and_column_descriptions(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    tables = {t["identifier"]: t for t in space["data_sources"]["tables"]}
    docs = _docs(ctx)
    entries = {uc_table(t.fq_name): t for t in ctx.tables()}
    foreign = {uc_table(t.fq_name) for t in _foreign(ctx)}
    assert foreign & set(tables)
    for name, source in tables.items():
        if name not in docs:
            continue
        doc = docs[name]
        assert source["description"] == [doc.comment]
        configs = {c["column_name"]: c for c in source["column_configs"]}
        for col, text in doc.columns.items():
            uc_col = col.lower() if name in foreign else col
            assert configs[uc_col]["description"] == [text], f"{name}.{uc_col}"
        assert set(configs) <= {
            (c.name.lower() if name in foreign else c.name)
            for c in entries[name].columns
        }
