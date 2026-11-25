from __future__ import annotations

from pathlib import Path

import pytest

from pharma_eval.agent import cli
from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import QuestionSetError, load_questions
from pharma_eval.scoring.checker import CHECKERS
from pharma_semantic.shared.cli_common import EXIT_CONFIG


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
    holdout = load_questions(root / "eval/questions/holdout.yaml", holdout=True)
    assert holdout.holdout
    assert holdout.version == 1
    assert holdout.questions
    assert all(q.holdout for q in holdout.questions)
    qset = load_questions(root / "eval/questions/questions.yaml", holdout=False)
    assert not qset.holdout
    assert not any(q.holdout for q in qset.questions)
    assert [q.id for q in qset.select(["Q3", "Q1"])] == ["Q3", "Q1"]
    assert len(qset.select(None)) == 14


def test_holdout_file_is_refused_as_eval_or_dev_questions(
    root: Path, tmp_path: Path
) -> None:
    holdout = root / "eval/questions/holdout.yaml"
    with pytest.raises(QuestionSetError, match="is a holdout file"):
        load_questions(holdout, holdout=False)
    with pytest.raises(ConfigError, match="is a holdout file"):
        cli.load_question_files([holdout], [])
    code = cli.main(
        [
            *("dry-run", "--questions", str(holdout), "--question-id", "H1"),
            *("--results-dir", str(tmp_path)),
        ]
    )
    assert code == EXIT_CONFIG
    assert not list(tmp_path.iterdir())


def test_file_without_the_flag_is_refused_as_holdout_questions(root: Path) -> None:
    evals = root / "eval/questions/questions.yaml"
    dev = root / "eval/questions/dev.yaml"
    with pytest.raises(QuestionSetError, match="not a holdout file"):
        load_questions(evals, holdout=True)
    with pytest.raises(ConfigError, match="not a holdout file"):
        cli.load_question_files([evals], [dev])
    # Without an expectation the loader takes the file's own flag.
    assert load_questions(root / "eval/questions/holdout.yaml").holdout
    assert not load_questions(evals).holdout


def test_holdout_flag_and_version_are_validated(tmp_path: Path) -> None:
    entry = "  - {id: X1, category: c, role: FIELD_SALES, question: q, check: c}\n"
    cases = {
        "holdout: yes-please\n": "holdout must be true or false",
        "holdout: true\n": "has no version",
        "holdout: true\nversion: 0\n": "positive integer",
        "version: '2'\n": "positive integer",
        "version: true\n": "positive integer",
    }
    for header, message in cases.items():
        path = tmp_path / "case.yaml"
        path.write_text(header + "questions:\n" + entry)
        with pytest.raises(QuestionSetError, match=message):
            load_questions(path)
    path.write_text("version: 2\nholdout: true\nquestions:\n" + entry)
    assert load_questions(path, holdout=True).version == 2
    path.write_text("questions:\n" + entry)
    assert load_questions(path).version is None


@pytest.mark.parametrize("header", ["version: null\n", "holdout: true\nversion:\n"])
def test_explicit_null_version_is_an_error(tmp_path: Path, header: str) -> None:
    """A version key with no value is a mistake, not "no version". Only a file
    without the version key has no version."""
    entry = "  - {id: X1, category: c, role: FIELD_SALES, question: q, check: c}\n"
    path = tmp_path / "case.yaml"
    path.write_text(header + "questions:\n" + entry)
    with pytest.raises(
        QuestionSetError, match="version must be a positive integer, not None"
    ):
        load_questions(path)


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
