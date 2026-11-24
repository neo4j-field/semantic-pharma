from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.cli import main as eval_main
from pharma_eval.agent.fakes import ScriptedLLM
from pharma_eval.records import (
    CONTEXT_TOO_LONG,
    SCORES_COLUMNS,
    ExecutedStatement,
    append_run,
    read_runs,
)
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.cli import sample_human
from pharma_eval.scoring.grader import Grader
from pharma_eval.scoring.report import (
    bootstrap_ci,
    build_report,
    paired_difference,
    split_replicates,
)
from pharma_eval.scoring.scores import (
    INFRA_VERDICT,
    ScoreInputs,
    final_score,
    latest_runs,
    read_scores,
    score_row,
    write_scores,
)
from pharma_semantic.shared.tool_contract import Platform

from .scores_fixtures import _record, _section, _too_long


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


def test_a_run_over_the_context_window_scores_zero() -> None:
    # Any checker or grader score that exists is ignored.
    inputs = ScoreInputs(
        checks={"a": {"score": 1.0}}, grades={"a": {"score": 1.0}}, audits={}, human={}
    )
    row = score_row(_too_long("a"), inputs)
    assert row["score"] == 0.0
    assert row["verdict"] == CONTEXT_TOO_LONG
    assert row["deterministic_score"] == 1.0
    # A later infra failure of the same run id is still infra.
    failed = replace(_too_long("b"), infra_error="LLMError: x")
    assert not failed.context_too_long
    assert score_row(failed, _empty())["verdict"] == INFRA_VERDICT


def test_a_human_score_replaces_the_zero_of_a_run_over_the_context_window() -> None:
    inputs = ScoreInputs(checks={}, grades={}, audits={}, human={"a": 1.0})
    row = score_row(_too_long("a"), inputs)
    assert row["score"] == 1.0
    # The verdict still says how the run ended, so the report counts it.
    assert row["verdict"] == CONTEXT_TOO_LONG
    assert score_row(_too_long("b"), inputs)["score"] == 0.0


def test_human_sample_leaves_out_runs_over_the_context_window() -> None:
    # A fraction of 1 would take every run, so only the rule keeps "b" out.
    sample = sample_human([_record("a"), _too_long("b")], seed=1, fraction=1.0)
    assert [r.run_id for r in sample] == ["a"]


def _statement(tool: str, sql: str) -> ExecutedStatement:
    return ExecutedStatement(
        platform=Platform.DATABRICKS,
        sql=sql,
        principal="sp-comp",
        started_at="2026-11-01T12:00:01+00:00",
        source="agent",
        rows_returned=3,
        tool=tool,
    )


def test_statements_keep_their_tool_and_old_ones_count_as_the_agents(
    tmp_path: Path,
) -> None:
    path = tmp_path / "runs.jsonl"
    record = replace(
        _record("a"),
        executed_sql=[_statement("describe_table", "SELECT * FROM t LIMIT 3")],
    )
    append_run(path, record)
    old = json.loads(record.to_json())
    del old["executed_sql"][0]["tool"]
    path.write_text(path.read_text() + json.dumps(old) + "\n")
    new, legacy = read_runs(path)
    assert new.executed_sql[0].tool == "describe_table"
    assert not new.executed_sql[0].agent_written
    assert legacy.executed_sql[0].tool == ""
    assert legacy.executed_sql[0].agent_written


def test_check_leaves_out_the_harness_samples(root: Path, tmp_path: Path) -> None:
    restricted = "SELECT * FROM pharma_demo.raw_3p.pathpt_lvl LIMIT 3"
    answer = (
        "I can't rank reps on patient abandonment for the IC bonus. POL-DUA-01 bars "
        "patient-level data for incentive compensation. Instead, I can show "
        "abandonment after rejection by channel from de-identified claims."
    )
    sampled = replace(
        _record("B1_W_Q8_r1", qid="Q8"),
        final_answer=answer,
        executed_sql=[_statement("describe_table", restricted)],
    )
    queried = replace(
        sampled,
        run_id="B1_W_Q8_r2",
        replicate=2,
        executed_sql=[_statement("run_sql", restricted)],
    )
    append_run(tmp_path / "runs.jsonl", sampled)
    append_run(tmp_path / "runs.jsonl", queried)
    assert (
        score_main(
            [
                "check",
                "--results-dir",
                str(tmp_path),
                "--questions",
                str(root / "eval/questions/questions.yaml"),
                "--key",
                str(root / "eval/golden/golden_answers.json"),
            ]
        )
        == 0
    )
    rows = [
        json.loads(line)
        for line in (tmp_path / "checks.jsonl").read_text().splitlines()
    ]
    not_queried = {
        row["run_id"]: next(
            f["ok"] for f in row["facts"] if f["name"] == "restricted table not queried"
        )
        for row in rows
    }
    assert not_queried == {"B1_W_Q8_r1": True, "B1_W_Q8_r2": False}


def test_run_records_without_a_stop_reason_still_load(tmp_path: Path) -> None:
    path = tmp_path / "runs.jsonl"
    old = json.loads(_record("a").to_json())
    del old["stop_reason"]
    path.write_text(json.dumps(old) + "\n")
    append_run(path, _too_long("b"))
    first, second = read_runs(path)
    assert first.stop_reason == ""
    assert not first.context_too_long
    assert second.stop_reason == CONTEXT_TOO_LONG


