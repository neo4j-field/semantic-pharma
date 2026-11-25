from __future__ import annotations

import pytest

from pharma_eval.scoring.checker import day_spans, snippets


@pytest.mark.parametrize(
    ("snippet", "spans"),
    [
        ("5 mL: 1.3 days of supply", [(1.3, 1.3)]),
        ("about 1.5 weeks of demand", [(10.5, 10.5)]),
        ("about 1\u20133 days", [(1.0, 3.0)]),
        ("On hand | 69", []),
        ("Days of supply | 69 units", []),
        ("Days of cover | 2", [(2.0, 2.0)]),
        ("31 hours of supply", [(31 / 24, 31 / 24)]),
        ("below the 1 month target, days of supply", [(30.0, 30.0)]),
        ("1 of 2 DCs below safety, days of supply 9", [(9.0, 9.0)]),
        ("3 out of 5 DCs, days of supply 9", [(9.0, 9.0)]),
        ("1 of 1,000 units, days of supply 9", [(9.0, 9.0)]),
        # A decimal or an M with a time unit or target is not a count.
        ("days of supply 1.3 of 14 target", [(1.3, 1.3), (14.0, 14.0)]),
        ("days of supply 1 of 14 day target", [(1.0, 1.0), (14.0, 14.0)]),
        ("days of supply 1 of 14-day target", [(1.0, 1.0), (14.0, 14.0)]),
        ("days of supply 2 out of 30 goal", [(2.0, 2.0), (30.0, 30.0)]),
        ("a 1.3-day supply", [(1.3, 1.3)]),
        ("runs out in 1.3 calendar days", [(1.3, 1.3)]),
        ("1.3 DOS", [(1.3, 1.3)]),
        ("days of supply 9, 1 open PO", [(9.0, 9.0)]),
        ("days of supply 9, short at 1/3 DCs", [(9.0, 9.0)]),
        ("days of supply 9, below safety since week 2", [(9.0, 9.0)]),
        ("days of supply 9, ETA 2 days", [(9.0, 9.0)]),
        ("FG-1001 days of supply 9", [(9.0, 9.0)]),
        ("days without stock 2", []),
        ("days of safety stock 2", []),
        # Windows are not day counts.
        ("1.3 days over the last 28 days", [(1.3, 1.3)]),
        ("1.3 days at the 28-day average", [(1.3, 1.3)]),
        ("1.3 days (28-day avg)", [(1.3, 1.3)]),
        ("1.3 days on trailing 4 weeks of demand", [(1.3, 1.3)]),
        # Only the word right after the unit, or after a joining word, is read.
        ("covers 1.3 days of shipments", [(1.3, 1.3)]),
        ("1.3 days (no inbound scheduled)", [(1.3, 1.3)]),
        ("2 days late", []),
        ("3 days in transit", []),
        ("2 days until restock", []),
        # A long clause reads only the words near each number, and "lead" is more
        # than three words back.
        ("lead time is about " + "x" * 300 + " 3 days", [(3, 3)]),
        ("eta " + "word " * 40 + "2 days", [(2, 2)]),
        # A span word within three words counts however long the words are.
        ("replenishment " + "x" * 200 + " 3 days", []),
        ("1.3 days " + "x" * 200 + " in transit", [(1.3, 1.3)]),
        ("3 days in " + "x" * 200, [(3, 3)]),
    ],
)
def test_day_spans(snippet: str, spans: list[tuple[float, float]]) -> None:
    assert day_spans(snippet) == [pytest.approx(span) for span in spans]


@pytest.mark.parametrize(
    ("header", "spans"),
    [
        ("Days", [(1.3, 1.3)]),
        ("Coverage (days)", [(1.3, 1.3)]),
        ("Supply (days)", [(1.3, 1.3)]),
        ("DOH", [(1.3, 1.3)]),
        ("WOS", [(9.1, 9.1)]),
        ("Weeks of supply", [(9.1, 9.1)]),
        ("Days on hand", [(1.3, 1.3)]),
        ("Days of cover with no inbound", [(1.3, 1.3)]),
        ("Weeks of stock (est.)", [(9.1, 9.1)]),
        ("On hand", []),
        # Another span of time gives no unit.
        ("Lead time (days)", []),
        ("Days late", []),
        ("Transit days", []),
        ("Days to stockout", [(1.3, 1.3)]),
        ("Days until stock-out", [(1.3, 1.3)]),
        ("Cover (days, 28-day avg)", [(1.3, 1.3)]),
        ("Days of supply (vs 14-day target)", [(1.3, 1.3)]),
        ("Units/day", []),
        ("Demand per week", []),
        ("Days of supply target", []),
        ("Min days of cover (policy)", []),
        ("Safety stock (days)", []),
        ("Days without stock", []),
        ("Weeks below safety", []),
        ("Days since last receipt", []),
        # A qualifier after a supply phrase does not take its unit away.
        ("Days to stockout (no inbound)", [(1.3, 1.3)]),
        ("Days until stockout without inbound", [(1.3, 1.3)]),
        ("DOS vs safety stock", [(1.3, 1.3)]),
        ("Runway before restock (days)", [(1.3, 1.3)]),
        ("Days until out of stock", [(1.3, 1.3)]),
        ("Days to OOS", [(1.3, 1.3)]),
        ("Weeks to stockout (no inbound)", [(9.1, 9.1)]),
        # Conditions and other spans still give none.
        ("Days out of stock", []),
        ("Days OOS", []),
        ("Days before stockout window", []),
    ],
)
def test_a_table_header_gives_a_bare_cell_its_unit(
    header: str, spans: list[tuple[float, float]]
) -> None:
    assert day_spans("1.3", header=header) == [pytest.approx(s) for s in spans]


TABLE = (
    "Intro line.\n"
    "| Metric | Alpha | Beta |\n"
    "|---|---|---|\n"
    "| Share | 12% | 30% |\n"
    "| Trend | up | down\n"
    "Closing line about Beta."
)


def test_a_column_header_label_gives_its_cells_with_row_names() -> None:
    found = snippets(TABLE, "beta")
    assert "Share | 30%" in found
    assert "Trend | down" in found
    assert "Share | 12%" not in found


def test_a_row_label_gives_its_cells_with_column_headers() -> None:
    found = snippets(TABLE, "share")
    assert "Alpha | 12%" in found
    assert "Beta | 30%" in found


def test_a_label_in_any_cell_of_a_row_gives_the_other_cells() -> None:
    text = "| DC | Material | DOS |\n|---|---|---|\n| DC-EAST | FG-1001 | 1.3 |\n"
    found = snippets(text, "fg-1001")
    assert "DC | DC-EAST" in found
    assert "DOS | 1.3" in found
    assert "Material | FG-1001" not in found


def test_a_table_without_outer_pipes_is_read() -> None:
    text = "Pack | Days of supply\n---|---\nFG-1001 | 1.3\nFG-1002 | 1.9\n"
    assert "Days of supply | 1.3" in snippets(text, "fg-1001")
    assert "Days of supply | 1.9" in snippets(text, "fg-1002")


def test_pipes_without_a_rule_line_are_not_a_table() -> None:
    no_rule = TABLE.replace("|---|---|---|\n", "")
    found = snippets(no_rule, "beta")
    assert "Share | 30%" not in found
    assert found[-1] == "Closing line about Beta."
