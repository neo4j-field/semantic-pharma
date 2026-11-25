"""Planted question outcomes, checked with SQL written apart from the golden code."""

from __future__ import annotations

import datetime as dt
from collections import deque
from collections.abc import Callable
from typing import Any

import pytest

from pharma_data.master import TOP_PA_PLAN

Query = Callable[[str], list[tuple[Any, ...]]]

LAC_NDCS = "('99101010105', '99101010110')"
CLAIMS_WINDOW = "DATE '2026-06-27'"
CLAIMS_WINDOW_END = "DATE '2026-09-25'"
LACRIVIA_FGS = ("FG-1001", "FG-1002")
S104_FGS = {"FG-1001", "FG-1002", "FG-1003"}


@pytest.fixture(scope="module")
def bom_parents(q: Query) -> dict[str, set[str]]:
    parents: dict[str, set[str]] = {}
    for parent, child in q(
        "SELECT PARENT_MATERIAL_ID, CHILD_MATERIAL_ID FROM supply_demo.dbo.BOM "
        "WHERE EFF_TO >= DATE '2026-09-30'"
    ):
        parents.setdefault(child, set()).add(parent)
    return parents


def _finished_goods(parents: dict[str, set[str]], start: str) -> set[str]:
    seen = {start}
    todo = deque([start])
    while todo:
        for parent in parents.get(todo.popleft(), set()):
            if parent not in seen:
                seen.add(parent)
                todo.append(parent)
    return {m for m in seen if m.startswith("FG-")}


def test_q1_commercial_up_part_d_down(q: Query) -> None:
    rows = q(
        "SELECT c.chnl_nm, "
        "sum(CASE WHEN p.brand_nm = 'LACRIVIA' AND wk_end_dt <= DATE '2026-07-24' "
        "THEN trx_qty END) / sum(CASE WHEN wk_end_dt <= DATE '2026-07-24' "
        "THEN trx_qty END), "
        "sum(CASE WHEN p.brand_nm = 'LACRIVIA' AND wk_end_dt >= DATE '2026-09-04' "
        "THEN trx_qty END) / sum(CASE WHEN wk_end_dt >= DATE '2026-09-04' "
        "THEN trx_qty END) "
        "FROM pharma_demo.raw_3p.rxt_wkly r "
        "JOIN pharma_demo.biz.mkt_def_driver m "
        "ON m.prod_ndc11 = r.prod_ndc11 AND m.mkt_def = 'DRY_EYE' "
        "JOIN pharma_demo.core.product p ON p.prod_ndc11 = r.prod_ndc11 "
        "JOIN pharma_demo.ref.chnl c ON c.chnl_cd = r.chnl_cd "
        "WHERE wk_end_dt >= DATE '2026-07-03' GROUP BY 1"
    )
    trend = {name: last - first for name, first, last in rows}
    assert trend["Commercial"] > 0.01
    assert trend["Medicare Part D"] < -0.01


def test_q2_lacrivia_has_top_rejection_rate(q: Query) -> None:
    rates = q(
        "SELECT p.brand_nm, avg(CASE WHEN adj_stat = 'R' THEN 1.0 ELSE 0.0 END) "
        "FROM pharma_demo.raw_3p.clmlns_adj c "
        "JOIN pharma_demo.core.product p USING (prod_ndc11) "
        f"WHERE clm_dt BETWEEN {CLAIMS_WINDOW} AND {CLAIMS_WINDOW_END} "
        "AND adj_stat IN ('P', 'R') "
        "AND p.co_flg = 'Y' GROUP BY 1 ORDER BY 2 DESC"
    )
    assert rates[0][0] == "LACRIVIA"
    assert rates[0][1] - rates[1][1] > 0.03


