from __future__ import annotations

from pathlib import Path

import pytest

from pharma_eval.questions import QuestionSetError, load_questions
from pharma_eval.scoring.checker import CHECKERS


def test_eval_set_has_fourteen_questions(root: Path) -> None:
    qset = load_questions(root / "eval/questions/questions.yaml")
    assert [q.id for q in qset.questions] == [f"Q{i}" for i in range(1, 15)]
    assert qset.as_of
    for q in qset.questions:
        assert q.check and q.question and q.platforms
        assert q.checker is None or q.checker in CHECKERS


def test_eval_set_uses_databricks_names(root: Path) -> None:
    text = (root / "eval/questions/questions.yaml").read_text(encoding="utf-8")
    body = [ln for ln in text.lower().splitlines() if not ln.lstrip().startswith("#")]
    assert not any("snowflake" in ln or "ref_db" in ln for ln in body)


def test_dev_set_is_separate(root: Path) -> None:
    dev = load_questions(root / "eval/questions/dev.yaml")
    evals = load_questions(root / "eval/questions/questions.yaml")
    eval_texts = {q.question.lower() for q in evals.questions}
    assert dev.questions
    assert not {q.id for q in dev.questions} & {q.id for q in evals.questions}
    assert all(q.question.lower() not in eval_texts for q in dev.questions)


def test_holdout_flag_and_select(root: Path) -> None:
    qset = load_questions(root / "eval/questions/questions.yaml", holdout=True)
    assert all(q.holdout for q in qset.questions)
    assert [q.id for q in qset.select(["Q3", "Q1"])] == ["Q3", "Q1"]
    assert len(qset.select(None)) == 14


def test_bad_files_are_rejected(tmp_path: Path) -> None:
    bad = tmp_path / "bad.yaml"
    bad.write_text(
        "questions:\n  - {id: X1, category: c, role: NOBODY, question: q, check: c}\n"
    )
    with pytest.raises(QuestionSetError):
        load_questions(bad)
    dup = tmp_path / "dup.yaml"
    entry = "  - {id: X1, category: c, role: FIELD_SALES, question: q, check: c}\n"
    dup.write_text("questions:\n" + entry + entry)
    with pytest.raises(QuestionSetError):
        load_questions(dup)
    tags = tmp_path / "tags.yaml"
    tags.write_text(
        "questions:\n  - {id: X1, category: c, role: FIELD_SALES, question: q, "
        "check: c, policy_tags: [POL-XX-99]}\n"
    )
    with pytest.raises(QuestionSetError):
        load_questions(tags)
