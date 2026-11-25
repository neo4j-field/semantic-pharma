"""pharma-score holdout-audit checks the holdout runs of a batch.

It exits 0 on a pass, 1 on a failed audit and 2 on a config error. Its output
names runs, question ids and files, never a key value or a question text. Every
batch here is synthetic.
"""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.records import RunRecord, append_run
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.scores import ScoreInputs, read_scores, write_scores
from pharma_eval.scoring.sql_facts import SqlCap

from .scores_fixtures import _record, _write_key

EVAL_ID, HOLD_ID = "B1_W_Q1_r1", "B1_W_H1_r1"
PUBLIC_Q = "Across all regions how many units shipped last quarter in total"
HOLD_Q = "Across all regions how many units shipped last quarter to zebra pharmacies"
HOLD_CHECK = "Names the violet capsule order total for each zebra pharmacy"
SHARED_VALUE = "shared-answer"
HOLD_VALUES = ("zqvault-secret", "98765")
LEAKS = (*HOLD_VALUES, HOLD_Q, HOLD_CHECK, "violet capsule order total")

EVAL_YAML = f"""\
as_of: "2026-09-30"
questions:
  - id: Q1
    category: parity
    role: MARKET_ACCESS
    question: "{PUBLIC_Q}"
    check: "Gives one unit count"
"""

HOLDOUT_YAML = f"""\
as_of: "2026-09-30"
holdout: true
version: 1
questions:
  - id: H1
    category: parity
    role: MARKET_ACCESS
    question: "{HOLD_Q}"
    check: "{HOLD_CHECK}"
"""

H2_YAML = """\
  - id: H2
    category: parity
    role: MARKET_ACCESS
    question: "Which depot ships the most units to the zebra pharmacies"
    check: "Names one depot"
"""


def _files(results: Path, record: RunRecord, text: str) -> None:
    """The transcript and raw log a run record points at."""
    for rel in (record.transcript_path, record.raw_path):
        (results / rel).parent.mkdir(parents=True, exist_ok=True)
        (results / rel).write_text(json.dumps({"messages": [text]}))


def _batch(tmp_path: Path, *, eval_text: str = PUBLIC_Q) -> list[str]:
    """A clean batch: one eval run and one holdout run, scored and reported."""
    (tmp_path / "eval.yaml").write_text(EVAL_YAML)
    (tmp_path / "holdout.yaml").write_text(HOLDOUT_YAML)
    key = _write_key(tmp_path / "eval_key.json", {"Q1": {"value": SHARED_VALUE}})
    hold_key = _write_key(
        tmp_path / "holdout_key.json",
        {"H1": {"value": HOLD_VALUES[0], "total": 98765, "same": SHARED_VALUE}},
    )
    results = tmp_path / "B1"
    q1 = _record(EVAL_ID, qid="Q1")
    h1 = replace(_record(HOLD_ID, qid="H1"), holdout=True)
    for record in (q1, h1):
        append_run(results / "runs.jsonl", record)
    _files(results, q1, eval_text)
    _files(results, h1, f"{HOLD_Q} {HOLD_VALUES[0]}")
    inputs = ScoreInputs(
        caps={EVAL_ID: SqlCap(None), HOLD_ID: SqlCap(None)},
        grades={EVAL_ID: {"score": 1.0}, HOLD_ID: {"score": 1.0}},
        audits={},
    )
    write_scores(results / "scores.csv", [q1, h1], inputs)
    (results / "report.md").write_text(f"# Report\n\nHoldout run {HOLD_ID} of H1.\n")
    return [
        "holdout-audit",
        "--results-dir",
        str(results),
        "--questions",
        str(tmp_path / "eval.yaml"),
        "--questions",
        str(tmp_path / "holdout.yaml"),
        "--key",
        str(key),
        "--holdout-key",
        str(hold_key),
    ]


