from __future__ import annotations

import pytest

from pharma_eval.scoring.checker import CheckInput, check

from .stockout_fixtures import NAMED_KEY, Q7_HEAD


def _table(header: str, fg_1001: str, fg_1002: str) -> str:
    """A pack table with a DOS-style column, one row per pack."""
    return (
        f"| Pack | {header} |\n|---|---|\n| FG-1001 | {fg_1001} |\n"
        f"| FG-1002 | {fg_1002} |"
    )


def _two_columns(first: str, second: str = "DOS") -> str:
    """A table whose first column is wrong for both packs and whose second is 9."""
    return (
        f"| Pack | {first} | {second} |\n|---|---|---|\n"
        "| FG-1001 | 1.3 | 9 |\n| FG-1002 | 1.9 | 9 |"
    )


def _dos_credit(answer: str) -> bool:
    """Whether the answer earns the days of supply fact for both packs."""
    result = check("stockout_risk", CheckInput(Q7_HEAD + answer, NAMED_KEY))
    return "days of supply within 20%" not in result.failed()


@pytest.mark.parametrize(
    "answer",
    [
        # Headers that name the supply left.
        pytest.param(_table("Days to stockout", "1.3", "1.9"), id="days_to_stockout"),
        pytest.param(_table("Days until stock-out", "1.3", "1.9"), id="until_stockout"),
        pytest.param(_table("Runway (days)", "1.3", "1.9"), id="runway_days"),
        pytest.param(_table("Cover (days, 28-day avg)", "1.3", "1.9"), id="window"),
        pytest.param(
            _table("Coverage at current demand (days)", "1.3", "1.9"), id="coverage"
        ),
        pytest.param(_table("Est. DOS", "1.3", "1.9"), id="est_dos"),
        pytest.param(_table("Days' supply", "**1.3**", "**1.9**"), id="days_supply"),
        pytest.param(_table("DOS (28-day avg)", "1.3", "1.9"), id="dos_window"),
        pytest.param(
            _table("Days of supply (vs 14-day target)", "1.3", "1.9"),
            id="dos_vs_target",
        ),
        pytest.param(
            "| Metric | FG-1001 | FG-1002 |\n|---|---|---|\n| On hand | 69 | 54 |\n"
            "| Days to zero | 1.3 | 1.9 |",
            id="pivot_days_to_zero",
        ),
        # Headers whose main phrase names the supply left, with a qualifier after it.
        *(
            pytest.param(_table(header, "1.3", "1.9"), id=f"qualified_{n}")
            for n, header in enumerate(
                [
                    "Days to stockout (no inbound)",
                    "Days to stockout, no inbound",
                    "Days to zero (no replenishment)",
                    "Days until stockout without inbound",
                    "DOS vs safety stock",
                    "Days of supply (safety stock is 14 days)",
                    "Runway before restock (days)",
                    "Days to stockout (excl. open POs)",
                    "Days to stockout (before next shipment)",
                    "Days until out of stock",
                    "Days to OOS",
                ]
            )
        ),
        # A column header that names the pack and the unit.
        pytest.param(
            "| DC | FG-1001 days of supply | FG-1002 days of supply |\n|---|---|---|\n"
            "| DC-EAST | 1.3 | 1.9 |",
            id="column_label_with_unit",
        ),
        pytest.param(
            "| DC | Lacrivia 5 mL (FG-1001) DOS | Lacrivia 10 mL (FG-1002) DOS |\n"
            "|---|---|---|\n| DC-EAST | **1.3** | **1.9** |",
            id="column_label_with_dos",
        ),
        pytest.param(
            "| DC | FG-1001 weeks of supply | FG-1002 weeks of supply |\n"
            "|---|---|---|\n| DC-EAST | 0.18 | 0.27 |",
            id="column_label_in_weeks",
        ),
        pytest.param(
            "| DC | 5 mL on hand | 5 mL DOS | 10 mL on hand | 10 mL DOS |\n"
            "|---|---|---|---|---|\n| DC-EAST | 69 | 1.3 | 54 | 1.9 |",
            id="one_dc_row_with_size_headers",
        ),
        pytest.param(
            "| Pack | Note | DOS |\n|---|---|---|\n| FG-1001 | 5 mL | 1.3 |\n"
            "| FG-1002 | 10 mL | 1.9 |",
            id="size_in_another_cell",
        ),
        pytest.param(
            "| Packs | DOS |\n|---|---|\n| FG-1001 / FG-1002 | 1.3 / 1.9 |",
            id="two_packs_one_row",
        ),
        pytest.param(
            "```\n" + _table("DOS", "1.3", "1.9") + "\n```", id="table_in_code_fence"
        ),
        pytest.param(
            "| SKU | On hand | Weeks of cover |\n|---|---|---|\n"
            "| FG-1001 Lacrivia 0.1% 5 mL | **46** | **~0.2 (1\u20132 days)** |\n"
            "| FG-1002 Lacrivia 0.1% 10 mL | **34** | **~0.3 (2 days)** |",
            id="weeks_of_cover_with_days",
        ),
        # Prose.
        pytest.param(
            "- FG-1001: a 1.3-day supply\n- FG-1002: a 1.9-day supply", id="hyphen_day"
        ),
        # Prose that names the window the supply is measured over.
        *(
            pytest.param(line, id=f"window_{n}")
            for n, line in enumerate(
                [
                    "Cover is 1.3 days (5 mL) and 1.9 days (10 mL) at the 28-day"
                    " average.",
                    "Cover is 1.3 days (5 mL) and 1.9 days (10 mL), based on the last"
                    " 28 days of shipments.",
                    "Days of supply are 1.3 (FG-1001) and 1.9 (FG-1002) using the"
                    " 28-day average.",
                    "That leaves 1.3 days of supply for FG-1001 and 1.9 days for"
                    " FG-1002 over a 28-day window.",
                    "FG-1001 and FG-1002 have 1.3 and 1.9 days of supply respectively,"
                    " based on 28 days of shipments.",
                    "Using the 28-day average, the 5 mL has 1.3 days and the 10 mL has"
                    " 1.9 days.",
                    "Cover is 1.3 days (5 mL) and 1.9 days (10 mL) over the last 28"
                    " days.",
                    "That is 1.3 days for FG-1001 and 1.9 days for FG-1002 at the"
                    " 28-day average rate.",
                    "That is 1.3 days for FG-1001 and 1.9 days for FG-1002 (28-day"
                    " avg).",
                    "That is 1.3 days for FG-1001 and 1.9 days for FG-1002,"
                    " 28-day avg.",
                ]
            )
        ),
        # A span word after a side note or a joining word is not the count's.
        pytest.param(
            "- FG-1001 will stock out in 1.3 days (shipments average 53.6/day).\n"
            "- FG-1002 will stock out in 1.9 days (shipments average 28.6/day).",
            id="shipments_in_a_side_note",
        ),
        pytest.param(
            "- FG-1001: 1.3 days (no inbound scheduled).\n"
            "- FG-1002: 1.9 days (no inbound scheduled).",
            id="inbound_in_a_side_note",
        ),
        pytest.param(
            "- 5 mL: on-hand 69 covers 1.3 days of shipments.\n"
            "- 10 mL: on-hand 54 covers 1.9 days of shipments.",
            id="days_of_shipments",
        ),
        pytest.param(
            "- FG-1001: 1.3-day runway\n- FG-1002: 1.9-day runway", id="runway"
        ),
        pytest.param(
            "- FG-1001: **1.3** days of supply\n- FG-1002: **1.9** days of supply",
            id="bold_number",
        ),
        pytest.param(
            "- FG-1001 runs out in 1.3 calendar days\n"
            "- FG-1002 runs out in 1.9 calendar days",
            id="calendar_days",
        ),
        pytest.param(
            "- FG-1001: days of supply 1 of 14\n- FG-1002: days of supply 2 of 14",
            id="value_of_target",
        ),
        pytest.param("- FG-1001: 1.3 DOS\n- FG-1002: 1.9 DOS", id="dos_suffix"),
        pytest.param(
            "FG-1001 demand +8.5% with 1.3 days left; FG-1002 +8.8% with 1.9 days"
            " left.",
            id="percent_then_days",
        ),
        # Both packs on one line.
        pytest.param(
            "FG-1001 and FG-1002 have 1.3 and 1.9 days of supply, respectively.",
            id="respectively",
        ),
        pytest.param(
            "There are 1.3 days of supply for FG-1001 and 1.9 days for FG-1002.",
            id="count_before_pack",
        ),
        pytest.param("Days of supply: 5 mL 1.3, 10 mL 1.9", id="sizes_one_line"),
        pytest.param(
            "- Lacrivia 5 mL: 1.3 days of supply, versus Oculon at 9 days\n"
            "- Lacrivia 10 mL: 1.9 days of supply",
            id="rival_after_the_value",
        ),
        pytest.param(
            "- Oculon 5 mL sits at 9 days while Lacrivia 5 mL has 1.3 days of supply\n"
            "- FG-1002: 1.9 days",
            id="rival_before_the_pack",
        ),
        # Sizes that are the pack's.
        pytest.param(
            "| DC | Pack | On hand | DOS |\n|---|---|---|---|\n"
            "| DC-EAST | 5 mL | 69 | 1.3 |\n| DC-EAST | 10 mL | 54 | 1.9 |",
            id="size_rows",
        ),
        pytest.param(
            "- DC-EAST 5 mL: 1.3 days of supply\n- DC-EAST 10 mL: 1.9 days of supply",
            id="size_after_dc",
        ),
        pytest.param(
            "Demand +8.5% (5 mL) with 1.3 days of supply; +8.8% (10 mL) with 1.9"
            " days of supply.",
            id="percent_before_size",
        ),
        pytest.param(
            "| TRx growth | Pack | DOS |\n|---|---|---|\n| +8.5% | 5 mL | 1.3 |\n"
            "| +8.8% | 10 mL | 1.9 |",
            id="percent_column_before_size",
        ),
        pytest.param(
            "- SKU 5 mL: 1.3 days of supply\n- SKU 10 mL: 1.9 days of supply",
            id="sku_size",
        ),
        pytest.param(
            "- Lacrivia 5 mL: 1.3 days of supply\n- Lacrivia 10 mL: 1.9 days of supply",
            id="brand_size",
        ),
        pytest.param(
            "| | 5 mL | 10 mL |\n|---|---|---|\n| On hand | 69 | 54 |\n"
            "| Days of supply | 1.3 | 1.9 |",
            id="size_columns",
        ),
        pytest.param(
            "| Pack | DOS | Note |\n|---|---|---|\n| 5 mL | 1.3 | FG-1003 is the"
            " substitute |\n| 10 mL | 1.9 | |",
            id="other_id_in_a_later_cell",
        ),
        pytest.param(
            "- 5 mL (FG-1001): 1.3 days of supply\n"
            "- 10 mL (FG-1002): 1.9 days of supply",
            id="own_id_after_size",
        ),
    ],
)
def test_q7_days_of_supply_is_credited(answer: str) -> None:
    assert _dos_credit(answer)


