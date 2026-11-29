from __future__ import annotations

from pathlib import Path

import pytest

from pharma_eval.records import ExecutedStatement
from pharma_eval.scoring.route import RouteKey, RouteScore, route_score
from pharma_semantic.shared.tool_contract import Platform

D, F = Platform.DATABRICKS, Platform.FABRIC
RECORD = {"databricks": ["pharma_demo.core.product"]}
RECORD["fabric"] = ["supply_demo.dbo.material", "supply_demo.dbo.bom"]
DECOY = ["pharma_demo.stale.product_copy"]
KEY_DOC = {"tables_of_record": RECORD, "decoy_tables": DECOY, "hop_count": 1}
KEY = RouteKey.model_validate(KEY_DOC)
S7 = RouteKey()
CERTIFIED = Path(__file__).resolve().parents[2] / "semantic/shared/certified"
TRACE = (CERTIFIED / "trace_supply_exposure.sql").read_text()
BOUND = TRACE.replace(":supplier_id", "'S-001'").replace(":material_id", "NULL")
EDITED = TRACE.replace("10", "3")
PRODUCT = "SELECT brand_nm FROM pharma_demo.core.product"
STALE = "SELECT brand_nm FROM pharma_demo.stale.product_copy"
SUPPLY = "SELECT * FROM dbo.material AS m JOIN dbo.bom AS b ON b.child = m.id"
BOTH = "SELECT * FROM pharma_demo.core.product AS p "
BOTH += "JOIN supply_demo.dbo.material AS m ON m.ndc = p.ndc"
UC_CALL = "SELECT * FROM pharma_semantic.tools.trace_supply_exposure('S-001', NULL) "
UC_CALL += "AS t"
UC_JOIN = f"{UC_CALL} JOIN pharma_demo.stale.product_copy AS c ON c.ndc = t.ndc11"
UC_TWO = "SELECT * FROM pharma_semantic.tools.shortest_bom_path('M-1', 'FG-1') AS s "
UC_TWO += "JOIN pharma_semantic.tools.trace_supply_exposure('S-001', NULL) AS t "
UC_TWO += "ON t.material = s.material"
LOOKUP = "DESCRIBE TABLE pharma_demo.stale.product_copy"
NONE = (0.0, False, "did not cross")
# The paid_rate view's source reads core.product and ref.rej_code, among others.
VIEW = "SELECT MEASURE(paid_rate) FROM pharma_semantic.metrics.paid_rate"
OWN = {"databricks": ["pharma_semantic.metrics.paid_rate", "pharma_demo.core.ic_goal"]}
OWN_KEY = {"tables_of_record": OWN, "decoy_tables": ["pharma_demo.ref.rej_code"]}
VIEW_KEY = RouteKey.model_validate(OWN_KEY)
CASES = "every table of record,stale copy is a decoy,one federated query,certified "
CASES += "file with bound literals,edited certified file is plain SQL,UC function "
CASES += "call plus SQL,UC function call joined to a decoy,two UC function calls,"
CASES += "describe_table sample left out,DESCRIBE is a lookup,Genie SQL counts,"
CASES += "Genie gave no SQL,S7 has no tables of record,metric view reaches a table "
CASES += "of record,metric view reaches a decoy and stays read"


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
        (KEY, [_sql(EDITED)], False, (1.0, False, "one federated query")),
        (KEY, [_sql(UC_CALL), _sql(STALE)], False, (1.0, True, "certified plus SQL")),
        (KEY, [_sql(UC_JOIN)], False, (1.0, True, "certified plus SQL")),
        (KEY, [_sql(UC_TWO)], False, (1.0, False, "certified only")),
        (KEY, [_sql(STALE, tool="describe_table")], False, NONE),
        (KEY, [_sql(LOOKUP)], False, NONE),
        (KEY, [_sql(PRODUCT, source="genie")], False, (1 / 3, False, "did not cross")),
        (KEY, [_sql(PRODUCT)], True, (None, None, "unknown")),
        (S7, [_sql(BOTH)], False, (None, None, "one federated query")),
        (KEY, [_sql(VIEW)], False, (1 / 3, False, "did not cross")),
        (VIEW_KEY, [_sql(VIEW)], False, (0.5, True, "did not cross")),
    ],
    ids=CASES.split(","),
)
def test_route_score(
    key: RouteKey,
    statements: list[ExecutedStatement],
    genie_missing: bool,
    want: tuple[float | None, bool | None, str],
) -> None:
    assert route_score(key, statements, genie_missing) == RouteScore(*want)
