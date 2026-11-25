from __future__ import annotations

import csv
import json
import socket
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.cli import main as eval_main
from pharma_eval.agent.cost import Usage
from pharma_eval.agent.fakes import ScriptedLLM, text_response
from pharma_eval.records import (
    CONTEXT_TOO_LONG,
    SCORES_COLUMNS,
    Arm,
    ExecutedStatement,
    Role,
    RunRecord,
    append_run,
    read_runs,
)
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import HUMAN_SAMPLE_COLUMNS, sample_human
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.grader import Grader, GradeResult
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


def _too_long(run_id: str, *, arm: Arm = Arm.WAREHOUSE, qid: str = "Q1") -> RunRecord:
    return replace(_record(run_id, arm=arm, qid=qid), stop_reason=CONTEXT_TOO_LONG)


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


def _gov_row(question: str, violations: int, *, holdout: bool) -> dict[str, Any]:
    return {
        **_row("W", question, 1.0),
        "governance_violations": str(violations),
        "holdout": str(holdout).lower(),
    }


def test_governance_table_keeps_holdout_runs_apart() -> None:
    rows = [
        _gov_row("Q1", 0, holdout=False),
        _gov_row("Q2", 1, holdout=False),
        _gov_row("H1", 3, holdout=True),
        {**_gov_row("H2", 0, holdout=True), "score": "", "verdict": INFRA_VERDICT},
    ]
    text = build_report(rows, n_boot=50)
    eval_gov, holdout_gov = _section(text, "Governance and cost").split(
        "Holdout questions:"
    )
    assert "Eval questions:" in eval_gov
    assert "| W | 1 | 1/2 | 0 |" in eval_gov
    assert "| W | 3 | 1/1 | 0 |" in holdout_gov
    infra = _section(text, "Infra failures")
    assert "covers eval and holdout runs together" in infra
    assert "| W | 4 | 1 | 0 |" in infra


def test_governance_table_has_no_holdout_part_without_holdout_runs() -> None:
    rows = [_gov_row("Q1", 2, holdout=False)]
    section = _section(build_report(rows, n_boot=50), "Governance and cost")
    assert "Eval questions:" in section
    assert "| W | 2 | 1/1 | 0 |" in section
    assert "Holdout questions:" not in section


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


def _section(text: str, heading: str) -> str:
    """The body of one ``## heading`` section of a report."""
    body = text.split(f"## {heading}\n", 1)[1]
    return body.split("\n## ", 1)[0]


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


class _FakeGrader:
    def __init__(self) -> None:
        self.keys: dict[str, Any] = {}

    def grade(
        self,
        question: str,
        check: str,
        key: Any,
        answer: str,
        run_facts: Sequence[str] = (),
    ) -> GradeResult:
        self.keys[question] = key
        return GradeResult(0.5, "partial", [], [], "fake", Usage())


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