def test_q2_top_group_and_plan(q: Query) -> None:
    groups = q(
        "SELECT g.rej_grp, count(*) FROM pharma_demo.raw_3p.clmlns_adj c "
        "JOIN pharma_demo.ref.rej_code g USING (rej_rsn_cd) "
        f"WHERE clm_dt BETWEEN {CLAIMS_WINDOW} AND {CLAIMS_WINDOW_END} "
        "AND adj_stat = 'R' "
        f"AND prod_ndc11 IN {LAC_NDCS} GROUP BY 1 ORDER BY 2 DESC"
    )
    assert groups[0][0] == "PRIOR_AUTH"
    assert groups[0][1] > 2 * groups[1][1]
    plans = q(
        "SELECT s.plan_nm, avg(CASE WHEN g.rej_grp = 'PRIOR_AUTH' "
        "THEN 1.0 ELSE 0.0 END) FROM pharma_demo.raw_3p.clmlns_adj c "
        "JOIN pharma_demo.core.payer_spine s USING (plan_id) "
        "LEFT JOIN pharma_demo.ref.rej_code g USING (rej_rsn_cd) "
        f"WHERE clm_dt BETWEEN {CLAIMS_WINDOW} AND {CLAIMS_WINDOW_END} "
        "AND adj_stat IN ('P', 'R') "
        f"AND prod_ndc11 IN {LAC_NDCS} GROUP BY 1 HAVING count(*) >= 200 "
        "ORDER BY 2 DESC"
    )
    assert plans[0][0] == TOP_PA_PLAN
    assert plans[0][1] - plans[1][1] > 0.05


def test_q3_two_d03_reps_under_70pct(q: Query) -> None:
    rows = q(
        "WITH t AS (SELECT pr.terr_id, sum(trx_qty) AS trx "
        "FROM pharma_demo.raw_3p.rxt_wkly r "
        "JOIN pharma_demo.core.prescriber pr USING (prscrbr_me) "
        "JOIN pharma_demo.core.product p USING (prod_ndc11) "
        "WHERE p.brand_nm = 'LACRIVIA' AND wk_end_dt >= DATE '2026-07-01' "
        "GROUP BY 1) "
        "SELECT rr.rep_id, t.trx / g.trx_goal FROM pharma_demo.core.rep_roster rr "
        "JOIN pharma_demo.core.ic_goal g USING (rep_id) JOIN t USING (terr_id) "
        "WHERE rr.district_id = 'D-03' AND g.brand_nm = 'LACRIVIA'"
    )
    assert len(rows) == 8
    assert sorted(rep for rep, att in rows if att < 0.7) == ["R017", "R022"]


def test_q4_counts(q: Query) -> None:
    def count(cutoff: str) -> int:
        result: int = q(
            "SELECT count(*) FROM pharma_demo.core.prescriber WHERE decile >= 8 "
            "AND prscrbr_me IN (SELECT prscrbr_me FROM pharma_demo.raw_3p.rxt_wkly "
            "JOIN pharma_demo.biz.mkt_def_driver USING (prod_ndc11) "
            "WHERE mkt_def = 'DRY_EYE') AND prscrbr_me NOT IN (SELECT prscrbr_me "
            f"FROM pharma_demo.core.call_act WHERE call_dt >= DATE '{cutoff}')"
        )[0][0]
        return result

    assert count("2026-07-03") == 25
    assert count("2026-07-02") == 20


def test_q5_switch_ranking(q: Query) -> None:
    rows = q(
        "SELECT p.brand_nm FROM pharma_demo.raw_3p.clmlns_adj c "
        "JOIN pharma_demo.core.product p ON p.prod_ndc11 = c.subst_ndc11 "
        f"WHERE adj_stat = 'R' AND c.prod_ndc11 IN {LAC_NDCS} "
        "GROUP BY 1 ORDER BY count(*) DESC"
    )
    assert [r[0] for r in rows] == [
        "TEARSOL",
        "CYCLOSPORINE GENERIC",
        "CYCLOMIST",
        "HYDROVA",
    ]


def test_s104_is_qualified_primary_for_both_materials(q: Query) -> None:
    assert sorted(
        q(
            "SELECT MATERIAL_ID, QUALIFIED_FLG, PRIMARY_FLG "
            "FROM supply_demo.dbo.SUPPLIER_MATERIAL WHERE SUPPLIER_ID = 'S-104'"
        )
    ) == [("RM-221", "Y", "Y"), ("RM-222", "Y", "Y")]


def test_s104_chain_reaches_finished_goods(bom_parents: dict[str, set[str]]) -> None:
    assert _finished_goods(bom_parents, "RM-221") >= S104_FGS
    rm222 = _finished_goods(bom_parents, "RM-222")
    assert rm222 >= S104_FGS
    assert not rm222 & {"FG-2001", "FG-2002"}


