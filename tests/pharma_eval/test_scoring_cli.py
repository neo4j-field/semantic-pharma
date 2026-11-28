from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.scoring_files import load_key_with_manifest

from .scores_fixtures import _record

# --- holdout key ---------------------------------------------------------------

HOLDOUT_YAML = """\
as_of: "2026-09-30"
questions:
  - id: H1
    category: parity
    role: MARKET_ACCESS
    question: "Holdout share question"
    check: "share per channel"
  - id: H2
    category: parity
    role: MARKET_ACCESS
    question: "Holdout question without a key entry"
    check: "anything"
"""


def _holdout_batch(root: Path, tmp_path: Path, *, holdout_hash: str) -> list[str]:
    """A batch with one eval run (Q1) and holdout runs H1 and H2, plus the key
    files. Returns the score_main arguments that name them."""
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    key = tmp_path / "golden_answers.json"
    key.write_text(json.dumps(golden))
    holdout_key = tmp_path / "eval/golden/holdout_answers.json"
    holdout_key.parent.mkdir(parents=True)
    holdout_key.write_text(
        json.dumps(
            {"manifest_hash": holdout_hash, "answers": {"H1": golden["answers"]["Q1"]}}
        )
    )
    questions = tmp_path / "holdout.yaml"
    questions.write_text(HOLDOUT_YAML)
    results = tmp_path / "B1"
    append_run(results / "runs.jsonl", _record("B1_W_Q1_r1"))
    for qid in ("H1", "H2"):
        record = replace(_record(f"B1_W_{qid}_r1", qid=qid), holdout=True)
        append_run(results / "runs.jsonl", record)
    return [
        "--results-dir",
        str(results),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--questions",
        str(questions),
        "--key",
        str(key),
    ]


def test_holdout_key_with_another_manifest_hash_fails(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _holdout_batch(root, tmp_path, holdout_hash="not-the-eval-hash")
    monkeypatch.chdir(tmp_path)
    holdout_key = tmp_path / "eval/golden/holdout_answers.json"

    def unexpected_grader(_args: object) -> None:
        pytest.fail("the manifest check must precede grader setup")

    monkeypatch.setattr(score_cli, "_grader", unexpected_grader)
    grade = ["grade", *args, "--holdout-key", str(holdout_key), "--max-calls", "99"]
    assert score_main(grade) == 2
    assert "manifest_hash not-the-eval-hash" in capsys.readouterr().err
    assert not (tmp_path / "B1/grades.jsonl").exists()


# --- grade refusals ----------------------------------------------------------


def _grade_args(root: Path, results: Path) -> list[str]:
    return [
        "grade",
        "--results-dir",
        str(results),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
        "--max-calls",  # grade refuses to run without a cap
        "99",
    ]


def test_invalid_archived_resource_settings_are_cli_config_errors(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    record = _record("B1_W_Q1_r1")
    append_run(tmp_path / "runs.jsonl", record)
    transcript = tmp_path / record.transcript_path
    transcript.parent.mkdir(parents=True)
    transcript.write_text(
        json.dumps(
            {"catalog_settings": {"PHARMA_DBX_SEMANTIC_CATALOG": "invalid/catalog"}}
        )
    )
    assert score_main(_grade_args(root, tmp_path)) == 2
    assert "config error: Expected SQL identifiers" in capsys.readouterr().err


def test_scoring_refuses_key_for_a_different_manifest(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    record = replace(_record("B1_W_Q1_r1"), manifest_hash="1" * 64)
    append_run(tmp_path / "runs.jsonl", record)

    def unexpected_grader(_args: object) -> None:
        pytest.fail("the manifest check must precede grader setup")

    monkeypatch.setattr(score_cli, "_grader", unexpected_grader)
    assert score_main(_grade_args(root, tmp_path)) == 2
    assert "manifest_hash" in capsys.readouterr().err
    assert not (tmp_path / "grades.jsonl").exists()


KEY_TEXT = "KEY-TEXT-7"
GOOD = {"Q1": {"answer": KEY_TEXT}, "H6": {"answer": None}}


@pytest.mark.parametrize(
    ("document", "named"),
    [
        ({"answers": GOOD | {"H7": None}}, "['H7']"),
        ({"answers": GOOD | {"H8": {"answr": KEY_TEXT}}}, "['H8']"),
        ({"answers": GOOD | {"H9": KEY_TEXT}}, "['H9']"),
        ({"answer": GOOD}, "['answers']"),
    ],
)
def test_a_bad_key_is_a_config_error_with_no_key_values(
    tmp_path: Path, document: dict[str, object], named: str
) -> None:
    """A null answer loads as None. A bad entry never shows a key value."""
    path = tmp_path / "key.json"
    path.write_text(json.dumps({"manifest_hash": "h", "answers": GOOD}))
    assert load_key_with_manifest(path) == ({"Q1": KEY_TEXT, "H6": None}, "h")
    path.write_text(json.dumps(document))
    with pytest.raises(ConfigError) as caught:
        load_key_with_manifest(path)
    assert str(path) in (message := str(caught.value)) and named in message
    assert "Q1" not in message and KEY_TEXT not in message
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
