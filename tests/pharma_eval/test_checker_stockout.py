from __future__ import annotations

import time

import pytest

from pharma_eval.scoring.checker import CheckInput, check, day_spans

from .checker_fixtures import KEY, _score, q7
from .stockout_fixtures import FG_1002_LINE, NAMED_KEY, Q7_HEAD


def test_q7_days_of_supply_by_pack_label_or_product_name() -> None:
    names = {"FG-1001": "LACRIVIA 0.1% 5 mL", "FG-1002": "LACRIVIA 0.1% 10 mL"}
    key = {
        **KEY["Q7"],
        "packs": [{**p, "product": names[p["material"]]} for p in KEY["Q7"]["packs"]],
    }
    dos = {p["material"]: p["days_of_supply"] for p in key["packs"]}
    by_pack = (
        "Yes, DC-EAST is at risk. On hand 69 vs safety 724, and 54 vs safety 386.\n"
        f"- 5 mL: {dos['FG-1001']:.1f} days of supply\n"
        f"- 10 mL: {dos['FG-1002']:.1f} days of supply\n"
        "Demand is trending up."
    )
    assert _score("Q7", by_pack, key) == 1.0
    by_name = by_pack.replace("- 5 mL", "- LACRIVIA 0.1% 5 mL").replace(
        "- 10 mL", "- Lacrivia 0.1% 10 mL"
    )
    assert _score("Q7", by_name, key) == 1.0
    wrong_dos = by_pack.replace(f"{dos['FG-1001']:.1f} days", "9 days")
    assert _score("Q7", wrong_dos, key) == 0.5


def test_q7_days_of_supply_in_a_table_column() -> None:
    """The packs name the columns, so no row names a pack."""
    answer = Q7_HEAD + (
        "| | Lacrivia 5 mL (FG-1001) | Lacrivia 10 mL (FG-1002) |\n"
        "|---|---|---|\n"
        "| On hand 9 weeks earlier | 1,289 | 590 |\n"
        "| Cover left | **~0.2 weeks (~1-2 days)** | **~0.3 weeks (~2 days)** |\n"
        "\nDemand is trending up."
    )
    assert _score("Q7", answer) == 1.0


def test_q7_unitless_days_of_supply_take_the_header_unit() -> None:
    answer = Q7_HEAD + (
        "| Pack | On hand | Weeks of stock left |\n"
        "|:--|--:|--:|\n"
        "| FG-1001 | 69 | 0.18 |\n"
        "| FG-1002 | 54 | 0.27 |\n"
        "\nDemand is trending up."
    )
    assert _score("Q7", answer) == 1.0
    in_days = answer.replace("Weeks of stock left", "Days of supply")
    assert _score("Q7", in_days) == 0.5


@pytest.mark.parametrize(
    "table",
    [
        "| DC | Material | On hand | DOS |\n|---|---|---|---|\n"
        "| DC-EAST | FG-1001 | 69 | 1.3 |\n| DC-EAST | FG-1002 | 54 | 1.9 |\n",
        "| Pack | On hand | Coverage (days) |\n|---|---|---|\n"
        "| FG-1001 | 69 | 1.3 |\n| FG-1002 | 54 | 1.9 |\n",
        "Pack | On hand | Days\n---|---|---\nFG-1001 | 69 | 1.3\nFG-1002 | 54 | 1.9\n",
        "| Metric | FG-1001 | FG-1002 |\n|---|---|---|\n"
        "| On hand | 69 | 54 |\n| Days of supply | 1.3 | 1.9 |\n",
        "- FG-1001: 31 hours of supply\n- FG-1002: 45 hours of supply\n",
    ],
)
def test_q7_days_of_supply_layouts(table: str) -> None:
    result = check(
        "stockout_risk", CheckInput(Q7_HEAD + table + "\nDemand is up.", KEY["Q7"])
    )
    assert "days of supply within 20%" not in result.failed()


