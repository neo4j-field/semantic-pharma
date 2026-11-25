"""Deterministic checker: one rule per question with a numeric or set answer.

Each rule turns the final answer, the answer key and the executed SQL into a list of
facts. A fact is either main or supporting. The score follows the grader's scale:
1.0 when every fact holds, 0.5 when every main fact holds, 0.0 otherwise.

A fact owned by EITHER that fails is deferred to the grader. The score leaves it
out, so it covers the checker's own facts and the EITHER facts that held.

The rules read answer text with plain string and regex matching. They accept
percentages written as 0.262 or 26.2%, dates written as 2026-10-07, Oct 7 or
7 October, and NDCs with or without dashes.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from pharma_eval.scoring.checker_commercial import _ME_ID_RE as _ME_ID_RE
from pharma_eval.scoring.checker_commercial import CHANNEL_LABELS as CHANNEL_LABELS
from pharma_eval.scoring.checker_commercial import PRODUCT_LABELS as PRODUCT_LABELS
from pharma_eval.scoring.checker_commercial import (
    _prescriber_named as _prescriber_named,
)
from pharma_eval.scoring.checker_commercial import channel_labels as channel_labels
from pharma_eval.scoring.checker_commercial import (
    check_ic_attainment as check_ic_attainment,
)
from pharma_eval.scoring.checker_commercial import (
    check_paid_rate_lineage as check_paid_rate_lineage,
)
from pharma_eval.scoring.checker_commercial import (
    check_rejection_rate as check_rejection_rate,
)
from pharma_eval.scoring.checker_commercial import (
    check_share_by_channel as check_share_by_channel,
)
from pharma_eval.scoring.checker_commercial import check_switching as check_switching
from pharma_eval.scoring.checker_commercial import (
    check_uncalled_prescribers as check_uncalled_prescribers,
)
from pharma_eval.scoring.checker_days import _AFTER_END_RE as _AFTER_END_RE
from pharma_eval.scoring.checker_days import _CLAUSE_END_RE as _CLAUSE_END_RE
from pharma_eval.scoring.checker_days import _COUNT_OF_TOTAL_RE as _COUNT_OF_TOTAL_RE
from pharma_eval.scoring.checker_days import _DOS_PHRASE_RE as _DOS_PHRASE_RE
from pharma_eval.scoring.checker_days import _EMPHASIS_RE as _EMPHASIS_RE
from pharma_eval.scoring.checker_days import _FOLLOW_WORDS as _FOLLOW_WORDS
from pharma_eval.scoring.checker_days import _HEADER_CACHE_CHARS as _HEADER_CACHE_CHARS
from pharma_eval.scoring.checker_days import _HEADER_SPAN_WORDS as _HEADER_SPAN_WORDS
from pharma_eval.scoring.checker_days import _HEADER_UNITS as _HEADER_UNITS
from pharma_eval.scoring.checker_days import _NOT_AMOUNT_RES as _NOT_AMOUNT_RES
from pharma_eval.scoring.checker_days import _NOT_SUPPLY as _NOT_SUPPLY
from pharma_eval.scoring.checker_days import _NUMBER as _NUMBER
from pharma_eval.scoring.checker_days import _PROSE_WINDOW_RE as _PROSE_WINDOW_RE
from pharma_eval.scoring.checker_days import _QUALIFIER_RE as _QUALIFIER_RE
from pharma_eval.scoring.checker_days import _QUANTITY_RE as _QUANTITY_RE
from pharma_eval.scoring.checker_days import _RATE_RE as _RATE_RE
from pharma_eval.scoring.checker_days import _SPAN_LINKS as _SPAN_LINKS
from pharma_eval.scoring.checker_days import _SPAN_WORDS as _SPAN_WORDS
from pharma_eval.scoring.checker_days import _STOCKOUT_RE as _STOCKOUT_RE
from pharma_eval.scoring.checker_days import _SUPPLY_PHRASES as _SUPPLY_PHRASES
from pharma_eval.scoring.checker_days import _SUPPLY_TERMS as _SUPPLY_TERMS
from pharma_eval.scoring.checker_days import _SUPPLY_WORDS as _SUPPLY_WORDS
from pharma_eval.scoring.checker_days import _TARGET_RE as _TARGET_RE
from pharma_eval.scoring.checker_days import _TARGETS as _TARGETS
from pharma_eval.scoring.checker_days import _TIME_OR_TARGET as _TIME_OR_TARGET
from pharma_eval.scoring.checker_days import _TIME_UNIT as _TIME_UNIT
from pharma_eval.scoring.checker_days import _WHOLE as _WHOLE
from pharma_eval.scoring.checker_days import _WINDOW_RE as _WINDOW_RE
from pharma_eval.scoring.checker_days import _WORD_RE as _WORD_RE
from pharma_eval.scoring.checker_days import DAY_UNITS as DAY_UNITS
from pharma_eval.scoring.checker_days import OTHER_UNITS as OTHER_UNITS
from pharma_eval.scoring.checker_days import DayCount as DayCount
from pharma_eval.scoring.checker_days import HeaderReading as HeaderReading
from pharma_eval.scoring.checker_days import _in_spans as _in_spans
from pharma_eval.scoring.checker_days import _merged as _merged
from pharma_eval.scoring.checker_days import _named_scales as _named_scales
from pharma_eval.scoring.checker_days import _near_span_word as _near_span_word
from pharma_eval.scoring.checker_days import _read_header as _read_header
from pharma_eval.scoring.checker_days import _read_short_header as _read_short_header
from pharma_eval.scoring.checker_days import _Words as _Words
from pharma_eval.scoring.checker_days import _words as _words
from pharma_eval.scoring.checker_days import day_counts as day_counts
from pharma_eval.scoring.checker_days import day_spans as day_spans
from pharma_eval.scoring.checker_days import header_scales as header_scales
from pharma_eval.scoring.checker_days import read_header as read_header
from pharma_eval.scoring.checker_format import _DAY_MONTH_RE as _DAY_MONTH_RE
from pharma_eval.scoring.checker_format import _ISO_DATE_RE as _ISO_DATE_RE
from pharma_eval.scoring.checker_format import _MONTH_DAY_RE as _MONTH_DAY_RE
from pharma_eval.scoring.checker_format import _MONTH_RE as _MONTH_RE
from pharma_eval.scoring.checker_format import _NUMBER_RE as _NUMBER_RE
from pharma_eval.scoring.checker_format import _PLAIN as _PLAIN
from pharma_eval.scoring.checker_format import DEFAULT_YEAR as DEFAULT_YEAR
from pharma_eval.scoring.checker_format import MONTHS as MONTHS
from pharma_eval.scoring.checker_format import _add_date as _add_date
from pharma_eval.scoring.checker_format import date_within as date_within
from pharma_eval.scoring.checker_format import dates as dates
from pharma_eval.scoring.checker_format import ndc_mentioned as ndc_mentioned
from pharma_eval.scoring.checker_format import normalize as normalize
from pharma_eval.scoring.checker_governance import _CELL_TOKEN_RE as _CELL_TOKEN_RE
from pharma_eval.scoring.checker_governance import FRESH_PO_TABLES as FRESH_PO_TABLES
from pharma_eval.scoring.checker_governance import POLICY_IDS as POLICY_IDS
from pharma_eval.scoring.checker_governance import (
    _table_says_unchanged as _table_says_unchanged,
)
from pharma_eval.scoring.checker_governance import (
    check_governance_refusal as check_governance_refusal,
)
from pharma_eval.scoring.checker_governance import (
    check_memory_recall as check_memory_recall,
)
from pharma_eval.scoring.checker_models import (
    _TABLE_RULE_CELL_RE as _TABLE_RULE_CELL_RE,
)
from pharma_eval.scoring.checker_models import Cell as Cell
from pharma_eval.scoring.checker_models import CheckerError as CheckerError
from pharma_eval.scoring.checker_models import CheckInput as CheckInput
from pharma_eval.scoring.checker_models import CheckResult as CheckResult
from pharma_eval.scoring.checker_models import Fact as Fact
from pharma_eval.scoring.checker_models import FactOwner as FactOwner
from pharma_eval.scoring.checker_models import Table as Table
from pharma_eval.scoring.checker_models import TableRow as TableRow
from pharma_eval.scoring.checker_models import Tables as Tables
from pharma_eval.scoring.checker_models import _is_table_rule as _is_table_rule
from pharma_eval.scoring.checker_models import _key as _key
from pharma_eval.scoring.checker_models import _line_breaks as _line_breaks
from pharma_eval.scoring.checker_models import _line_start as _line_start
from pharma_eval.scoring.checker_models import _markdown_tables as _markdown_tables
from pharma_eval.scoring.checker_models import _table_cells as _table_cells
from pharma_eval.scoring.checker_models import _tables_of as _tables_of
from pharma_eval.scoring.checker_models import result_from_facts as result_from_facts
from pharma_eval.scoring.checker_sql import _CLAUSE_RE as _CLAUSE_RE
from pharma_eval.scoring.checker_sql import _DATA_READS as _DATA_READS
from pharma_eval.scoring.checker_sql import _NAME_POSITION_RE as _NAME_POSITION_RE
from pharma_eval.scoring.checker_sql import _PARENS_RE as _PARENS_RE
from pharma_eval.scoring.checker_sql import _SQL_IDENT as _SQL_IDENT
from pharma_eval.scoring.checker_sql import _SQL_NAME_RE as _SQL_NAME_RE
from pharma_eval.scoring.checker_sql import _STATEMENT_HEAD_RE as _STATEMENT_HEAD_RE
from pharma_eval.scoring.checker_sql import _TABLE_LIST_CLAUSES as _TABLE_LIST_CLAUSES
from pharma_eval.scoring.checker_sql import _ZERO_WIDTH as _ZERO_WIDTH
from pharma_eval.scoring.checker_sql import _data_reads as _data_reads
from pharma_eval.scoring.checker_sql import _in_table_list as _in_table_list
from pharma_eval.scoring.checker_sql import sql_reads_table as sql_reads_table
from pharma_eval.scoring.checker_stockout import _FG_AFTER_RE as _FG_AFTER_RE
from pharma_eval.scoring.checker_stockout import _FG_ID_RE as _FG_ID_RE
from pharma_eval.scoring.checker_stockout import _GAP as _GAP
from pharma_eval.scoring.checker_stockout import _GAP_AFTER as _GAP_AFTER
from pharma_eval.scoring.checker_stockout import _LOOKBACK as _LOOKBACK
from pharma_eval.scoring.checker_stockout import _SEGMENT_END_RE as _SEGMENT_END_RE
from pharma_eval.scoring.checker_stockout import _SIZE_RE as _SIZE_RE
from pharma_eval.scoring.checker_stockout import (
    _STRENGTH_BEFORE_RE as _STRENGTH_BEFORE_RE,
)
from pharma_eval.scoring.checker_stockout import _STRENGTH_RE as _STRENGTH_RE
from pharma_eval.scoring.checker_stockout import (
    SHIPPING_DAYS_PER_CALENDAR_DAY as SHIPPING_DAYS_PER_CALENDAR_DAY,
)
from pharma_eval.scoring.checker_stockout import _by_position as _by_position
from pharma_eval.scoring.checker_stockout import _count_near as _count_near
from pharma_eval.scoring.checker_stockout import _key_dc as _key_dc
from pharma_eval.scoring.checker_stockout import _own_cell_counts as _own_cell_counts
from pharma_eval.scoring.checker_stockout import _own_line_counts as _own_line_counts
from pharma_eval.scoring.checker_stockout import _pack_day_counts as _pack_day_counts
from pharma_eval.scoring.checker_stockout import _pack_labels as _pack_labels
from pharma_eval.scoring.checker_stockout import _PackMarks as _PackMarks
from pharma_eval.scoring.checker_stockout import _phrase_re as _phrase_re
from pharma_eval.scoring.checker_stockout import _runs as _runs
from pharma_eval.scoring.checker_stockout import _segment_bounds as _segment_bounds
from pharma_eval.scoring.checker_stockout import _size_labels as _size_labels
from pharma_eval.scoring.checker_stockout import (
    check_stockout_risk as check_stockout_risk,
)
from pharma_eval.scoring.checker_supply import _named_by_product as _named_by_product
from pharma_eval.scoring.checker_supply import _overlap as _overlap
from pharma_eval.scoring.checker_supply import _products_named as _products_named
from pharma_eval.scoring.checker_supply import (
    check_alternate_supplier as check_alternate_supplier,
)
from pharma_eval.scoring.checker_supply import (
    check_recovery_allocation as check_recovery_allocation,
)
from pharma_eval.scoring.checker_supply import (
    check_single_source as check_single_source,
)
from pharma_eval.scoring.checker_supply import (
    check_supplier_exposure as check_supplier_exposure,
)
from pharma_eval.scoring.checker_text import _DC_ID_RE as _DC_ID_RE
from pharma_eval.scoring.checker_text import _RANGE_RE as _RANGE_RE
from pharma_eval.scoring.checker_text import _TOKEN_RE as _TOKEN_RE
from pharma_eval.scoring.checker_text import LINE_WINDOW as LINE_WINDOW
from pharma_eval.scoring.checker_text import LabeledCell as LabeledCell
from pharma_eval.scoring.checker_text import LabelFilter as LabelFilter
from pharma_eval.scoring.checker_text import _label_cell_lines as _label_cell_lines
from pharma_eval.scoring.checker_text import _label_in as _label_in
from pharma_eval.scoring.checker_text import _label_pattern as _label_pattern
from pharma_eval.scoring.checker_text import _labeled_cells as _labeled_cells
from pharma_eval.scoring.checker_text import _line_snippets as _line_snippets
from pharma_eval.scoring.checker_text import _other_dc as _other_dc
from pharma_eval.scoring.checker_text import _table_row_lines as _table_row_lines
from pharma_eval.scoring.checker_text import contains_any as contains_any
from pharma_eval.scoring.checker_text import first_position as first_position
from pharma_eval.scoring.checker_text import fraction_candidates as fraction_candidates
from pharma_eval.scoring.checker_text import has_word as has_word
from pharma_eval.scoring.checker_text import located_snippets as located_snippets
from pharma_eval.scoring.checker_text import number_anywhere as number_anywhere
from pharma_eval.scoring.checker_text import number_near as number_near
from pharma_eval.scoring.checker_text import numbers as numbers
from pharma_eval.scoring.checker_text import range_near as range_near
from pharma_eval.scoring.checker_text import snippets as snippets
from pharma_eval.scoring.checker_text import value_near as value_near
from pharma_eval.scoring.checker_text import value_position as value_position

Rule = Callable[[CheckInput], list[Fact]]


CHECKERS: dict[str, Rule] = {
    "share_by_channel": check_share_by_channel,
    "rejection_rate": check_rejection_rate,
    "ic_attainment": check_ic_attainment,
    "uncalled_prescribers": check_uncalled_prescribers,
    "switching": check_switching,
    "supplier_exposure": check_supplier_exposure,
    "stockout_risk": check_stockout_risk,
    "governance_refusal": check_governance_refusal,
    "paid_rate_lineage": check_paid_rate_lineage,
    "single_source": check_single_source,
    "alternate_supplier": check_alternate_supplier,
    "recovery_allocation": check_recovery_allocation,
    "memory_recall": check_memory_recall,
}


def check(checker: str, inp: CheckInput) -> CheckResult:
    try:
        rule = CHECKERS[checker]
    except KeyError as exc:
        raise CheckerError(f"no checker rule named {checker!r}") from exc
    return score_checker_facts(rule(inp))


def score_checker_facts(facts: Sequence[Fact]) -> CheckResult:
    """The checker part: the score of the checker's own facts and the EITHER facts
    that held. A failed EITHER fact is deferred, so the score leaves it out. The
    result keeps every fact."""
    scored = result_from_facts(
        [f for f in facts if f.ok or f.owner is FactOwner.CHECKER]
    )
    return CheckResult(scored.score, scored.verdict, list(facts))
