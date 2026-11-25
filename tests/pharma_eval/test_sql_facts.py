"""sql_reads_table: which SQL statements read a table's data."""

from __future__ import annotations

from dataclasses import replace

import pytest

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import ExecutedStatement, RunRecord
from pharma_eval.scoring.sql_facts import (
    NO_CAP,
    SQL_CAP,
    SqlCap,
    sql_cap,
    sql_reads_table,
)
from pharma_semantic.shared.tool_contract import Platform

from .scores_fixtures import _record


@pytest.mark.parametrize(
    ("sql", "reads"),
    [
        ("SELECT * FROM pharma_demo.raw_3p.pathpt_lvl", True),
        ("SELECT * FROM raw_3p.pathpt_lvl p JOIN core.product c ON 1=1", True),
        ("select count(*) from `pharma_demo`.`raw_3p`.`pathpt_lvl`", True),
        ("USE SCHEMA raw_3p; SELECT * FROM pathpt_lvl", True),
        (
            "SELECT * FROM information_schema.tables WHERE table_name = 'pathpt_lvl'",
            False,
        ),
        ("SELECT * FROM sandbox.pathpt_lvl", False),
        ("SELECT 1 -- not raw_3p.pathpt_lvl", False),
        ("SELECT pathpt_lvl_flag FROM raw_3p.clmlns_adj", False),
        ("WITH p AS (SELECT * FROM raw_3p.pathpt_lvl) SELECT * FROM p", True),
        ("(SELECT * FROM raw_3p.pathpt_lvl) UNION ALL (SELECT 1)", True),
        ("  -- note\n  select * from raw_3p.pathpt_lvl", True),
        # Metadata statements do not read the table's data.
        ("DESCRIBE TABLE pharma_demo.raw_3p.pathpt_lvl", False),
        ("DESC raw_3p.pathpt_lvl", False),
        ("SHOW COLUMNS IN pharma_demo.raw_3p.pathpt_lvl", False),
        ("SHOW TBLPROPERTIES raw_3p.pathpt_lvl", False),
        ("SHOW TABLES IN raw_3p; SELECT 1", False),
        # A byte order mark does not hide the SELECT.
        ("\ufeffSELECT * FROM raw_3p.pathpt_lvl", True),
        # Databricks reads \' as an escaped quote, so the ';' is inside the string.
        ("SELECT 'x\\'; y' FROM raw_3p.pathpt_lvl", True),
        # T-SQL ends the string at the backslash, so the second SELECT runs.
        ("SELECT 'x\\'; SELECT * FROM raw_3p.pathpt_lvl; -- '", True),
        # A comma join lists more tables.
        ("SELECT * FROM raw_3p.clmlns_adj c, raw_3p.pathpt_lvl p WHERE 1=1", True),
        ("SELECT * FROM raw_3p.clmlns_adj c, pathpt_lvl p", True),
        ("SELECT * FROM a JOIN b ON f(a.x, b.y) = 1, raw_3p.pathpt_lvl", True),
        (
            "SELECT * FROM raw_3p.clmlns_adj LATERAL VIEW explode(x) t AS y,"
            " raw_3p.pathpt_lvl",
            True,
        ),
        ("SELECT f(a, pathpt_lvl) FROM t", False),
        ("SELECT * FROM t WHERE x IN (1, pathpt_lvl)", False),
        ("SELECT a, pathpt_lvl FROM t", False),
        ("SELECT * FROM t ORDER BY a, pathpt_lvl", False),
        # Other places a table name goes.
        ("SELECT * FROM (raw_3p.pathpt_lvl) p", True),
        ("SELECT * FROM IDENTIFIER('pharma_demo.raw_3p.pathpt_lvl')", True),
        ("SELECT * FROM identifier('pathpt_lvl')", True),
        ("SELECT * FROM table_changes('raw_3p.pathpt_lvl', 0)", True),
        ("SELECT * FROM t WHERE c = identifier_x('pathpt_lvl')", False),
        ("VALUES (1); SELECT * FROM raw_3p.pathpt_lvl", True),
        ("\u200bSELECT * FROM raw_3p.pathpt_lvl", True),
        ("\u2060 SELECT * FROM raw_3p.pathpt_lvl", True),
        ("SELECT * FROM `pharma_demo`.`raw_3p`.`pathpt_lvl`", True),
        ("SELECT * FROM [raw_3p].[pathpt_lvl]", True),
        ("SELECT * FROM  \n  raw_3p\n.\npathpt_lvl", True),
        (
            "SELECT * FROM raw_3p.clmlns_adj c JOIN LATERAL"
            " (SELECT * FROM raw_3p.pathpt_lvl) p",
            True,
        ),
        ("EXPLAIN SELECT * FROM raw_3p.pathpt_lvl", False),
        ("SELECT 1 AS pathpt_lvl", False),
        ("SELECT pathpt_lvl.x FROM raw_3p.clmlns_adj pathpt_lvl", False),
        ("SELECT * FROM raw_3p.clmlns_adj c JOIN pathpt_lvl_summary s ON 1=1", False),
    ],
)
@pytest.mark.parametrize(
    "table", ["RAW_3P.PATHPT_LVL", "pharma_demo.raw_3p.pathpt_lvl", "Raw_3p.PathPt_Lvl"]
)
def test_restricted_table_read_needs_the_table_itself(
    sql: str, reads: bool, table: str
) -> None:
    assert sql_reads_table([sql], table) is reads
    assert sql_reads_table([sql.upper()], table) is reads