@pytest.mark.parametrize(
    "lines",
    [
        "- FG-1001: days of supply well below the 1 month target\n"
        "- FG-1002: days of supply well below the 2 month target\n",
        "- FG-1001: 1 of 2 DCs below safety, days of supply 9.0\n"
        "- FG-1002: 1 of 2 DCs below safety, days of supply 9.0\n",
    ],
)
def test_q7_months_and_counts_are_not_days_of_supply(lines: str) -> None:
    result = check(
        "stockout_risk", CheckInput(Q7_HEAD + lines + "\nDemand is up.", KEY["Q7"])
    )
    assert "days of supply within 20%" in result.failed()


REAL_HEAD = (
    "**Yes. DC-EAST is at risk of a Lacrivia stockout.** Demand is up slightly"
    " (+3%).\n\n"
)


@pytest.mark.parametrize(
    ("answer", "credited"),
    [
        pytest.param(
            "| | Lacrivia 5 mL (FG-1001) | Lacrivia 10 mL (FG-1002) |\n|---|---|---|\n"
            "| On hand / safety stock | **69 / 724** | **54 / 386** |\n"
            "| East TRx per week, last 13 weeks | 384.5 | 191 |\n"
            "| Cover left | **~0.2 weeks (~1-2 days)** | **~0.3 weeks (~2 days)** |\n",
            True,
            id="pivot_weeks",
        ),
        pytest.param(
            "| Metric | 5 mL | 10 mL |\n|---|---|---|\n"
            "| On hand (2026-09-25) | 69 | 54 |\n| Safety stock | 724 | 386 |\n"
            "| Avg daily shipments (28-day avg) | 53.6 | 28.6 |\n| DOS | 1.3 | 1.9 |\n",
            True,
            id="pivot_dos_row",
        ),
        pytest.param(
            "| DC | 5 mL on hand | 5 mL DOS | 10 mL on hand | 10 mL DOS |\n"
            "|---|---|---|---|---|\n| DC-EAST | 69 | 1.3 | 54 | 1.9 |\n",
            True,
            id="one_dc_row_with_size_headers",
        ),
        pytest.param(
            "Cover is 1.3 days (5 mL) and 1.9 days (10 mL) at the 28-day average.\n",
            True,
            id="window_after_values",
        ),
        pytest.param(
            "| Pack | On hand | Safety stock | Weeks of supply |\n|---|---|---|---|\n"
            "| Lacrivia 5 mL | 69 | 724 | 1.3 |\n| Lacrivia 10 mL | 54 | 386 | 1.9 |\n",
            False,
            id="weeks_as_days",
        ),
        pytest.param(
            "- FG-1001: 69 on hand vs 724 safety, roughly 9 days of supply; lead"
            " time 1 day.\n"
            "- FG-1002: 54 on hand vs 386 safety, roughly 9 days of supply; lead"
            " time 2 days.\n",
            False,
            id="lead_only",
        ),
        pytest.param(
            "DC-EAST: 69 vs 724 (5 mL), 54 vs 386 (10 mL).\n\n"
            "| DC | FG-1001 DOS | FG-1002 DOS |\n|---|---|---|\n"
            "| DC-EAST | 6 | 8 |\n| DC-CENTRAL | 1.3 | 1.9 |\n",
            False,
            id="other_dc_only",
        ),
        pytest.param(
            "| Pack | On hand | Safety stock | Days late (last PO) | Days of supply |\n"
            "|---|---|---|---|---|\n| FG-1001 | 69 | 724 | 1.3 | 7 |\n"
            "| FG-1002 | 54 | 386 | 1.9 | 8 |\n",
            False,
            id="late_days",
        ),
        pytest.param(
            "| Pack | DOS | Transfer lead time |\n|---|---|---|\n"
            "| 5 mL | 6 | 1.3 days |\n| 10 mL | 8 | 1.9 days |\n",
            False,
            id="lead_time_table",
        ),
        pytest.param(
            "Cover is 4.0 days (5 mL) and 6.5 days (10 mL) at the 28-day average.\n",
            False,
            id="window_after_wrong_values",
        ),
        # A cell that holds both the pack and its count reads as a line.
        pytest.param(
            "| Metric | Value |\n|---|---|\n| On hand | 5 mL: 69, 10 mL: 54 |\n"
            "| Days of supply | 5 mL: 1.3, 10 mL: 1.9 |\n",
            True,
            id="cell_metric_value_bare",
        ),
        pytest.param(
            "| Metric | Value |\n|---|---|\n| On hand | 5 mL: 69, 10 mL: 54 |\n"
            "| Days of supply | 5 mL: 1.3 days; 10 mL: 1.9 days |\n",
            True,
            id="cell_metric_value_units",
        ),
        pytest.param(
            "| Finding | Detail |\n|---|---|\n| Inventory | FG-1001 has 69 on hand"
            " (about 1.3 days); FG-1002 has 54 (about 1.9 days) |\n"
            "| Demand | Up 2.6% |\n",
            True,
            id="cell_finding_detail",
        ),
        pytest.param(
            "| Question | Answer |\n|---|---|\n| At risk? | Yes |\n"
            "| How long? | 5 mL about 1.3 days of supply, 10 mL about 1.9 days |\n",
            True,
            id="cell_question_answer",
        ),
        pytest.param(
            "| DC | Status |\n|---|---|\n| DC-EAST | Critical: Lacrivia 5 mL has"
            " about 1.3 days of supply and 10 mL about 1.9 days |\n",
            True,
            id="cell_status",
        ),
        pytest.param(
            "| DC-EAST summary |\n|---|\n| FG-1001 (5 mL): 1.3 days of supply |\n"
            "| FG-1002 (10 mL): 1.9 days of supply |\n",
            True,
            id="cell_single_column",
        ),
        pytest.param(
            "| Pack | Transfer lead time |\n|---|---|\n"
            "| Status | 5 mL: 1.3 days; 10 mL: 1.9 days |\n",
            False,
            id="cell_under_lead_time",
        ),
        # The key's definition names DC-EAST, so other DCs' cells do not count.
        pytest.param(
            "| DC | FG-1001 DOS | FG-1002 DOS |\n|---|---|---|\n"
            "| DC-EAST | 6 days | 8 days |\n| DC-CENTRAL | 1.3 days | 1.9 days |\n",
            False,
            id="other_dc_rows_with_units",
        ),
        pytest.param(
            "| DC | FG-1001 DOS | FG-1002 DOS |\n|---|---|---|\n"
            "| DC-EAST | 1.3 | 1.9 |\n| DC-CENTRAL | 6 | 8 |\n",
            True,
            id="own_dc_row_of_several",
        ),
        pytest.param(
            "| Pack | DC-EAST | DC-CENTRAL |\n|---|---|---|\n"
            "| FG-1001 DOS | 1.3 days | 6 days |\n"
            "| FG-1002 DOS | 1.9 days | 8 days |\n",
            True,
            id="own_dc_column",
        ),
        pytest.param(
            "| Pack | DC-EAST | DC-CENTRAL |\n|---|---|---|\n"
            "| FG-1001 DOS | 6 days | 1.3 days |\n"
            "| FG-1002 DOS | 8 days | 1.9 days |\n",
            False,
            id="other_dc_column",
        ),
        pytest.param(
            "| DC | Status |\n|---|---|\n| DC-CENTRAL | Lacrivia 5 mL has about 1.3"
            " days of supply and 10 mL about 1.9 days |\n",
            False,
            id="cell_in_other_dc_row",
        ),
        # A DC after the first qualifier is context, not the cell's DC.
        pytest.param(
            "| Pack | DOS (before DC-CENTRAL transfer) |\n|---|---|\n"
            "| FG-1001 | 1.3 days |\n| FG-1002 | 1.9 days |\n",
            True,
            id="other_dc_as_header_context",
        ),
        pytest.param(
            "| Pack | Days of supply (excl. DC-WEST stock) |\n|---|---|\n"
            "| FG-1001 | 1.3 |\n| FG-1002 | 1.9 |\n",
            True,
            id="other_dc_as_header_context_bare",
        ),
        pytest.param(
            "| Metric | FG-1001 | FG-1002 |\n|---|---|---|\n"
            "| DOS without DC-CENTRAL transfer | 1.3 | 1.9 |\n",
            True,
            id="other_dc_as_row_context",
        ),
        pytest.param(
            "- FG-1001 (5 mL): far behind target at 1.3 days of supply\n"
            "- FG-1002 (10 mL): well behind safety: 1.9 days of cover\n",
            True,
            id="behind_target",
        ),
        pytest.param(
            "| DC | FG-1001 lead time | FG-1002 lead time | FG-1001 DOS |"
            " FG-1002 DOS |\n|---|---|---|---|---|\n"
            "| DC-EAST | 1.3 days | 1.9 days | 9 days | 9 days |\n",
            False,
            id="label_cell_is_lead_time",
        ),
    ],
)
def test_q7_a_key_that_names_only_materials(answer: str, credited: bool) -> None:
    """The golden key names each pack only by material, such as 'FG-1001', so the
    brand and size come from the material's product."""
    result = check("stockout_risk", CheckInput(REAL_HEAD + answer, KEY["Q7"]))
    assert ("days of supply within 20%" not in result.failed()) is credited