def test_next_open_rm221_po_promised_2026_10_07(q: Query) -> None:
    rows = q(
        "SELECT PROMISED_SHIP_DT FROM supply_demo.dbo.PURCH_ORD "
        "WHERE SUPPLIER_ID = 'S-104' AND MATERIAL_ID = 'RM-221' AND STATUS = 'OPEN' "
        "ORDER BY PROMISED_SHIP_DT LIMIT 1"
    )
    assert rows == [(dt.date(2026, 10, 7),)]


def test_rm221_alternate_unqualified_rm222_alternate_qualified(q: Query) -> None:
    rows = q(
        "SELECT MATERIAL_ID, SUPPLIER_ID, QUALIFIED_FLG "
        "FROM supply_demo.dbo.SUPPLIER_MATERIAL "
        "WHERE MATERIAL_ID IN ('RM-221', 'RM-222') AND SUPPLIER_ID <> 'S-104'"
    )
    assert sorted(rows) == [("RM-221", "S-131", "N"), ("RM-222", "S-130", "Y")]


def test_q10_single_source_materials_reach_company_products(
    q: Query, bom_parents: dict[str, set[str]]
) -> None:
    single = {
        r[0]
        for r in q(
            "SELECT MATERIAL_ID FROM supply_demo.dbo.SUPPLIER_MATERIAL "
            "WHERE QUALIFIED_FLG = 'Y' GROUP BY 1 HAVING count(*) = 1"
        )
    }
    assert len(single) == 24
    xref = {
        fg: ndc.replace("-", "")
        for fg, ndc in q(
            "SELECT MATERIAL_ID, NDC FROM supply_demo.dbo.MATERIAL_NDC_XREF"
        )
    }
    company = {
        r[0]
        for r in q("SELECT prod_ndc11 FROM pharma_demo.core.product WHERE co_flg = 'Y'")
    }
    via = {
        m
        for m in single
        if any(xref.get(fg) in company for fg in _finished_goods(bom_parents, m))
    }
    assert via == {"CMP-310", "CMP-505", "RM-221"}
    exposed = {
        xref[fg]
        for m in via
        for fg in _finished_goods(bom_parents, m)
        if xref.get(fg) in company
    }
    assert len(exposed) == 4


def test_dc_east_below_safety_with_low_days_of_supply(q: Query) -> None:
    rows = q(
        "WITH d AS (SELECT MATERIAL_ID, sum(UNITS) / 28.0 AS daily "
        "FROM supply_demo.dbo.WHSLR_SHIP WHERE DC_ID = 'DC-EAST' "
        "AND SHIP_DT > (SELECT max(SHIP_DT) FROM supply_demo.dbo.WHSLR_SHIP) - 28 "
        "GROUP BY 1) "
        "SELECT i.MATERIAL_ID, ON_HAND_UNITS, SAFETY_STOCK_UNITS, "
        "ON_HAND_UNITS / daily "
        "FROM supply_demo.dbo.DC_INV i JOIN d USING (MATERIAL_ID) "
        "WHERE DC_ID = 'DC-EAST' "
        "AND SNAPSHOT_DT = (SELECT max(SNAPSHOT_DT) FROM supply_demo.dbo.DC_INV) "
        f"AND i.MATERIAL_ID IN {LACRIVIA_FGS}"
    )
    assert len(rows) == 2
    for _, on_hand, safety, days in rows:
        assert on_hand < safety
        assert days <= 2


def test_lacrivia_trx_rising(q: Query) -> None:
    growth = q(
        "SELECT sum(CASE WHEN wk_end_dt >= DATE '2026-09-04' THEN trx_qty END) / "
        "sum(CASE WHEN wk_end_dt BETWEEN DATE '2026-08-07' AND DATE '2026-08-28' "
        "THEN trx_qty END) - 1 FROM pharma_demo.raw_3p.rxt_wkly "
        "JOIN pharma_demo.core.product USING (prod_ndc11) WHERE brand_nm = 'LACRIVIA'"
    )[0][0]
    assert growth > 0.01