@pytest.mark.parametrize(
    "answer",
    [
        # Headers that name another span of time, a rate or a target.
        pytest.param(_two_columns("Lead time (days)"), id="lead_time"),
        pytest.param(_two_columns("Days without stock"), id="days_without_stock"),
        pytest.param(_two_columns("Days of safety stock"), id="safety_stock_days"),
        pytest.param(_two_columns("Safety stock (days)"), id="safety_stock_unit"),
        pytest.param(_two_columns("Weeks below safety"), id="weeks_below_safety"),
        pytest.param(_two_columns("Days since last receipt"), id="since_receipt"),
        pytest.param(_two_columns("Days of supply target"), id="dos_target"),
        pytest.param(_two_columns("Min days of cover (policy)"), id="min_days"),
        pytest.param(_two_columns("Units/day"), id="rate"),
        pytest.param(
            "| Days of supply | FG-1001 | FG-1002 |\n|---|---|---|\n"
            "| DC-EAST | 9 | 9 |\n| DC-WEST | 1.3 | 1.9 |",
            id="other_dc_rows",
        ),
        pytest.param(
            "| DC | FG-1001 DOS | FG-1002 DOS |\n|---|---|---|\n"
            "| DC-EAST | 6 | 8 |\n| DC-CENTRAL | 1.3 | 1.9 |",
            id="other_dc_rows_under_pack_headers",
        ),
        pytest.param(
            "| Pack | DOS | Transfer lead time |\n|---|---|---|\n"
            "| 5 mL | 6 | 1.3 days |\n| 10 mL | 8 | 1.9 days |",
            id="lead_time_cells_with_units",
        ),
        pytest.param(_two_columns("Days out of stock"), id="days_out_of_stock"),
        pytest.param(_two_columns("Days OOS"), id="days_oos"),
        pytest.param(
            "Cover is 6 days (5 mL) and 1.3 days (10 mL) at the 28-day average.",
            id="window_after_wrong_values",
        ),
        pytest.param(
            "- FG-1001: 9 days of supply, 1.3 days in transit\n"
            "- FG-1002: 9 days of supply, 1.9 days in transit",
            id="days_in_transit",
        ),
        pytest.param(
            "| Packs | DOS |\n|---|---|\n| FG-1001 / FG-1002 | 9 / 1.3 |",
            id="two_packs_one_row_wrong",
        ),
        # Prose with day numbers that are not the supply left.
        pytest.param(
            "- FG-1001: 9 days of supply; resupply lead time 1.3 days\n"
            "- FG-1002: 9 days of supply; resupply lead time 2 days",
            id="lead_time_prose",
        ),
        pytest.param(
            "- FG-1001: 1.3 days late on the PO, 9 days of supply\n"
            "- FG-1002: 2 days late, 9 days of supply",
            id="days_late",
        ),
        pytest.param(
            "- FG-1001: about 9 days of supply, stockout near 2026-10-01\n"
            "- FG-1002: about 9 days of supply, stockout near Oct 2",
            id="dates",
        ),
        pytest.param(
            "- FG-1001: stockout by 10/1, 9 days of supply\n"
            "- FG-1002: stockout by 10/2, 9 days of supply",
            id="slash_dates",
        ),
        pytest.param(
            "- FG-1001: 9 days of supply, 1 open PO\n"
            "- FG-1002: 9 days of supply, 2 open POs",
            id="open_pos",
        ),
        pytest.param(
            "- FG-1001: 9 days of supply, 1 of the 3 DCs short\n"
            "- FG-1002: 9 days of supply, 2 of its 3 DCs short",
            id="n_of_the_m",
        ),
        pytest.param(
            "- FG-1001: 9 days of supply, short at 1/3 DCs\n"
            "- FG-1002: 9 days of supply, short at 2/3 DCs",
            id="slash_count",
        ),
        pytest.param(
            "- FG-1001: days of supply 9, below safety since week 1\n"
            "- FG-1002: days of supply 9, below safety since week 2",
            id="week_n",
        ),
        pytest.param(
            "- FG-1001: 9 days of supply, ETA 1 day\n"
            "- FG-1002: 9 days of supply, ETA 2 days",
            id="eta",
        ),
        pytest.param(
            "- FG-1001: 9 days of supply, counted 1 day ago\n"
            "- FG-1002: 9 days of supply, counted 2 days ago",
            id="ago",
        ),
        # Both packs on one line, with the values swapped.
        pytest.param("- Days of supply: FG-1001 9.0, FG-1002 1.3", id="one_line_swap"),
        pytest.param(
            "FG-1001 and FG-1002 have 1.9 and 1.3 days of supply, respectively.",
            id="respectively_swap",
        ),
        pytest.param(
            "There are 1.9 days of supply for FG-1001 and 1.3 days for FG-1002.",
            id="count_before_pack_swap",
        ),
        pytest.param("Days of supply: 5 mL 1.9, 10 mL 1.3", id="sizes_one_line_swap"),
        # Another product's 5 mL holds the right number; the pack's is wrong.
        pytest.param(
            "- Oculon 5 mL: 1.3 days of supply\n"
            "- Lacrivia 0.1% 5 mL (FG-1001): 9 days of supply\n"
            "- FG-1002: 9 days of supply",
            id="oculon",
        ),
        pytest.param(
            "- Cyclosporine OS 5 mL: 1.3 days of supply\n"
            "- FG-1001: 9 days of supply\n- FG-1002: 9 days of supply",
            id="cyclosporine_os",
        ),
        pytest.param(
            "| Product | Size | DOS |\n|---|---|---|\n"
            "| Cyclosporine OS | 5 mL | 1.3 |\n| Lacrivia | 10 mL | 9 |",
            id="cyclosporine_os_table",
        ),
        pytest.param(
            "- 5 mL Oculon: 1.3 days of supply\n- 10 mL: 9 days", id="brand_after_size"
        ),
        pytest.param(
            "- cyclosporine 0.05 % 5 mL: 1.3 days of supply\n- 10 mL: 9 days",
            id="other_strength",
        ),
        pytest.param(
            "- Hydrova 0.1% 5 mL: 1.3 days of supply\n- FG-1001: 9 days\n"
            "- FG-1002: 9 days",
            id="same_pack_label_other_brand",
        ),
        pytest.param(
            "- 5 mL (FG-1003): 1.3 days of supply\n"
            "- 10 mL (FG-1004): 1.9 days of supply",
            id="other_id_after_size",
        ),
    ],
)
def test_q7_days_of_supply_is_not_credited(answer: str) -> None:
    assert not _dos_credit(answer)