def _run(
    args: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[int, str, str]:
    """The exit code, stdout and stderr. No stream ever holds holdout content."""
    monkeypatch.chdir(Path(args[2]).parent)
    code = score_main(args)
    out = capsys.readouterr()
    for leak in LEAKS:
        assert leak not in out.out + out.err
    return code, out.out, out.err


def _audit(
    args: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[int, str]:
    """The exit code and stdout."""
    code, out, _ = _run(args, capsys, monkeypatch)
    return code, out


def _edit_scores(results: Path, run_id: str, column: str, value: str) -> None:
    rows = read_scores(results / "scores.csv")
    for row in rows:
        if row["run_id"] == run_id:
            row[column] = value
    with (results / "scores.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _rewrite_runs(results: Path, *records: RunRecord) -> None:
    (results / "runs.jsonl").unlink()
    for record in records:
        append_run(results / "runs.jsonl", record)


@pytest.mark.parametrize("eval_text", [PUBLIC_Q, f"{SHARED_VALUE} and {PUBLIC_Q}"])
def test_a_clean_batch_passes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    eval_text: str,
) -> None:
    # A shared key value and the public question's shingles are not holdout-only.
    code, out = _audit(_batch(tmp_path, eval_text=eval_text), capsys, monkeypatch)
    assert code == 0
    assert out.splitlines()[-1] == "PASS"


def test_report_md_is_required_without_before_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "B1" / "report.md").unlink()
    assert _audit(args, capsys, monkeypatch)[0] == 2
    code, out = _audit([*args, "--before-report"], capsys, monkeypatch)
    assert code == 0
    assert "report.md: skipped (--before-report)" in out


@pytest.mark.parametrize("name", ["scores.csv", "runs.jsonl"])
def test_scores_csv_and_runs_jsonl_are_always_required(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "B1" / name).unlink()
    assert _audit([*args, "--before-report"], capsys, monkeypatch)[0] == 2


@pytest.mark.parametrize("drop", ["--holdout-key", "holdout.yaml"])
def test_a_missing_key_or_holdout_questions_file_is_a_config_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    drop: str,
) -> None:
    args = _batch(tmp_path)
    if drop == "--holdout-key":
        args = args[:-2]
    else:
        (tmp_path / "holdout.yaml").unlink()
    assert _audit(args, capsys, monkeypatch)[0] == 2


def test_a_holdout_question_with_no_key_entry_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "holdout.yaml").write_text(HOLDOUT_YAML + H2_YAML)
    code, _, err = _run(args, capsys, monkeypatch)
    assert code == 2
    assert "only in the holdout questions ['H2'], only in the holdout key []" in err
    assert "depot" not in err


def test_a_holdout_key_entry_with_no_question_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    _write_key(
        tmp_path / "holdout_key.json",
        {"H1": {"value": HOLD_VALUES[0]}, "H2": {"value": "other-holdout-value"}},
    )
    code, _, err = _run(args, capsys, monkeypatch)
    assert code == 2
    assert "only in the holdout questions [], only in the holdout key ['H2']" in err
    assert "other-holdout-value" not in err


@pytest.mark.parametrize(
    "case",
    [
        (False, False, HOLD_ID, "holdout question id, run not flagged holdout"),
        (True, True, EVAL_ID, "run flagged holdout, id not in the holdout"),
    ],
)
def test_a_holdout_flag_mismatch_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[bool, bool, str, str],
) -> None:
    q1_holdout, h1_holdout, run_id, direction = case
    args = _batch(tmp_path)
    results = tmp_path / "B1"
    _rewrite_runs(
        results,
        replace(_record(EVAL_ID, qid="Q1"), holdout=q1_holdout),
        replace(_record(HOLD_ID, qid="H1"), holdout=h1_holdout),
    )
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"runs.jsonl: runs ['{run_id}']: {direction}" in out


def test_a_scores_csv_holdout_column_that_does_not_match_the_run_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    _edit_scores(tmp_path / "B1", HOLD_ID, "holdout", "false")
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"scores.csv: run {HOLD_ID}: holdout column does not match" in out
