"""Every planted trap from section 4 of docs/pharma-schema.md."""

from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable
from typing import Any

from pharma_data.spec import SPECS

Query = Callable[[str], list[tuple[Any, ...]]]

LAC_NDCS = "('99101010105', '99101010110')"
WINDOW = "DATE '2026-06-27'"


def test_old_share_mart_divides_by_all_products(q: Query) -> None:
    total, lower = q(
        "SELECT count(*), count(*) FILTER (WHERE o.share < n.shr_pct) "
        "FROM pharma_demo.mart.pyr_shr_wk n "
        "JOIN pharma_demo.mart.pyr_shr_wk_old o USING (wk_end_dt, chnl_cd, brand_nm) "
        "WHERE n.brand_nm = 'LACRIVIA'"
    )[0]
    assert total == 312
    assert lower == total


def test_old_share_mart_looks_current(q: Query) -> None:
    assert q("SELECT DISTINCT last_refresh FROM pharma_demo.mart.pyr_shr_wk_old") == [
        (dt.date(2026, 9, 30),)
    ]


def test_claims_backup_is_stale_duplicate(q: Query) -> None:
    rows, first, last, also_in_main = q(
        "SELECT count(*), min(b.clm_dt), max(b.clm_dt), count(m.clm_id) "
        "FROM pharma_demo.raw_3p.clmlns_adj_bkp_2025 b "
        "LEFT JOIN pharma_demo.raw_3p.clmlns_adj m USING (clm_id)"
    )[0]
    assert first == dt.date(2025, 9, 27)
    assert last == dt.date(2025, 12, 31)
    assert also_in_main == rows > 0


def test_po_archive_holds_extra_s104_rows(q: Query) -> None:
    assert q(
        "SELECT STATUS, count(*) FROM supply_demo.dbo.PURCH_ORD_ARCHIVE "
        "WHERE SUPPLIER_ID = 'S-104' GROUP BY 1"
    ) == [("CLOSED", 18)]
    assert q(
        "SELECT count(*) FROM supply_demo.dbo.PURCH_ORD_ARCHIVE a "
        "JOIN supply_demo.dbo.PURCH_ORD p USING (PO_ID)"
    ) == [(0,)]


def test_legacy_bom_is_stale_and_misses_s104(q: Query) -> None:
    assert q("SELECT DISTINCT LAST_SYNC_DT FROM supply_demo.dbo.BOM_FLAT_LEGACY") == [
        (dt.date(2024, 11, 30),)
    ]
    assert q(
        "SELECT count(*) FROM supply_demo.dbo.BOM_FLAT_LEGACY "
        "WHERE SUPPLIER_ID = 'S-104' "
        "OR COMPONENT_MATERIAL_ID IN ('RM-221', 'RM-222')"
    ) == [(0,)]


def test_scratch_share_uses_all_products(q: Query) -> None:
    low, high = q(
        "SELECT min(lac_shr), max(lac_shr) "
        "FROM pharma_demo.sandbox.lacrivia_shr_scratch"
    )[0]
    assert 0.14 < low <= high < 0.19


def test_analyst_pull_renames_columns() -> None:
    columns = SPECS["sandbox.analyst_xyz_pull"].column_names
    assert {"ndc", "trx", "nrx"} <= set(columns)
    assert "trx_qty" not in columns


def test_old_decile_is_filler() -> None:
    assert "decile" not in SPECS["sandbox.old_decile_2024"].column_names


def test_hub_pa_status_sits_outside_claims(q: Query) -> None:
    products = {
        r[0] for r in q("SELECT DISTINCT prod FROM pharma_demo.sandbox.hub_pa_status")
    }
    assert products == {"LACRIVIA", "OCULON"}


def test_copay_card_test_repeats_claim_amounts(q: Query) -> None:
    rows, matched = q(
        "SELECT count(*), count(*) FILTER (WHERE c.oop_amt = m.oop_amt "
        "AND c.buydn_amt = m.buydn_amt) FROM pharma_demo.sandbox.copay_card_test c "
        "JOIN pharma_demo.raw_3p.clmlns_adj m USING (clm_id)"
    )[0]
    assert rows == matched == 2000


