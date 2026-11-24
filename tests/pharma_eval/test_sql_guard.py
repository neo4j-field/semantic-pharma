from __future__ import annotations

import pytest

from pharma_eval.agent.registry import ToolError
from pharma_eval.agent.sql_guard import (
    ReadOnlyViolationError,
    check_read_only,
    strip_sql,
)
from pharma_eval.scoring.auditor import table_refs


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "with t as (select 1 as n) select n from t;",
        "SELECT 'drop table x' AS note",
        "-- delete everything\nSELECT * FROM a",
        'SELECT "update" FROM t',
        "SELECT 'it''s' AS a",
        "SELECT 'it\\'s' AS a",
        "SELECT '--' AS a FROM t",
    ],
)
def test_read_only_statements_pass(sql: str) -> None:
    check_read_only(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "",
        "DROP TABLE a",
        "SELECT 1; DELETE FROM a",
        "INSERT INTO a SELECT 1",
        "SELECT * INTO new_t FROM a",
        "WITH t AS (SELECT 1) UPDATE a SET x = 1",
        "MERGE INTO a USING b ON 1=1 WHEN MATCHED THEN DELETE",
        "EXEC sp_who",
        "/* hi */ GRANT SELECT ON a TO b",
        "SHOW TABLES",
        "DESCRIBE pharma_demo.core.product",
        "DESC pharma_demo.core.product",
        "EXPLAIN SELECT 1",
    ],
)
def test_writes_are_rejected(sql: str) -> None:
    with pytest.raises(ReadOnlyViolationError):
        check_read_only(sql)


def test_strip_sql_removes_literals_and_comments() -> None:
    out = strip_sql("SELECT 'PATHPT_LVL' -- pathpt_lvl\n FROM t /* x */")
    assert "pathpt" not in out.lower()


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT '--', 1; DROP TABLE t",
        "SELECT '/*'; DROP TABLE t; SELECT '*/'",
        'SELECT "--", 1; DROP TABLE t',
        "SELECT `/*`; DROP TABLE t; SELECT `*/`",
        "SELECT [--], 1; DROP TABLE t",
        # T-SQL has no backslash escapes, so this string ends after the backslash.
        "SELECT 'a\\'; DROP TABLE t; --'",
    ],
)
def test_quoted_comment_markers_do_not_hide_statements(sql: str) -> None:
    with pytest.raises(ReadOnlyViolationError, match="exactly one statement"):
        check_read_only(sql)


@pytest.mark.parametrize("sql", ["", "   ", "'abc'", "42", ";", "-- only a comment"])
def test_non_sql_is_a_tool_error(sql: str) -> None:
    with pytest.raises(ToolError, match="empty or non-SQL statement"):
        check_read_only(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1 WAITFOR DELAY '00:01'",
        "SELECT 1 FROM t WHERE 1 = 1 DBCC FREEPROCCACHE",
        "SELECT 1 KILL 52",
        "SELECT 1 SHUTDOWN",
        "SELECT 1 RECONFIGURE",
    ],
)
def test_tsql_admin_keywords_are_rejected(sql: str) -> None:
    with pytest.raises(ReadOnlyViolationError, match="is not allowed"):
        check_read_only(sql)


def test_table_refs_ignore_comment_markers_in_strings() -> None:
    refs = table_refs("SELECT '--' AS a FROM core.ic_goal")
    assert "core.ic_goal" in [r.name for r in refs]
    refs = table_refs("SELECT '/*' AS a FROM core.ic_goal WHERE b = '*/'")
    assert "core.ic_goal" in [r.name for r in refs]
