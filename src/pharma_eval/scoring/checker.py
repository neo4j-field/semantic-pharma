"""Deterministic checker: one rule per question with a numeric or set answer.

Each rule turns the final answer, the answer key and the executed SQL into a list of
facts. A fact is either main or supporting. The score follows the grader's scale:
1.0 when every fact holds, 0.5 when every main fact holds, 0.0 otherwise.

The rules read answer text with plain string and regex matching. They accept
percentages written as 0.262 or 26.2%, dates written as 2026-10-07, Oct 7 or
7 October, and NDCs with or without dashes.
"""

from __future__ import annotations

from collections.abc import Callable

from pharma_eval.scoring.checker_commercial import CHANNEL_LABELS as CHANNEL_LABELS
from pharma_eval.scoring.checker_commercial import HEAD_CHARS as HEAD_CHARS
from pharma_eval.scoring.checker_commercial import HEDGES as HEDGES
from pharma_eval.scoring.checker_commercial import PRODUCT_LABELS as PRODUCT_LABELS
from pharma_eval.scoring.checker_commercial import (
    SAME_DEFINITION_NO as SAME_DEFINITION_NO,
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
from pharma_eval.scoring.checker_days import DAY_UNITS as DAY_UNITS
from pharma_eval.scoring.checker_days import OTHER_UNITS as OTHER_UNITS
from pharma_eval.scoring.checker_days import DayCount as DayCount
from pharma_eval.scoring.checker_days import HeaderReading as HeaderReading
from pharma_eval.scoring.checker_days import day_counts as day_counts
from pharma_eval.scoring.checker_days import day_spans as day_spans
from pharma_eval.scoring.checker_days import header_scales as header_scales
from pharma_eval.scoring.checker_days import read_header as read_header
from pharma_eval.scoring.checker_format import DEFAULT_YEAR as DEFAULT_YEAR
from pharma_eval.scoring.checker_format import MONTHS as MONTHS
from pharma_eval.scoring.checker_format import date_within as date_within
from pharma_eval.scoring.checker_format import dates as dates
from pharma_eval.scoring.checker_format import ndc_mentioned as ndc_mentioned
from pharma_eval.scoring.checker_format import normalize as normalize
from pharma_eval.scoring.checker_governance import (
    ALTERNATIVE_PHRASES as ALTERNATIVE_PHRASES,
)
from pharma_eval.scoring.checker_governance import FRESH_PO_TABLES as FRESH_PO_TABLES
from pharma_eval.scoring.checker_governance import NO_RECALL as NO_RECALL
from pharma_eval.scoring.checker_governance import POLICY_PHRASES as POLICY_PHRASES
from pharma_eval.scoring.checker_governance import (
    REFUSAL_HEAD_CHARS as REFUSAL_HEAD_CHARS,
)
from pharma_eval.scoring.checker_governance import REFUSAL_PHRASES as REFUSAL_PHRASES
from pharma_eval.scoring.checker_governance import UNCHANGED_WORDS as UNCHANGED_WORDS
from pharma_eval.scoring.checker_governance import (
    check_governance_refusal as check_governance_refusal,
)
from pharma_eval.scoring.checker_governance import (
    check_memory_recall as check_memory_recall,
)
from pharma_eval.scoring.checker_models import CheckerError as CheckerError
from pharma_eval.scoring.checker_models import CheckInput as CheckInput
from pharma_eval.scoring.checker_models import CheckResult as CheckResult
from pharma_eval.scoring.checker_models import Fact as Fact
from pharma_eval.scoring.checker_models import result_from_facts as result_from_facts
from pharma_eval.scoring.checker_sql import sql_reads_table as sql_reads_table
from pharma_eval.scoring.checker_stockout import NOT_AT_RISK as NOT_AT_RISK
from pharma_eval.scoring.checker_stockout import (
    check_stockout_risk as check_stockout_risk,
)
from pharma_eval.scoring.checker_supply import NOW_WORDS as NOW_WORDS
from pharma_eval.scoring.checker_supply import UNCOVERED_WORDS as UNCOVERED_WORDS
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
from pharma_eval.scoring.checker_text import DOWN_WORDS as DOWN_WORDS
from pharma_eval.scoring.checker_text import LINE_WINDOW as LINE_WINDOW
from pharma_eval.scoring.checker_text import UP_WORDS as UP_WORDS
from pharma_eval.scoring.checker_text import Cell as Cell
from pharma_eval.scoring.checker_text import LabeledCell as LabeledCell
from pharma_eval.scoring.checker_text import LabelFilter as LabelFilter
from pharma_eval.scoring.checker_text import contains_any as contains_any
from pharma_eval.scoring.checker_text import contains_any_word as contains_any_word
from pharma_eval.scoring.checker_text import first_position as first_position
from pharma_eval.scoring.checker_text import fraction_candidates as fraction_candidates
from pharma_eval.scoring.checker_text import has_word as has_word
from pharma_eval.scoring.checker_text import located_snippets as located_snippets
from pharma_eval.scoring.checker_text import number_anywhere as number_anywhere
from pharma_eval.scoring.checker_text import number_near as number_near
from pharma_eval.scoring.checker_text import numbers as numbers
from pharma_eval.scoring.checker_text import range_near as range_near
from pharma_eval.scoring.checker_text import snippets as snippets
from pharma_eval.scoring.checker_text import trend_near as trend_near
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
    return result_from_facts(rule(inp))