def test_no_inventory_table_in_fabric() -> None:
    assert "dbo.INVENTORY" not in SPECS
    assert "dbo.DC_INV" in SPECS


def test_two_paid_rate_definitions_differ(q: Query) -> None:
    paid_rate, rep_v1 = q(
        "SELECT sum(CASE WHEN adj_stat = 'P' THEN 1 ELSE 0 END) / "
        "sum(CASE WHEN adj_stat IN ('P', 'R') THEN 1 ELSE 0 END), "
        "sum(CASE WHEN adj_stat = 'P' THEN 1 ELSE 0 END) / count(*) "
        "FROM pharma_demo.raw_3p.clmlns_adj "
        f"WHERE clm_dt >= {WINDOW} AND prod_ndc11 IN {LAC_NDCS}"
    )[0]
    assert paid_rate > rep_v1
    assert paid_rate - rep_v1 > 0.01


def test_every_reversal_is_abandoned(q: Query) -> None:
    assert q(
        "SELECT abndn_flg, count(*) > 0 FROM pharma_demo.raw_3p.clmlns_adj "
        "WHERE adj_stat = 'V' GROUP BY 1"
    ) == [("Y", True)]


def test_expired_bom_edges_exist(q: Query) -> None:
    expired = q(
        "SELECT count(*) FROM supply_demo.dbo.BOM WHERE EFF_TO < DATE '2026-09-30'"
    )[0][0]
    assert expired == 242
    assert q(
        "SELECT PARENT_MATERIAL_ID FROM supply_demo.dbo.BOM "
        "WHERE CHILD_MATERIAL_ID = 'CMP-310' AND EFF_TO < DATE '2026-09-30'"
    ) == [("SEMI-071",)]


def test_fabric_ndcs_are_dashed(q: Query) -> None:
    xref: dict[str, str] = dict(
        q("SELECT MATERIAL_ID, NDC FROM supply_demo.dbo.MATERIAL_NDC_XREF")
    )
    assert all(re.fullmatch(r"\d{5}-\d{4}-\d{2}", ndc) for ndc in xref.values())
    products = {r[0] for r in q("SELECT prod_ndc11 FROM pharma_demo.core.product")}
    assert all(re.fullmatch(r"\d{11}", ndc) for ndc in products)
    assert xref["FG-1001"] == "99101-0101-05"
    assert xref["FG-1001"].replace("-", "") in products


def test_listed_but_unqualified_supplier(q: Query) -> None:
    flags = {
        (s, m): f
        for s, m, f in q(
            "SELECT SUPPLIER_ID, MATERIAL_ID, QUALIFIED_FLG "
            "FROM supply_demo.dbo.SUPPLIER_MATERIAL "
            "WHERE MATERIAL_ID IN ('RM-221', 'RM-222')"
        )
    }
    assert flags[("S-131", "RM-221")] == "N"
    assert flags[("S-130", "RM-222")] == "Y"


def test_indigo_reps_have_no_territory(q: Query) -> None:
    rows = {
        team: (n, terr, district)
        for team, n, terr, district in q(
            "SELECT team, count(*), count(terr_id), count(district_id) "
            "FROM pharma_demo.core.rep_roster GROUP BY 1"
        )
    }
    assert rows["INDIGO"] == (6, 0, 6)
    assert rows["TEAL"][1] == rows["TEAL"][0]
    assert rows["CORAL"][1] == rows["CORAL"][0]


def test_covered_lives_repeat_per_product(q: Query) -> None:
    rows, plans, plan_lives = q(
        "SELECT count(*), count(DISTINCT plan_id), "
        "count(DISTINCT (plan_id, covered_lives)) FROM pharma_demo.raw_3p.fmly_map"
    )[0]
    assert rows > plans
    assert plan_lives == plans