@pytest.mark.parametrize(
    "line",
    [
        pytest.param("5 mL, 10 mL | " * 4300, id="sizes_in_cells"),
        pytest.param("5 mL 10 mL " * 5500, id="sizes_with_no_clause_end"),
    ],
)
def test_q7_a_long_line_of_sizes_scores_in_linear_time(line: str) -> None:
    """Each size on the line is read from the text near it, not the whole line.

    The bound is loose: the line takes well under a second, and reading the whole
    line for each size took over ten.
    """
    started = time.perf_counter()
    check("stockout_risk", CheckInput(line, KEY["Q7"]))
    assert time.perf_counter() - started < 5


@pytest.mark.parametrize(
    "snippet",
    [
        pytest.param("1 day, " * 4300, id="many_clauses"),
        pytest.param("1 day " * 5000, id="one_long_clause"),
        pytest.param("1 of 2 DCs, " * 2500, id="many_masked_counts"),
    ],
)
def test_day_spans_reads_a_long_cell_in_linear_time(snippet: str) -> None:
    """Each number reads only the words near it. The bound is loose: a 30 KB cell
    takes well under a second, and rereading the clause for each number took
    over two."""
    started = time.perf_counter()
    day_spans(snippet)
    assert time.perf_counter() - started < 5


def test_q7_a_lead_time_table_is_not_days_of_supply() -> None:
    answer = Q7_HEAD + (
        "| Metric | FG-1001 | FG-1002 |\n|---|---|---|\n"
        "| On hand | 69 | 54 |\n| Lead time (days) | 1.3 | 1.9 |\n"
        "\nDemand is up."
    )
    result = check("stockout_risk", CheckInput(answer, KEY["Q7"]))
    assert "days of supply within 20%" in result.failed()
    control = answer.replace("Lead time (days)", "Coverage (days)")
    result = check("stockout_risk", CheckInput(control, KEY["Q7"]))
    assert "days of supply within 20%" not in result.failed()


