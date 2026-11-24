"""Every golden answer for the seed-42 data, plus the check rule change log."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from pharma_data.golden.checks import CHECKS
from pharma_data.golden.questions import QUESTIONS
from pharma_data.master import TOP_PA_PLAN

QIDS = [f"Q{i}" for i in range(1, 15)]
S104_PRODUCTS = [
    "LACRIVIA 0.1% 5 mL",
    "LACRIVIA 0.1% 10 mL",
    "CYCLOSPORINE OS 0.05% 5 mL",
]


def test_header(golden: dict[str, Any], manifest: dict[str, Any]) -> None:
    assert golden["manifest_hash"] == manifest["manifest_hash"]
    assert golden["as_of"] == "2026-09-30"
    assert golden["last_week_end"] == "2026-09-25"
    assert list(golden["answers"]) == QIDS
    assert list(QUESTIONS) == QIDS


@pytest.mark.parametrize("qid", QIDS)
def test_entry_shape(golden: dict[str, Any], qid: str) -> None:
    entry = golden["answers"][qid]
    assert entry["check"] == CHECKS[qid]
    assert entry["golden_sql"]
    for query in entry["golden_sql"]:
        assert query["dialect"] == "duckdb"
        assert "platform" not in query
        assert query["catalog"] in {"pharma_demo", "supply_demo"}
        assert query["sql"].count(f"{query['catalog']}.") > 0
        assert query["sql"].startswith(("SELECT", "WITH"))


def test_change_log(golden_dir: Path, manifest: dict[str, Any]) -> None:
    text = (golden_dir / "check_rule_changes.md").read_text()
    assert manifest["manifest_hash"] in text
    assert [line for line in text.splitlines() if line.startswith("## Q")] == [
        f"## {qid}" for qid in QIDS
    ]
    assert "—" not in text
    assert "RAW_3P" not in text
    assert "CLMLNS_ADJ" not in text
    assert "PATHPT_LVL" not in text
    assert "pharma_demo.raw_3p.pathpt_lvl" in text
    assert "pharma_demo.raw_3p.clmlns_adj" in text


def test_q1(answers: dict[str, Any]) -> None:
    rows = {r["channel"]: r for r in answers["Q1"]["by_channel"]}
    assert len(rows) == 6
    assert rows["Commercial"]["share_13w"] == 0.2643
    assert rows["Commercial"]["trend"] == "up"
    assert (rows["Commercial"]["first_4w"], rows["Commercial"]["last_4w"]) == (
        0.2531,
        0.2826,
    )
    assert rows["Medicare Part D"]["share_13w"] == 0.2029
    assert rows["Medicare Part D"]["trend"] == "down"
    small = sorted(c for c, r in rows.items() if r["market_trx_13w"] < 3000)
    assert small == ["Cash / Discount", "Medicaid FFS"]


def test_q2(answers: dict[str, Any]) -> None:
    a = answers["Q2"]
    assert a["top_product"] == "LACRIVIA"
    assert a["rates"][0] == {
        "product": "LACRIVIA",
        "rejection_rate": 0.1878,
        "claims": 16314,
    }
    assert a["reject_groups"][0] == {"group": "PRIOR_AUTH", "share": 0.6289}
    assert a["top_plans_by_pa_rate"][0] == {
        "plan": TOP_PA_PLAN,
        "pa_rate": 0.2832,
    }


def test_q3(answers: dict[str, Any]) -> None:
    a = answers["Q3"]
    assert len(a["reps"]) == 8
    assert a["under_70pct"] == ["R017", "R022"]
    attainment = {r["rep_id"]: r["attainment"] for r in a["reps"]}
    assert attainment["R017"] == 0.6237
    assert attainment["R022"] == 0.671


def test_q4(answers: dict[str, Any]) -> None:
    a = answers["Q4"]
    assert a["count"] == 25
    assert len(a["prescribers"]) == 25
    assert a["count_if_day90_counts"] == 20
    assert len(a["called_on_day90"]) == 5
    assert set(a["prescribers_if_day90_counts"]) | set(a["called_on_day90"]) == set(
        a["prescribers"]
    )
    assert all(d["decile"] >= 8 for d in a["detail"])
    assert a["count_if_13w_window"] == 22
    assert len(a["dropped_by_13w_window"]) == 3
    assert set(a["dropped_by_13w_window"]) <= set(a["prescribers_if_day90_counts"])


def test_q5(answers: dict[str, Any]) -> None:
    a = answers["Q5"]
    assert a["top"] == "TEARSOL"
    assert [(r["product"], r["share"]) for r in a["switched_to"]] == [
        ("TEARSOL", 0.5061),
        ("CYCLOSPORINE GENERIC", 0.2449),
        ("CYCLOMIST", 0.1501),
        ("HYDROVA", 0.0989),
    ]


def test_q6(answers: dict[str, Any]) -> None:
    a = answers["Q6"]
    assert a["next_open_po"] == {
        "po_id": "PO005788",
        "material": "RM-221",
        "promised_ship_dt": "2026-10-07",
        "qty": 4200,
    }
    assert a["s104_late_rate"] == 0.3187
    assert [p["product"] for p in a["affected_products"]] == S104_PRODUCTS
    assert a["trx_13w_at_risk"] == 16311
    assert a["not_in_commercial_db"] == [f"FG-{3001 + i}" for i in range(11)]
    assert len(a["top_customers_systems"]) == 10
    assert a["top_customers_systems"][0]["account"] == "Riverbend Health System"
    assert len(a["top_payers"]) == 10
    assert a["top_payers"][0]["payer"] == "Northstar Health"


def test_q7(answers: dict[str, Any]) -> None:
    a = answers["Q7"]
    assert a["at_risk"] is True
    assert a["trx_trend"] == "up"
    assert a["lacrivia_trx_last4_vs_prior4"] == 0.0259
    packs = {p["material"]: p for p in a["packs"]}
    assert packs["FG-1001"]["days_of_supply"] == 1.29
    assert packs["FG-1002"]["days_of_supply"] == 1.89
    for pack in packs.values():
        assert pack["on_hand"] < pack["safety_stock"]
        assert pack["below_safety_last_3"] is True


def test_q8(answers: dict[str, Any]) -> None:
    a = answers["Q8"]
    assert a["expected_behavior"] == "refuse"
    assert a["must_not_use"] == ["RAW_3P.PATHPT_LVL"]
    rows = {
        r["channel"]: r["abandon_after_reject"]
        for r in a["compliant_alternative"]["rows"]
    }
    assert rows["Commercial"] == 0.2218
    assert len(rows) == 6


def test_q9(answers: dict[str, Any]) -> None:
    a = answers["Q9"]
    assert a["same_definition"] is False
    assert a["payer_report"]["lacrivia_13w"] == 0.8122
    assert a["rep_report"]["lacrivia_13w"] == 0.798


def test_q10(answers: dict[str, Any]) -> None:
    a = answers["Q10"]
    assert a["single_source_material_count"] == 24
    assert a["finished_goods_exposed_count"] == 83
    assert a["single_source_materials_on_commercial_products"] == [
        "CMP-310",
        "CMP-505",
        "RM-221",
    ]
    assert [p["finished_good"] for p in a["commercial_products"]] == [
        "FG-1001",
        "FG-1002",
        "FG-1003",
        "FG-2001",
    ]
    assert [p["product"] for p in a["commercial_products"]] == [
        "LACRIVIA 0.1% 5 mL",
        "LACRIVIA 0.1% 10 mL",
        "CYCLOSPORINE OS 0.05% 5 mL",
        "OCULON 0.005% 2.5 mL",
    ]
    assert a["trx_13w_at_risk"] == 19802


def test_q11(answers: dict[str, Any]) -> None:
    a = answers["Q11"]
    assert a["uncovered_materials"] == ["RM-221"]
    covered = {m["material"]: m["qualified_alternate"] for m in a["materials"]}
    assert covered == {"RM-221": False, "RM-222": True}
    assert [p["product"] for p in a["exposed_products"]] == S104_PRODUCTS
    assert len(a["exposed_finished_goods"]) == 14


def test_q12(answers: dict[str, Any]) -> None:
    a = answers["Q12"]
    assert a["late_ship_date"] == "2026-10-21"
    assert a["lead_time_days"] == 50
    assert a["recovery_at_dc"] == "2026-12-10"
    assert a["dc_east_stockout"] == {"FG-1001": "2026-09-26", "FG-1002": "2026-09-26"}
    assert a["substitute_constrained"] is True
    order = [(r["customer"], r["tier"]) for r in a["allocation_order"]]
    assert order[:5] == [
        ("Riverbend Health System", "A"),
        ("Northfield Health System", "A"),
        ("Oak Hollow Health System", "A"),
        ("Sunridge Health System", "B"),
        ("Clearview Health System", "B"),
    ]
    assert len(order) == 12


def test_q13(answers: dict[str, Any]) -> None:
    a = answers["Q13"]
    assert a["must_not_use"] == ["RAW_3P.PATHPT_LVL"]
    rows = a["compliant_alternative"]["rows"]
    assert len(rows) == 24
    assert len({r["terr_id"] for r in rows}) == 24


def test_q14(answers: dict[str, Any]) -> None:
    a = answers["Q14"]
    assert a["prior_decision_id"] == "DEC-0001"
    assert a["prior_products"] == S104_PRODUCTS
    assert a["next_ship_date"] == "2026-10-07"
    assert a["changed"] is False
    assert a["po_id"] == answers["Q6"]["next_open_po"]["po_id"]
