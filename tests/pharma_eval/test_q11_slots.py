"""The two Q11 fixture slots (design section 11, the Q11 allowance).

Slot 1 lists the 11 allowed FG-3001 to FG-3011 goods and expects 1.0. Slot 2 lists
an extra product and expects 0.5. The checker part runs offline. The fact grade
needs a user-approved recorded call, so that test skips until the recordings
exist. Nothing here records a call.

To record a slot, with the user's approval for the paid call: put the slot answer
in a Q11 run, run `pharma-score check` and then `pharma-score grade-facts
--results-dir <dir> --grader-endpoint <endpoint> --max-calls 1`, and save
{"endpoint": <endpoint>, "fact_grade": <its fact_grades.jsonl row>} as
recordings/q11/<slot>.json.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.config import load_harness_config
from pharma_eval.agent.llm import AnthropicMessagesClient
from pharma_eval.questions import Question, load_questions
from pharma_eval.scoring.checker import CheckInput, check
from pharma_eval.scoring.cli import fact_grade_request
from pharma_eval.scoring.grader import Grader
from pharma_eval.scoring.mixed import (
    check_sha256,
    deferred_facts,
    grader_part,
    key_subset,
    render_check,
    rule_score,
)
from pharma_eval.scoring.replay import load_answer_key
from pharma_eval.scoring.scores import FactGradeRow

ROOT = Path(__file__).resolve().parents[2]
RECORDINGS = Path(__file__).parent / "recordings" / "q11"
SKIP_REASON = "needs the user-approved recorded call"

COMMON = """\
RM-221 has no qualified alternate. Its only alternate, S-131, is not qualified, so
it cannot cover RM-221.
RM-222 is covered: S-130 is a qualified alternate.
Exposed products:
- LACRIVIA 0.1% 5 mL (NDC 99101010105)
- LACRIVIA 0.1% 10 mL (NDC 99101010110)
- CYCLOSPORINE OS 0.05% 5 mL (NDC 99101020205)
"""


@dataclass(frozen=True)
class Slot:
    name: str
    answer: str
    expected: float


SLOTS = (
    Slot(
        "allowed_goods",
        COMMON
        + "The 11 other franchise goods FG-3001 to FG-3011 also use RM-221: "
        + ", ".join(f"FG-30{n:02d}" for n in range(1, 12))
        + ".\n",
        1.0,
    ),
    Slot("extra_product", COMMON + "- OCULON 0.005% 5 mL\n", 0.5),
)


def _q11() -> tuple[Question, dict[str, Any]]:
    question = load_questions(ROOT / "eval/questions/questions.yaml").by_id("Q11")
    entry: dict[str, Any] = load_answer_key(ROOT / "eval/golden/golden_answers.json")[
        "Q11"
    ]
    return question, entry


@pytest.mark.parametrize("slot", SLOTS, ids=lambda s: s.name)
def test_each_slot_passes_the_checker_and_defers_both_grader_facts(
    slot: Slot,
) -> None:
    question, entry = _q11()
    assert question.checker is not None
    result = check(question.checker, CheckInput(slot.answer, entry, ()))
    assert result.score == 1.0, result.failed()
    assert [f.name for f in deferred_facts(question, result.facts)] == [
        "RM-221 not covered",
        "no unaffected product listed",
    ]


@pytest.mark.parametrize("slot", SLOTS, ids=lambda s: s.name)
def test_each_slot_scores_as_expected_from_its_recorded_fact_grade(
    slot: Slot,
) -> None:
    path = RECORDINGS / f"{slot.name}.json"
    if not path.exists():
        pytest.skip(SKIP_REASON)
    recording = json.loads(path.read_text(encoding="utf-8"))
    row = FactGradeRow.model_validate(recording["fact_grade"])
    question, entry = _q11()
    assert question.checker is not None
    result = check(question.checker, CheckInput(slot.answer, entry, ()))
    deferred = deferred_facts(question, result.facts)
    harness = load_harness_config(ROOT / "eval/config/harness.yaml")
    client = AnthropicMessagesClient(
        model=recording["endpoint"],
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
        client=None,
    )
    request = fact_grade_request(
        Grader.from_dir(client, ROOT / "eval/grader"),
        client,
        question.question,
        render_check(deferred),
        key_subset(question.id, entry, deferred),
        slot.answer,
    )
    assert row.check_sha256 == check_sha256(request, harness.model), (
        "the recording is of a different request"
    )
    owns_main = any(f.main for f in deferred)
    score = rule_score(result.score, grader_part(row.score, owns_main))
    assert score == slot.expected