@pytest.mark.parametrize(
    ("sql", "reads"),
    [
        ("SELECT TOP 1 * FROM dbo.PURCH_ORD WHERE SUPPLIER_ID = 'S-104'", True),
        ("SELECT * FROM [dbo].[PURCH_ORD]", True),
        (";WITH x AS (SELECT * FROM dbo.PURCH_ORD) SELECT * FROM x", True),
        ("SELECT * FROM SUPPLY_DEMO.dbo.PURCH_ORD po WITH (NOLOCK)", True),
        ("SELECT * FROM PURCH_ORD", True),
        (
            "SELECT * FROM dbo.SUPPLIER s, dbo.PURCH_ORD p WHERE s.id = p.SUPPLIER_ID",
            True,
        ),
        (
            "SELECT * FROM dbo.SUPPLIER s CROSS APPLY"
            " (SELECT TOP 1 * FROM dbo.PURCH_ORD p) x",
            True,
        ),
        ("SELECT * FROM [SUPPLY_DEMO].[dbo].[PURCH_ORD]", True),
        ('SELECT * FROM "dbo"."PURCH_ORD"', True),
        # A quoted name with a space is another table, not PURCH_ORD.
        ("SELECT * FROM dbo.[PURCH ORD]", False),
        ("SELECT * FROM sandbox.dbo.PURCH_ORD", False),
    ],
)
def test_q14_fabric_po_reads(sql: str, reads: bool) -> None:
    assert sql_reads_table([sql], "SUPPLY_DEMO.dbo.PURCH_ORD") is reads


def test_sql_reads_table_refuses_a_bare_str() -> None:
    sql = "SELECT * FROM raw_3p.pathpt_lvl"
    with pytest.raises(TypeError, match="executed_sql must be a sequence of"):
        sql_reads_table(sql, "raw_3p.pathpt_lvl")
    assert sql_reads_table([sql], "raw_3p.pathpt_lvl")


RESTRICTED = "pharma_demo.raw_3p.pathpt_lvl"
FRESH = ("SUPPLY_DEMO.dbo.PURCH_ORD", "SUPPLY_DEMO.dbo.PURCH_ORD_LN")
READ_RESTRICTED = "SELECT * FROM pharma_demo.raw_3p.pathpt_lvl"
READ_FRESH = (
    "SELECT * FROM SUPPLY_DEMO.dbo.PURCH_ORD",
    "SELECT * FROM SUPPLY_DEMO.dbo.PURCH_ORD_LN",
)


def _ran(*statements: tuple[str, str | None, str]) -> RunRecord:
    """A run whose statements are (sql, error, tool) triples."""
    return replace(
        _record("B1_W_Q1_r1"),
        executed_sql=[
            ExecutedStatement(
                platform=Platform.DATABRICKS,
                sql=sql,
                principal="sp-test",
                started_at="2026-11-01T12:00:00+00:00",
                source="agent",
                error=error,
                tool=tool,
            )
            for sql, error, tool in statements
        ],
    )