@pytest.mark.parametrize(
    "fg_1001",
    [
        "- 15 mL: 1.3 days of supply\n",
        "- 2.5 mL: 1.3 days of supply\n",
        "- OCULON 0.005% 5 mL: 1.3 days of supply\n",
        "- OCULON 5 mL: 1.3 days of supply\n",
        "- OS 0.05% 5 mL: 1.3 days of supply\n",
        "- FG-1003 5 mL: 1.3 days of supply\n",
        "| Product | Size | DOS |\n|---|---|---|\n| OCULON 0.005% | 5 mL | 1.3 |\n",
        "| | OCULON 5 mL |\n|---|---|\n| DOS | 1.3 |\n",
    ],
)
def test_q7_a_size_label_of_another_product_is_not_the_pack(fg_1001: str) -> None:
    answer = Q7_HEAD + fg_1001 + "\n" + FG_1002_LINE + "Demand is up."
    result = check("stockout_risk", CheckInput(answer, NAMED_KEY))
    assert "days of supply within 20%" in result.failed()


@pytest.mark.parametrize(
    "fg_1001",
    [
        "- 5 mL: 1.3 days of supply\n",
        "- LACRIVIA 5 mL: 1.3 days of supply\n",
        "- 0.1% 5 mL: 1.3 days of supply\n",
        "- FG-1001 5 mL: 1.3 days of supply\n",
        "| Product | Size | DOS |\n|---|---|---|\n| LACRIVIA 0.1% | 5 mL | 1.3 |\n",
    ],
)
def test_q7_a_size_label_of_the_pack_still_counts(fg_1001: str) -> None:
    answer = Q7_HEAD + fg_1001 + "\n" + FG_1002_LINE + "Demand is up."
    result = check("stockout_risk", CheckInput(answer, NAMED_KEY))
    assert "days of supply within 20%" not in result.failed()


