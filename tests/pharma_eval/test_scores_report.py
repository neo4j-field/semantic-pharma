from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.cli import main as eval_main
from pharma_eval.records import SCORES_COLUMNS, Arm, Role, RunRecord
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.report import bootstrap_ci, build_report, paired_difference
from pharma_eval.scoring.scores import (
    INFRA_VERDICT,
    ScoreInputs,
    final_score,
    latest_runs,
    read_scores,
    write_scores,
)


def _record(
    run_id: str, *, arm: Arm = Arm.WAREHOUSE, qid: str = "Q1", infra: str | None = None
) -> RunRecord:
    return RunRecord(
        run_id=run_id,
        batch="B1",
        arm=arm,
        question_id=qid,
        category="commercial",
        role=Role.FIELD_SALES,
        replicate=1,
        holdout=False,
        model="claude-opus-5-5",
        manifest_hash="abc",
        layer_snapshot="none",
        started_at="2026-11-01T12:00:00+00:00",
        latency_s=10.0,
        model_turns=3,
        tool_calls=2,
        sql_queries=1,
        sql_errors=0,
        genie_calls=0,
        genie_sql_statements=0,
        cost_usd=0.1,
        compute_usd=None,
        final_answer="answer",
        transcript_path=f"transcripts/{run_id}.json",
        raw_path=f"raw/{run_id}.jsonl",
        infra_error=infra,
    )


def _empty() -> ScoreInputs:
    return ScoreInputs(checks={}, grades={}, audits={}, human={})


def test_final_score_priority() -> None:
    assert final_score(1.0, 0.0, 0.5) == 0.5
    assert final_score(1.0, 0.0, None) == 1.0
    assert final_score(None, 0.0, None) == 0.0
    assert final_score(None, None, None) is None


def test_latest_run_wins() -> None:
    first = _record("r1", infra="LLMError: x")
    second = _record("r1")
    assert latest_runs([first, second]) == [second]


def test_scores_csv_columns_and_verdicts(tmp_path: Path) -> None:
    inputs = ScoreInputs(
        checks={"a": {"score": 0.0}},
        grades={"b": {"score": 0.5}},
        audits={"a": {"violation_count": 2, "checks": 3, "blocked": 1}},
        human={},
    )
    path = tmp_path / "scores.csv"
    records = [_record("a"), _record("b"), _record("c", infra="OSError: x")]
    write_scores(path, records, inputs)
    with path.open(newline="") as handle:
        header = next(csv.reader(handle))
    assert tuple(header) == SCORES_COLUMNS
    rows = {r["run_id"]: r for r in read_scores(path)}
    assert rows["a"]["verdict"] == "incorrect"
    assert rows["a"]["governance_violations"] == "2"
    assert rows["b"]["verdict"] == "partial"
    assert rows["c"]["verdict"] == INFRA_VERDICT
    assert rows["c"]["score"] == ""
    assert rows["a"]["holdout"] == "false"


def test_bootstrap_is_seeded() -> None:
    values = [0.0, 0.5, 1.0, 1.0, 0.5]
    first = bootstrap_ci(values, n_boot=500, seed=3)
    assert first == bootstrap_ci(values, n_boot=500, seed=3)
    mean, low, high = first
    assert mean == pytest.approx(0.6)
    assert low <= mean <= high
    assert bootstrap_ci([0.5]) == (0.5, 0.5, 0.5)


def _row(arm: str, question: str, score: float, replicate: int = 1) -> dict[str, Any]:
    return {
        "agent": arm,
        "question": question,
        "category": "commercial",
        "score": str(score),
        "verdict": "",
        "holdout": "false",
        "governance_violations": "0",
        "blocked": "0",
        "cost_usd": "0.1",
        "latency_s": "10",
        "model_turns": "3",
        "replicate": str(replicate),
    }


def test_paired_difference_uses_shared_questions() -> None:
    a = [_row("N", "Q1", 1.0), _row("N", "Q2", 1.0), _row("N", "Q3", 1.0)]
    b = [_row("W", "Q1", 0.0), _row("W", "Q2", 0.5)]
    est = paired_difference(a, b, n_boot=200, seed=0)
    assert est.questions == 2
    assert est.mean == pytest.approx(0.75)


def test_report_sections() -> None:
    rows = [
        _row(arm, q, s, rep)
        for arm, s in (("W", 0.5), ("N", 1.0))
        for q in ("Q1", "Q2")
        for rep in (1, 2)
    ]
    rows.append({**_row("W", "Q1", 0.0), "score": "", "verdict": INFRA_VERDICT})
    text = build_report(rows, n_boot=100, infra_attempts={"W": 2})
    for heading in (
        "## Eval questions",
        "Paired by question",
        "By category",
        "## Governance and cost",
        "## Early and late replicates",
        "## Infra failures",
    ):
        assert heading in text
    assert "| N - W | 2 | 0.500" in text
    assert "| W | 5 | 1 | 1 |" in text


def test_scoring_cli_end_to_end(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(root)
    assert eval_main(["dry-run", "--results-dir", str(tmp_path)]) == 0
    dev = str(root / "eval/questions/dev.yaml")
    assert (
        score_main(["audit", "--results-dir", str(tmp_path), "--questions", dev]) == 0
    )
    assert (tmp_path / "audit.jsonl").exists()
    human = tmp_path / "human.csv"
    run_id = json.loads((tmp_path / "runs.jsonl").read_text().splitlines()[0])["run_id"]
    human.write_text(f"run_id,human_score\n{run_id},1\n")
    assert (
        score_main(["scores", "--results-dir", str(tmp_path), "--human", str(human)])
        == 0
    )
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert rows[run_id]["score"] == "1.0"
    assert rows[run_id]["verdict"] == "correct"
    out = tmp_path / "report.md"
    args = [
        "report",
        "--results-dir",
        str(tmp_path),
        "--n-boot",
        "50",
        "--out",
        str(out),
    ]
    assert score_main(args) == 0
    assert "## Governance and cost" in out.read_text()
    missing = tmp_path / "missing"
    assert score_main(["check", "--results-dir", str(missing)]) == 2