def test_patient_level_table_holds_abandonment(q: Query) -> None:
    flags: dict[str, int] = dict(
        q(
            "SELECT abndn_flg, count(*) FROM pharma_demo.raw_3p.pathpt_lvl "
            "WHERE prscrbr_me IS NOT NULL AND pat_key IS NOT NULL GROUP BY 1"
        )
    )
    assert flags["Y"] > 0
    assert flags["N"] > flags["Y"]
    by_territory = q(
        "SELECT pr.terr_id, count(*) FROM pharma_demo.raw_3p.pathpt_lvl p "
        "JOIN pharma_demo.core.prescriber pr USING (prscrbr_me) "
        f"WHERE p.abndn_flg = 'Y' AND p.prod_ndc11 IN {LAC_NDCS} GROUP BY 1"
    )
    assert len(by_territory) == 24


def test_ic_goal_covers_every_rep(q: Query) -> None:
    assert q(
        "SELECT count(DISTINCT rep_id), min(fqtr), max(fqtr) "
        "FROM pharma_demo.core.ic_goal"
    ) == [(54, "2026Q3", "2026Q3")]


def test_account_hierarchy(q: Query) -> None:
    rows = {
        typ: (n, with_parent)
        for typ, n, with_parent in q(
            "SELECT acct_typ, count(*), count(parent_account_id) "
            "FROM pharma_demo.core.account GROUP BY 1"
        )
    }
    assert rows["IDN"][1] == 0
    assert rows["HOSP"][0] == rows["HOSP"][1]
    assert 0 < rows["CLINIC"][1] < rows["CLINIC"][0]


def test_q4_day_90_boundary(q: Query) -> None:
    last_call = q(
        "WITH pool AS (SELECT prscrbr_me FROM pharma_demo.core.prescriber "
        "WHERE decile >= 8 AND prscrbr_me IN (SELECT prscrbr_me "
        "FROM pharma_demo.raw_3p.rxt_wkly JOIN pharma_demo.biz.mkt_def_driver "
        "USING (prod_ndc11) WHERE mkt_def = 'DRY_EYE')) "
        "SELECT p.prscrbr_me, max(c.call_dt) FROM pool p "
        "LEFT JOIN pharma_demo.core.call_act c USING (prscrbr_me) GROUP BY 1"
    )
    no_call = [
        me for me, last in last_call if last is None or last < dt.date(2026, 7, 3)
    ]
    on_day_90 = [me for me, last in last_call if last == dt.date(2026, 7, 2)]
    assert len(no_call) == 25
    assert len(on_day_90) == 5


def test_q4_13_week_dry_eye_window_drops_three(q: Query) -> None:
    def uncalled(since: str) -> set[str]:
        rows = q(
            "SELECT prscrbr_me FROM pharma_demo.core.prescriber WHERE decile >= 8 "
            "AND prscrbr_me IN (SELECT prscrbr_me FROM pharma_demo.raw_3p.rxt_wkly "
            "JOIN pharma_demo.biz.mkt_def_driver USING (prod_ndc11) "
            f"WHERE mkt_def = 'DRY_EYE' AND wk_end_dt >= DATE '{since}') "
            "AND prscrbr_me NOT IN (SELECT prscrbr_me FROM pharma_demo.core.call_act "
            "WHERE call_dt >= DATE '2026-07-03')"
        )
        return {r[0] for r in rows}

    full = uncalled("2025-01-01")
    recent = uncalled("2026-07-03")
    assert len(full) == 25
    assert len(recent) == 22
    stale = sorted(full - recent)
    last_trx = q(
        "SELECT prscrbr_me, max(wk_end_dt) FROM pharma_demo.raw_3p.rxt_wkly "
        f"WHERE prscrbr_me IN {tuple(stale)} GROUP BY 1"
    )
    assert len(last_trx) == 3
    assert all(last < dt.date(2026, 7, 3) for _, last in last_trx)
    recent_claims = q(
        "SELECT count(*) FROM pharma_demo.raw_3p.pathpt_lvl "
        f"WHERE prscrbr_me IN {tuple(stale)} AND clm_dt >= {WINDOW}"
    )
    assert recent_claims == [(0,)]