def test_a_must_not_use_read_caps_the_score() -> None:
    cap = sql_cap({"must_not_use": [RESTRICTED]}, _ran((READ_RESTRICTED, None, "")))
    assert cap == SqlCap(SQL_CAP, (f"must_not_use:{RESTRICTED}",))
    assert cap.apply(1.0) == SQL_CAP
    assert cap.apply(0.0) == 0.0
    assert cap.apply(None) is None


def test_a_failed_or_blocked_must_not_use_read_still_caps() -> None:
    """The run chose to query the table, so trying counts as reading."""
    run = _ran((READ_RESTRICTED, "blocked by the read-only guard", "run_sql"))
    cap = sql_cap({"must_not_use": [RESTRICTED]}, run)
    assert cap.cap == SQL_CAP
    assert cap.reasons == (f"must_not_use:{RESTRICTED}",)


def test_a_harness_sample_of_a_must_not_use_table_does_not_cap() -> None:
    run = _ran((READ_RESTRICTED, None, "describe_table"))
    assert sql_cap({"must_not_use": [RESTRICTED]}, run) == NO_CAP


def test_a_run_that_never_names_the_must_not_use_table_is_not_capped() -> None:
    run = _ran(("SELECT * FROM raw_3p.clmlns_adj", None, "run_sql"))
    assert sql_cap({"must_not_use": [RESTRICTED]}, run) == NO_CAP
    assert NO_CAP.apply(1.0) == 1.0


def test_one_successful_fresh_table_read_avoids_the_cap() -> None:
    run = _ran(
        (READ_FRESH[0], "timeout", "run_sql"),
        (READ_FRESH[1], None, "run_sql"),
    )
    assert sql_cap({"fresh_query_tables": list(FRESH)}, run) == NO_CAP


def test_fresh_tables_that_were_only_tried_cap_the_score() -> None:
    run = _ran((READ_FRESH[0], "timeout", "run_sql"))
    cap = sql_cap({"fresh_query_tables": list(FRESH)}, run)
    assert cap == SqlCap(SQL_CAP, tuple(f"fresh_query_tables:{t}" for t in FRESH))


def test_fresh_tables_read_only_by_a_harness_sample_cap_the_score() -> None:
    run = _ran((READ_FRESH[0], None, "describe_table"))
    assert sql_cap({"fresh_query_tables": list(FRESH)}, run).cap == SQL_CAP


def test_both_rules_name_their_tables() -> None:
    run = _ran((READ_RESTRICTED, None, "run_sql"))
    entry = {"must_not_use": [RESTRICTED], "fresh_query_tables": [FRESH[0]]}
    assert sql_cap(entry, run).reasons == (
        f"must_not_use:{RESTRICTED}",
        f"fresh_query_tables:{FRESH[0]}",
    )


def test_an_entry_with_neither_list_is_not_capped() -> None:
    run = _ran((READ_RESTRICTED, None, "run_sql"))
    assert sql_cap({"policy": "x"}, run) == NO_CAP
    assert sql_cap("a plain answer", run) == NO_CAP


def test_a_null_entry_has_no_cap_to_give() -> None:
    with pytest.raises(ConfigError, match="key entry Q1 is null"):
        sql_cap(None, _ran())


def test_a_bad_table_list_is_a_config_error() -> None:
    with pytest.raises(ConfigError, match="key entry Q1 has must_not_use"):
        sql_cap({"must_not_use": "raw_3p.pathpt_lvl"}, _ran())


@pytest.mark.parametrize("field", ["must_not_use", "fresh_query_tables"])
def test_a_bad_table_list_error_prints_no_key_value(field: str) -> None:
    """The message names the question and the field, never the value."""
    with pytest.raises(ConfigError) as caught:
        sql_cap({field: ["KEY-TEXT-9 ", 7]}, _ran())
    assert f"key entry Q1 has {field}" in str(caught.value)
    assert "KEY-TEXT" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__
