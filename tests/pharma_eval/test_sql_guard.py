from __future__ import annotations

import pytest

from pharma_eval.agent.sql_guard import (
    ReadOnlyViolationError,
    check_read_only,
    strip_sql,
)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT 1",
        "with t as (select 1 as n) select n from t;",
        "SELECT 'drop table x' AS note",
        "-- delete everything\nSELECT * FROM a",
        "SHOW TABLES",
        "DESCRIBE pharma_demo.core.product",
        'SELECT "update" FROM t',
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
    ],
)
def test_writes_are_rejected(sql: str) -> None:
    with pytest.raises(ReadOnlyViolationError):
        check_read_only(sql)


def test_strip_sql_removes_literals_and_comments() -> None:
    out = strip_sql("SELECT 'PATHPT_LVL' -- pathpt_lvl\n FROM t /* x */")
    assert "pathpt" not in out.lower()