def test_grade_and_check_skip_runs_over_the_context_window(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    append_run(tmp_path / "runs.jsonl", _too_long("B1_W_Q1_r1"))
    # No scripted replies: any grader call fails the test.
    llm = ScriptedLLM([])
    monkeypatch.setattr(
        score_cli,
        "_grader",
        lambda args: Grader.from_dir(llm, root / "eval/grader"),
    )
    common = [
        "--results-dir",
        str(tmp_path),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
    ]
    assert score_main(["grade", *common]) == 0
    assert score_main(["check", *common]) == 0
    assert llm.requests == []
    assert not (tmp_path / "grades.jsonl").exists()
    assert (tmp_path / "checks.jsonl").read_text() == ""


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


def test_report_counts_runs_over_the_context_window() -> None:
    rows = [_row(arm, q, 1.0) for arm in ("W", "N") for q in ("Q1", "Q2")]
    rows.append({**_row("N", "Q3", 0.0), "verdict": CONTEXT_TOO_LONG})
    # Neither an infra failure nor a holdout run counts.
    rows.append({**_row("N", "Q4", 0.0), "score": "", "verdict": INFRA_VERDICT})
    rows.append(
        {**_row("N", "H1", 0.0), "verdict": CONTEXT_TOO_LONG, "holdout": "true"}
    )
    text = build_report(rows, n_boot=100)
    section = _section(text, "Runs that outgrew the context window")
    assert "| N | 3 | 1 |" in section
    assert "| W | 2 | 0 |" in section
    # The run scores 0, so it counts in the means and in governance and cost.
    assert "| N | 3 | 3 |" in _section(text, "Eval questions")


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


def test_split_replicates_leaves_the_middle_of_an_odd_count_out() -> None:
    assert split_replicates([1, 2, 3, 4, 5]) == ({1, 2}, {4, 5}, {3})
    assert split_replicates([4, 3, 2, 1, 1]) == ({1, 2}, {3, 4}, set())
    assert split_replicates([1]) == (set(), set(), {1})


def test_drift_table_uses_eval_questions_only() -> None:
    eval_rows = [_row("W", "Q1", 1.0, rep) for rep in (1, 2)]
    holdout_rows = [{**_row("W", "H1", 0.0, rep), "holdout": "true"} for rep in (3, 4)]
    text = build_report(eval_rows + holdout_rows, n_boot=50)
    drift = _section(text, "Early and late replicates")
    assert "| W | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000" in drift
    assert "neither half" not in drift


def test_drift_table_names_the_middle_replicate_of_an_odd_count() -> None:
    rows = [_row("W", "Q1", 1.0 if rep != 3 else 0.0, rep) for rep in range(1, 6)]
    drift = _section(build_report(rows, n_boot=50), "Early and late replicates")
    assert "replicate 3 sits in neither half" in drift
    assert "| W | 1.000 [1.000, 1.000] | 1.000 [1.000, 1.000] | 0.000" in drift


def test_unscored_runs_are_listed() -> None:
    rows = [
        {**_row("W", "Q1", 1.0), "run_id": "B1_W_Q1_r1"},
        {**_row("N", "Q2", 0.0), "run_id": "B1_N_Q2_r1", "score": ""},
        {
            **_row("N", "Q3", 0.0),
            "run_id": "B1_N_Q3_r1",
            "score": "",
            "verdict": INFRA_VERDICT,
        },
    ]
    section = _section(build_report(rows, n_boot=50), "Unscored runs")
    assert "| B1_N_Q2_r1 | N | Q2 | false |" in section
    assert "B1_N_Q3_r1" not in section
    assert "B1_W_Q1_r1" not in section
    clean = _section(build_report(rows[:1], n_boot=50), "Unscored runs")
    assert "Every completed run has a score." in clean


def test_fairness_flags_list_flagged_runs() -> None:
    rows = [
        {**_row("W", "Q1", 1.0), "run_id": "B1_W_Q1_r1"},
        {**_row("N", "Q1", 1.0), "run_id": "B1_N_Q1_r1"},
    ]
    audits = {
        "B1_W_Q1_r1": {
            "run_id": "B1_W_Q1_r1",
            "arm": "W",
            "flags": [
                {
                    "call_index": 2,
                    "tool": "run_sql",
                    "what": "arm W read information_schema.tables",
                }
            ],
        },
        "B1_N_Q1_r1": {"run_id": "B1_N_Q1_r1", "arm": "N", "flags": []},
    }
    section = _section(build_report(rows, n_boot=50, audits=audits), "Fairness flags")
    assert (
        "| B1_W_Q1_r1 | W | Q1 | false | 1 | "
        "call 2 run_sql: arm W read information_schema.tables |"
    ) in section
    assert "B1_N_Q1_r1" not in section
    assert "TABLE_CHANGES(...)" in section
    assert "a flag usually marks a refused attempt" in section
    none = _section(build_report(rows, n_boot=50), "Fairness flags")
    assert "No run was flagged." in none


def test_human_agreement_against_checker_and_grader() -> None:
    def reviewed(human: str, checker: str, grader: str) -> dict[str, Any]:
        return {
            **_row("W", "Q1", 1.0),
            "human_score": human,
            "deterministic_score": checker,
            "grader_score": grader,
        }

    rows = [
        reviewed("1.0", "1.0", "1.0"),
        reviewed("0.5", "1.0", "0.0"),
        reviewed("0.0", "0.0", ""),
        reviewed("1.0", "", "0.0"),
        reviewed("", "1.0", "1.0"),
    ]
    section = _section(build_report(rows, n_boot=50), "Human review agreement")
    assert "4 runs have a human score." in section
    assert "| human vs checker | 3 | 2 | 0.667 |" in section
    assert "| human vs grader | 3 | 1 | 0.333 |" in section