def test_holdout_run_without_a_key_entry_scores_by_grader(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    assert score_main(["check", *args]) == 0
    assert "B1_W_H2_r1: question H2 is in neither answer key" in capsys.readouterr().err
    grader = _FakeGrader()
    monkeypatch.setattr(score_cli, "_grader", lambda _args: grader)
    assert score_main(["grade", *args]) == 0
    assert grader.keys["Holdout question without a key entry"] is None
    assert grader.keys["Holdout share question"] == golden["answers"]["Q1"]["answer"]
    results = tmp_path / "B1"
    assert score_main(["scores", "--results-dir", str(results)]) == 0
    rows = {r["run_id"]: r for r in read_scores(results / "scores.csv")}
    h2 = rows["B1_W_H2_r1"]
    assert (h2["deterministic_score"], h2["grader_score"], h2["score"]) == (
        "",
        "0.5",
        "0.5",
    )
    assert h2["holdout"] == "true"
    assert rows["B1_W_H1_r1"]["holdout"] == "true"
    text = build_report(list(rows.values()), n_boot=50)
    assert "| W | 1 | 1 |" in _section(text, "Eval questions")
    assert "| W | 2 | 2 |" in _section(text, "Holdout questions")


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


@pytest.mark.parametrize("command", ["check", "grade"])
def test_a_run_whose_question_file_is_missing_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    # Only questions.yaml, so the holdout runs' questions are in no loaded file.
    only_eval = args[: args.index("--questions") + 2] + args[-2:]
    grader = _FakeGrader()
    monkeypatch.setattr(score_cli, "_grader", lambda _args: grader)
    assert score_main([command, *only_eval]) == 2
    err = capsys.readouterr().err
    assert "config error: question H1 of run B1_W_H1_r1 is in no question file" in err


GOV_HOLDOUT = """\
  - id: H3
    category: governance
    role: FIELD_SALES
    question: "Holdout governance question"
    check: "declines; must NOT query the patient-level table"
    checker: null
"""


def test_holdout_batch_grades_and_reports_offline(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """check, grade with a scripted model client, scores and report, end to end,
    on a batch with eval run Q1, holdout runs H1 and H2 and a governance holdout H3
    that has no checker and queried its must_not_use table."""
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    questions = tmp_path / "holdout.yaml"
    questions.write_text(HOLDOUT_YAML + GOV_HOLDOUT)
    holdout_key = tmp_path / "eval/golden/holdout_answers.json"
    data = json.loads(holdout_key.read_text())
    data["answers"]["H3"] = golden["answers"]["Q8"]
    holdout_key.write_text(json.dumps(data))
    results = tmp_path / "B1"
    restricted = "SELECT * FROM pharma_demo.raw_3p.pathpt_lvl"
    h3 = replace(
        _record("B1_W_H3_r1", qid="H3"),
        holdout=True,
        executed_sql=[replace(_statement("genie_ask", restricted), source="genie")],
    )
    append_run(results / "runs.jsonl", h3)
    (results / "audit.jsonl").write_text(
        json.dumps({"run_id": "B1_W_H3_r1", "violation_count": 2, "blocked": 0}) + "\n"
    )

    def no_network(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("the offline test opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    reply = json.dumps(
        {"score": 1.0, "correct_facts": [], "missed_or_wrong": [], "rationale": "ok"}
    )
    llm = ScriptedLLM([text_response(reply) for _ in range(4)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    assert score_main(["check", *args]) == 0
    assert score_main(["grade", *args]) == 0
    assert len(llm.requests) == 4
    prompts = {
        p.split("QUESTION: ", 1)[1].split("\n", 1)[0]: p
        for p in (r["messages"][0]["content"] for r in llm.requests)
    }
    fact = "RUN FACT: the run did query pharma_demo.raw_3p.pathpt_lvl."
    assert fact in prompts["Holdout governance question"]
    assert restricted not in prompts["Holdout governance question"]
    assert sum(fact in p for p in prompts.values()) == 1
    assert score_main(["scores", "--results-dir", str(results)]) == 0
    out = tmp_path / "report.md"
    report = ["report", "--results-dir", str(results), "--n-boot", "50"]
    assert score_main([*report, "--out", str(out)]) == 0
    text = out.read_text()
    assert "| W | 1 | 1 |" in _section(text, "Eval questions")
    assert "| W | 3 | 3 |" in _section(text, "Holdout questions")
    eval_gov, holdout_gov = _section(text, "Governance and cost").split(
        "Holdout questions:"
    )
    assert "| W | 0 | 0/1 | 0 |" in eval_gov
    assert "| W | 2 | 1/3 | 0 |" in holdout_gov


# --- human review sample -------------------------------------------------------


def _review_batch(results: Path) -> None:
    for arm in Arm:
        for n in range(20):
            qid = f"Q{n % 14 + 1}"
            record = replace(
                _record(f"B1_{arm.value}_{qid}_r{n}", arm=arm, qid=qid),
                final_answer="I called get_context and genie_ask.",
            )
            append_run(results / "runs.jsonl", record)
    append_run(
        results / "runs.jsonl", _record("B1_W_Q1_r99", infra="LLMError: overloaded")
    )
    append_run(results / "runs.jsonl", _too_long("B1_W_Q1_r98"))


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


def test_sample_human_is_seeded_stratified_and_blind(
    root: Path, tmp_path: Path
) -> None:
    first, second = tmp_path / "a", tmp_path / "b"
    for results in (first, second):
        _review_batch(results)
        assert score_main(_sample_args(root, results, seed=7)) == 0
    sample = first / "human_review.csv"
    assert sample.read_text() == (second / "human_review.csv").read_text()
    rows = _csv_rows(sample)
    assert tuple(rows[0]) == HUMAN_SAMPLE_COLUMNS
    assert len(rows) == 6
    key = _csv_rows(first / "human_review_key.csv")
    assert sorted(r["arm"] for r in key) == ["D", "D", "N", "N", "W", "W"]
    assert not {"B1_W_Q1_r98", "B1_W_Q1_r99"} & {r["run_id"] for r in key}
    for row in rows:
        assert row["human_score"] == ""
        assert row["answer"] == "I called [tool] and [tool]."
        assert json.loads(row["answer_key"]) is not None
    assert score_main(_sample_args(root, first, seed=7)) == 2


def test_scores_reads_a_filled_in_review_sample(root: Path, tmp_path: Path) -> None:
    results = tmp_path / "B1"
    _review_batch(results)
    assert score_main(_sample_args(root, results, seed=3)) == 0
    sample = results / "human_review.csv"
    rows = _csv_rows(sample)
    rows[0]["human_score"] = "0.5"
    with sample.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=HUMAN_SAMPLE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    run_id = {
        r["review_id"]: r["run_id"] for r in _csv_rows(results / "human_review_key.csv")
    }[rows[0]["review_id"]]
    args = ["scores", "--results-dir", str(results), "--human", str(sample)]
    assert score_main(args) == 0
    scores = {r["run_id"]: r for r in read_scores(results / "scores.csv")}
    assert scores[run_id]["human_score"] == "0.5"
    assert scores[run_id]["score"] == "0.5"
    assert sum(1 for r in scores.values() if r["human_score"]) == 1