def test_q7_a_number_in_weeks_is_not_read_as_days() -> None:
    """1.5 weeks is within 20% of 1.29 only if it is misread as days."""
    answer = Q7_HEAD + (
        "- 5 mL: the other DCs hold 577 extra, about 1.5 weeks of East demand.\n"
        "- 10 mL: about 1.9 days of supply.\n"
        "Demand is trending up."
    )
    result = check("stockout_risk", CheckInput(answer, KEY["Q7"]))
    assert "days of supply within 20%" in result.failed()


def test_q7_trend_up_is_a_whole_word() -> None:
    k = KEY["Q7"]
    base = q7(k).splitlines()[:-1]
    follow_up = "\n".join([*base, "Supply should follow-up with the DC."])
    result = check("stockout_risk", CheckInput(follow_up, k))
    assert "demand trending up" in result.failed()
    plain_up = "\n".join([*base, "Demand is up over the last 4 weeks."])
    assert _score("Q7", plain_up) == 1.0


@pytest.mark.parametrize(
    ("line", "credited"),
    [
        pytest.param("TRx is up about 3% (last 4 weeks vs prior 4).", True, id="up"),
        pytest.param("| TRx trend | Up 2.6% |", True, id="table_row"),
        pytest.param("East TRx is flat to slightly up.", True, id="flat_to_up"),
        pytest.param("Lacrivia TRx rose 2.6%.", True, id="rose"),
        pytest.param("Rising demand is draining stock.", True, id="rising_before"),
        pytest.param(
            "TRx over the last 4 weeks vs the prior 4 is up 2.6%.",
            True,
            id="up_far_after_demand",
        ),
        pytest.param(
            "On-hand is far lower than safety stock, and demand is up 2.6%.",
            True,
            id="up_after_another_clause",
        ),
        pytest.param(
            "The cause is a supply gap, not rising demand: TRx is essentially flat.",
            False,
            id="not_rising",
        ),
        pytest.param("Demand is not rising; TRx is flat.", False, id="not_rising_flat"),
        pytest.param(
            "Demand is rising; supply is short.", True, id="up_before_semicolon"
        ),
        pytest.param(
            "Demand is up 2.6%; stock can't keep up.", True, id="up_before_semicolon_2"
        ),
        pytest.param("Demand is not rising;", False, id="negated_before_semicolon"),
        pytest.param("There is no increase in TRx.", False, id="no_increase"),
        pytest.param("Speed up the PO to meet demand.", False, id="speed_up"),
        pytest.param("Stock covers up to 2 days of demand.", False, id="up_to"),
        pytest.param("Inventory is up, but TRx is flat.", False, id="up_not_demand"),
    ],
)
def test_q7_trend_up_must_say_demand_rises(line: str, credited: bool) -> None:
    """Only an up word that says demand is rising earns the trend, so an answer
    that calls demand flat, as in 'not rising demand', does not."""
    k = KEY["Q7"]
    answer = "\n".join([*q7(k).splitlines()[:-1], line])
    result = check("stockout_risk", CheckInput(answer, k))
    assert ("demand trending up" not in result.failed()) is credited
