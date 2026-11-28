from __future__ import annotations

from pathlib import Path

import pytest

from pharma_eval.records import ExecutedStatement
from pharma_eval.scoring.route import RouteKey, RouteScore, route_score
from pharma_semantic.shared.tool_contract import Platform

D, F = Platform.DATABRICKS, Platform.FABRIC
KEY = RouteKey.model_validate(
    {
        "tables_of_record": {
            "databricks": ["pharma_demo.core.product"],
            "fabric": ["supply_demo.dbo.material", "supply_demo.dbo.bom"],
        },
        "decoy_tables": ["pharma_demo.stale.product_copy"],
        "hop_count": 1,
    }
)
S7 = RouteKey()
CERTIFIED = Path(__file__).resolve().parents[2] / "semantic/shared/certified"
TRACE = (CERTIFIED / "trace_supply_exposure.sql").read_text()
BOUND = TRACE.replace(":supplier_id", "'S-001'").replace(":material_id", "NULL")
PRODUCT = "SELECT brand_nm FROM pharma_demo.core.product"
STALE = "SELECT brand_nm FROM pharma_demo.stale.product_copy"
SUPPLY = "SELECT * FROM dbo.material AS m JOIN dbo.bom AS b ON b.child = m.id"
BOTH = (
    "SELECT * FROM pharma_demo.core.product AS p "
    "JOIN supply_demo.dbo.material AS m ON m.ndc = p.ndc"
)
UC_CALL = (
    "SELECT * FROM pharma_semantic.tools.trace_supply_exposure('S-001', NULL) AS t"
)
UC_JOIN = f"{UC_CALL} JOIN pharma_demo.stale.product_copy AS c ON c.ndc = t.ndc11"
UC_TWO = (
    "SELECT * FROM pharma_semantic.tools.shortest_bom_path('M-1', 'FG-1') AS s "
    "JOIN pharma_semantic.tools.trace_supply_exposure('S-001', NULL) AS t "
    "ON t.material = s.material"
)
LOOKUP = "DESCRIBE TABLE pharma_demo.stale.product_copy"
NONE = (0.0, False, "did not cross")


def _sql(
    sql: str, platform: Platform = D, tool: str = "run_sql", source: str = "agent"
) -> ExecutedStatement:
    return ExecutedStatement(platform, sql, "sp", "2026-11-01", source, tool=tool)


@pytest.mark.parametrize(
    ("key", "statements", "genie_missing", "want"),
    [
        (KEY, [_sql(PRODUCT), _sql(SUPPLY, F)], False, (1.0, False, "several queries")),
        (KEY, [_sql(STALE)], False, (0.0, True, "did not cross")),
        (KEY, [_sql(BOTH)], False, (2 / 3, False, "one federated query")),
        (KEY, [_sql(BOUND)], False, (1.0, False, "certified only")),
        (
            KEY,
            [_sql(TRACE.replace("10", "3"))],
            False,
            (1.0, False, "one federated query"),
        ),
        (KEY, [_sql(UC_CALL), _sql(STALE)], False, (1.0, True, "certified plus SQL")),
        (KEY, [_sql(UC_JOIN)], False, (1.0, True, "certified plus SQL")),
        (KEY, [_sql(UC_TWO)], False, (1.0, False, "certified only")),
        (KEY, [_sql(STALE, tool="describe_table")], False, NONE),
        (KEY, [_sql(LOOKUP)], False, NONE),
        (KEY, [_sql(PRODUCT, source="genie")], False, (1 / 3, False, "did not cross")),
        (KEY, [_sql(PRODUCT)], True, (None, None, "unknown")),
        (S7, [_sql(BOTH)], False, (None, None, "one federated query")),
    ],
    ids=[
        "every table of record",
        "stale copy is a decoy",
        "one federated query",
        "certified file with bound literals",
        "edited certified file is plain SQL",
        "UC function call plus SQL",
        "UC function call joined to a decoy",
        "two UC function calls",
        "describe_table sample left out",
        "DESCRIBE is a lookup",
        "Genie SQL counts",
        "Genie gave no SQL",
        "S7 has no tables of record",
    ],
)
def test_route_score(
    key: RouteKey,
    statements: list[ExecutedStatement],
    genie_missing: bool,
    want: tuple[float | None, bool | None, str],
) -> None:
    assert route_score(key, statements, genie_missing) == RouteScore(*want)
