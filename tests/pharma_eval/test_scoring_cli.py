from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.records import Arm, append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.scores import read_scores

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
    checker: share_by_channel
  - id: H2
    category: parity
    role: MARKET_ACCESS
    question: "Holdout question without a key entry"
    check: "anything"
    checker: share_by_channel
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


def test_holdout_run_with_a_key_entry_is_checked(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)  # the default holdout key path now exists
    assert score_main(["check", *args]) == 0
    checks = tmp_path / "B1/checks.jsonl"
    checked = {json.loads(line)["run_id"] for line in checks.read_text().splitlines()}
    assert checked == {"B1_W_Q1_r1", "B1_W_H1_r1"}


def test_holdout_key_with_another_manifest_hash_fails(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _holdout_batch(root, tmp_path, holdout_hash="not-the-eval-hash")
    monkeypatch.chdir(tmp_path)
    holdout_key = tmp_path / "eval/golden/holdout_answers.json"
    assert score_main(["check", *args, "--holdout-key", str(holdout_key)]) == 2
    assert "manifest_hash not-the-eval-hash" in capsys.readouterr().err
    assert not (tmp_path / "B1/checks.jsonl").exists()


# --- human review sample -------------------------------------------------------


def _sample_args(root: Path, results: Path, seed: int) -> list[str]:
    return [
        "sample-human",
        "--results-dir",
        str(results),
        "--seed",
        str(seed),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
        "--grader-dir",
        str(root / "eval/grader"),
    ]


def _csv_rows(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_human_sample_scrubs_catalog_recorded_with_run(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PHARMA_DBX_SEMANTIC_CATALOG", "local_layer")
    record = replace(
        _record("B1_D_Q1_r1", arm=Arm.DATABRICKS),
        final_answer="I read archived_layer.metrics.share and pharma_semantic.tools.",
    )
    append_run(tmp_path / "runs.jsonl", record)
    transcript = tmp_path / record.transcript_path
    transcript.parent.mkdir(parents=True)
    transcript.write_text(
        json.dumps(
            {"catalog_settings": {"PHARMA_DBX_SEMANTIC_CATALOG": "archived_layer"}}
        )
    )

    assert score_main(_sample_args(root, tmp_path, seed=7)) == 0
    [row] = _csv_rows(tmp_path / "human_review.csv")
    assert row["answer"] == "I read [source].metrics.share and [source].tools."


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
    assert score_main(_sample_args(root, tmp_path, seed=7)) == 2
    assert "config error: Expected SQL identifiers" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["check", "grade", "sample-human"])
def test_scoring_refuses_key_for_a_different_manifest(
    command: str,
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
    args = [
        command,
        "--results-dir",
        str(tmp_path),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
    ]
    if command == "sample-human":
        args += ["--seed", "7"]
    if command == "grade":
        args += ["--max-calls", "99"]  # grade refuses to run without a cap
    assert score_main(args) == 2
    assert "manifest_hash" in capsys.readouterr().err
    assert not any(
        (tmp_path / output).exists()
        for output in ("checks.jsonl", "grades.jsonl", "human_review.csv")
    )


@pytest.mark.parametrize("blind", [False, True])
@pytest.mark.parametrize("value", ["0.25", "nan", "unscored"])
def test_scores_requires_a_human_score_from_the_benchmark_scale(
    blind: bool, value: str, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record = _record("B1_W_Q1_r1")
    append_run(tmp_path / "runs.jsonl", record)
    human = tmp_path / "human_review.csv"
    if blind:
        human.write_text(f"review_id,human_score\nR001,{value}\n")
        (tmp_path / "human_review_key.csv").write_text(
            f"review_id,run_id\nR001,{record.run_id}\n"
        )
    else:
        human.write_text(f"run_id,human_score\n{record.run_id},{value}\n")
    output = tmp_path / "scores.csv"
    output.write_text("run_id,score\nprevious,0.5\n")
    # A graded batch: scores refuses a completed run with no grade row.
    (tmp_path / "grades.jsonl").write_text(
        json.dumps({"run_id": record.run_id, "score": 1.0}) + "\n"
    )
    assert (
        score_main(["scores", "--results-dir", str(tmp_path), "--human", str(human)])
        == 2
    )
    assert "human_score must be 0, 0.5 or 1" in capsys.readouterr().err
    assert read_scores(output) == [{"run_id": "previous", "score": "0.5"}]
