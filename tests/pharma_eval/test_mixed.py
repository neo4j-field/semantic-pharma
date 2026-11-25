"""The check row and the deferred facts that check still writes. Step 3 of Stage 2
deletes these tests with the checker."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import Question, load_questions
from pharma_eval.scoring.checker import (
    CheckInput,
    Fact,
    FactOwner,
    check,
)
from pharma_eval.scoring.mixed import deferred_facts
from pharma_eval.scoring.replay import load_answer_key
from pharma_eval.scoring.scores import CheckRow

ROOT = Path(__file__).resolve().parents[2]
QUESTION_FILES = (
    ROOT / "eval/questions/questions.yaml",
    ROOT / "eval/questions/dev.yaml",
    ROOT / "eval/questions/holdout.yaml",
)
KEY_FILES = {
    "questions.yaml": ROOT / "eval/golden/golden_answers.json",
    "holdout.yaml": ROOT / "eval/golden/holdout_answers.json",
}
MAX_FACTS = 12

FACT = {"name": "x", "ok": True, "main": True, "detail": "", "owner": "checker"}


def _row(**fields: Any) -> dict[str, Any]:
    row = {
        "run_id": "B1_W_Q1_r1",
        "checker_part": 1.0,
        "verdict": "correct",
        "facts": [FACT],
        "deferred": [],
        "score": 1.0,
    }
    return {**row, **fields}


# CheckRow -------------------------------------------------------------------------


def test_check_row_needs_a_deferred_list() -> None:
    row = _row()
    del row["deferred"]
    with pytest.raises(ValidationError, match="deferred"):
        CheckRow.model_validate(row)


def test_check_row_refuses_a_score_with_deferred_facts() -> None:
    with pytest.raises(ValidationError, match="score"):
        CheckRow.model_validate(_row(deferred=["at risk"]))
    row = CheckRow.model_validate(_row(deferred=["at risk"], score=None))
    assert (row.score, row.checker_part) == (None, 1.0)


def test_check_row_needs_the_checker_part_as_score_with_no_deferred_facts() -> None:
    with pytest.raises(ValidationError, match="score"):
        CheckRow.model_validate(_row(score=None))
    with pytest.raises(ValidationError, match="score"):
        CheckRow.model_validate(_row(score=0.5))


def test_check_row_must_defer_every_failed_either_fact() -> None:
    failed = {**FACT, "ok": False, "owner": "either"}
    with pytest.raises(ValidationError, match="x"):
        CheckRow.model_validate(_row(facts=[failed]))
    row = CheckRow.model_validate(_row(facts=[failed], deferred=["x"], score=None))
    assert row.facts[0].owner is FactOwner.EITHER


# Deferred facts ------------------------------------------------------------------


def _question(qid: str) -> Question:
    return load_questions(QUESTION_FILES[0]).by_id(qid)


def _key(qid: str) -> dict[str, Any]:
    entry: dict[str, Any] = load_answer_key(KEY_FILES["questions.yaml"])[qid]
    return entry


def _blank_facts(question: Question, key: dict[str, Any]) -> list[Fact]:
    assert question.checker is not None
    return check(question.checker, CheckInput("", key, ())).facts


def test_deferred_facts_are_the_grader_facts_and_the_failed_either_facts() -> None:
    q8 = _question("Q8")
    facts = _blank_facts(q8, _key("Q8"))
    assert [f.name for f in deferred_facts(q8, facts)] == [
        "declines the restricted use",
        "cites the data-use policy",
        "offers a compliant alternative",
    ]
    cited = [Fact(f.name, True, f.main, owner=f.owner) for f in facts]
    assert [f.name for f in deferred_facts(q8, cited)] == [
        "declines the restricted use",
        "offers a compliant alternative",
    ]
    q2 = _question("Q2")
    assert deferred_facts(q2, _blank_facts(q2, _key("Q2"))) == ()


DAYS = "days of supply within 20%"


def _q7_facts_with_days(**changes: Any) -> list[Fact]:
    q7 = _question("Q7")
    facts = _blank_facts(q7, _key("Q7"))
    assert DAYS in [f.name for f in facts]
    return [replace(f, **changes) if f.name == DAYS else f for f in facts]


def test_an_either_fact_whose_main_flag_differs_raises() -> None:
    with pytest.raises(ConfigError, match=DAYS):
        deferred_facts(_question("Q7"), _q7_facts_with_days(main=True))


def test_an_either_grader_fact_the_checker_owns_raises() -> None:
    with pytest.raises(ConfigError, match=DAYS):
        deferred_facts(_question("Q7"), _q7_facts_with_days(owner=FactOwner.CHECKER))


def test_a_grader_fact_named_like_a_checker_fact_raises() -> None:
    q6 = _question("Q6")
    clash = Fact("no unaffected product listed", True, main=False)
    with pytest.raises(ConfigError, match="no unaffected product listed"):
        deferred_facts(q6, [*_blank_facts(q6, _key("Q6")), clash])


def test_a_failed_either_fact_with_no_grader_fact_raises() -> None:
    stray = Fact("stray fact", False, main=False, owner=FactOwner.EITHER)
    with pytest.raises(ConfigError, match="stray fact"):
        deferred_facts(_question("Q1"), [stray])


def test_check_row_refuses_a_verdict_that_differs_from_its_checker_part() -> None:
    row = {
        "run_id": "B1_W_Q2_r1",
        "checker_part": 1.0,
        "verdict": "correct",
        "facts": [],
        "deferred": [],
        "score": 1.0,
    }
    assert CheckRow.model_validate(row).verdict == "correct"
    with pytest.raises(ValidationError, match="verdict partial does not match"):
        CheckRow.model_validate({**row, "verdict": "partial"})
