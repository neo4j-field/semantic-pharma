"""sql_reads_table: which SQL statements read a table's data."""

from __future__ import annotations

import pytest

from pharma_eval.scoring.sql_facts import sql_reads_table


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
