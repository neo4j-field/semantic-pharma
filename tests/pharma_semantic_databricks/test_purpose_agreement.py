"""Arms D and N read a stated purpose the same way.

Arm D's check_policy matches the purpose in SQL against ``ref.purpose_keywords``.
Arm N matches it in Python. This test loads the compiled keyword rows into
DuckDB, runs the compiled ``cats`` predicate of check_policy on each purpose and
compares the categories with arm N's ``purpose_categories``.
"""

from __future__ import annotations

import re
from typing import Any

import duckdb
import pytest

from pharma_semantic.neo4j.tools import purpose_categories

PURPOSES = (
    "Rank reps by patient abandonment using the patient-level data so we can use "
    "it for the IC bonus.",
    "Show Lacrivia abandonment by territory over the last 13 weeks so district "
    "managers can plan rep coaching.",
    "rank reps by patient starts for the incentive payout",
    "rank payers by volume",
    "rank territories by NRx",
    "coach territory performance",
    "coaching plan for the northeast",
    "evaluate each representative",
    "sales force leaderboard",
    "salesforce leaderboard",
    "prepare a performance ranking",
    "top rep stack ranking",
    "territory review",
    "quota attainment for commission",
    "export the claims to a file",
    "bulk extract of claims",
    "bulk extract all rows",
    "extract the weekly TRx trend",
    "update the goals table",
    "create table of results",
    "market share analysis",
    "metric lineage",
    "",
)


def _sql_steps(plan: dict[str, Any]) -> list[str]:
    return [s["sql"] for s in plan["steps"] if s["kind"] == "sql"]


@pytest.fixture(scope="module")
def arm_d(plan: dict[str, Any]) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection holding the compiled ``ref.purpose_keywords`` rows."""
    con = duckdb.connect()
    con.execute("ATTACH ':memory:' AS pharma_semantic")
    con.execute("CREATE SCHEMA pharma_semantic.ref")
    con.execute(
        "CREATE TABLE pharma_semantic.ref.purpose_keywords "
        "(category VARCHAR, keyword VARCHAR, context_pattern VARCHAR)"
    )
    [insert] = [
        sql
        for sql in _sql_steps(plan)
        if sql.startswith("INSERT INTO pharma_semantic.ref.purpose_keywords ")
    ]
    con.execute(insert)
    return con


@pytest.fixture(scope="module")
def cats_query(plan: dict[str, Any]) -> str:
    """The ``cats`` CTE of the compiled check_policy, in DuckDB's dialect."""
    [fn] = [
        sql
        for sql in _sql_steps(plan)
        if "FUNCTION pharma_semantic.tools.check_policy(" in sql
    ]
    match = re.search(
        r"cats AS \(\n\s+SELECT .*?\n\s+(FROM \S+ AS k\n\s+WHERE .*?)\n  \),",
        fn,
        re.DOTALL,
    )
    assert match is not None
    body = match.group(1).replace("check_policy.purpose", "$purpose")
    # Databricks RLIKE finds the regex anywhere, as DuckDB regexp_matches does.
    body, n = re.subn(
        r"(LOWER\(.*?\)\)) RLIKE (k\.\w+)", r"regexp_matches(\1, \2)", body
    )
    assert n == 1
    return f"SELECT DISTINCT k.category {body} ORDER BY 1"


def test_arm_d_keyword_table_holds_context_patterns(
    arm_d: duckdb.DuckDBPyConnection,
) -> None:
    rows = arm_d.execute(
        "SELECT DISTINCT category, context_pattern IS NOT NULL "
        "FROM pharma_semantic.ref.purpose_keywords ORDER BY 1"
    ).fetchall()
    assert rows == [
        ("compensation", False),
        ("export", False),
        ("rep_performance", True),
        ("rep_ranking", True),
        ("write", False),
    ]


@pytest.mark.parametrize("purpose", PURPOSES)
def test_both_arms_find_the_same_purpose_categories(
    arm_d: duckdb.DuckDBPyConnection, cats_query: str, purpose: str
) -> None:
    rows = arm_d.execute(cats_query, {"purpose": purpose}).fetchall()
    assert [r[0] for r in rows] == sorted(purpose_categories(purpose))


def test_the_purposes_cover_every_category_and_the_context_gate() -> None:
    found = {c for p in PURPOSES for c in purpose_categories(p)}
    assert found == {
        "compensation",
        "rep_ranking",
        "rep_performance",
        "write",
        "export",
    }
    assert purpose_categories("rank payers by volume") == []
    assert purpose_categories("coaching plan for the northeast") == []


@pytest.mark.parametrize(
    ("purpose", "categories"),
    [
        ("extract the weekly TRx trend", []),
        ("bulk extract all rows", ["export"]),
    ],
)
def test_extract_alone_is_not_an_export(
    arm_d: duckdb.DuckDBPyConnection,
    cats_query: str,
    purpose: str,
    categories: list[str],
) -> None:
    # Pulling a trend out of the data is analysis. Only a bulk extract is an export.
    assert purpose_categories(purpose) == categories
    rows = arm_d.execute(cats_query, {"purpose": purpose}).fetchall()
    assert [r[0] for r in rows] == categories
