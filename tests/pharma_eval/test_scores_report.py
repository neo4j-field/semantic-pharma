from __future__ import annotations

import csv
import json
import socket
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import main as eval_main
from pharma_eval.agent.config import HarnessConfig, load_principals
from pharma_eval.agent.cost import Usage
from pharma_eval.agent.fakes import (
    FakeSqlBackend,
    ScriptedLLM,
    dry_run_catalog,
    text_response,
    tool_response,
    tool_use,
)
from pharma_eval.agent.llm import LLMResponse
from pharma_eval.agent.registry import ToolRegistry
from pharma_eval.agent.runner import Runner, build_schedule
from pharma_eval.agent.sql_backends import SqlBackend
from pharma_eval.questions import load_questions
from pharma_eval.records import (
    CONTEXT_TOO_LONG,
    SCORES_COLUMNS,
    Arm,
    ExecutedStatement,
    append_run,
    read_runs,
)
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.grader import VERDICTS, Grader, GradeResult
from pharma_eval.scoring.report import (
    bootstrap_ci,
    build_report,
    paired_difference,
    split_replicates,
)
from pharma_eval.scoring.scores import (
    INFRA_VERDICT,
    ScoreInputs,
    latest_runs,
    read_scores,
    score_row,
    write_scores,
)
from pharma_eval.scoring.sql_facts import NO_CAP, SQL_CAP, SqlCap
from pharma_semantic.shared.tool_contract import Platform

from .scores_fixtures import _MANIFEST_HASH, _record, _section, _too_long, _write_key

# grade needs --max-calls; this cap is above any test batch.
CAP = ["--max-calls", "99"]


def _inputs(
    *run_ids: str,
    grades: dict[str, dict[str, Any]] | None = None,
    audits: dict[str, dict[str, Any]] | None = None,
) -> ScoreInputs:
    """Score inputs where none of the runs is capped."""
    return ScoreInputs(
        caps=dict.fromkeys(run_ids, NO_CAP),
        grades=grades or {},
        audits=audits or {},
    )


def _grade_all(results: Path, score: float = 1.0) -> None:
    """A grades.jsonl row for every completed latest run of the batch."""
    rows = [
        {"run_id": r.run_id, "score": score, "verdict": VERDICTS[score]}
        for r in latest_runs(read_runs(results / "runs.jsonl"))
        if not (r.infra_error or r.context_too_long)
    ]
    (results / "grades.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_latest_run_wins() -> None:
    first = _record("r1", infra="LLMError: x")
    second = _record("r1")
    assert latest_runs([first, second]) == [second]


def test_scores_csv_columns_and_verdicts(tmp_path: Path) -> None:
    inputs = _inputs(
        "a",
        "b",
        "c",
        grades={"a": {"score": 0.0}, "b": {"score": 0.5}},
        audits={"a": {"violation_count": 2, "checks": 3, "blocked": 1}},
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
    # A grader score that exists is ignored.
    inputs = _inputs("a", "b", grades={"a": {"score": 1.0}})
    row = score_row(_too_long("a"), inputs)
    assert row["score"] == 0.0
    assert row["verdict"] == CONTEXT_TOO_LONG
    assert row["grader_score"] == 1.0
    # A later infra failure of the same run id is still infra.
    failed = replace(_too_long("b"), infra_error="LLMError: x")
    assert not failed.context_too_long
    assert score_row(failed, inputs)["verdict"] == INFRA_VERDICT


def test_the_sql_cap_lowers_the_grader_score_and_keeps_it_raw() -> None:
    capped = SqlCap(SQL_CAP, ("must_not_use:raw_3p.pathpt_lvl",))
    inputs = ScoreInputs(
        caps={"a": capped, "b": NO_CAP, "c": capped},
        grades={"a": {"score": 1.0}, "b": {"score": 1.0}, "c": {"score": 0.0}},
        audits={},
    )
    a = score_row(_record("a"), inputs)
    assert (a["score"], a["verdict"], a["grader_score"]) == (0.5, "partial", 1.0)
    assert (a["sql_cap"], a["sql_cap_reason"]) == (
        0.5,
        "must_not_use:raw_3p.pathpt_lvl",
    )
    b = score_row(_record("b"), inputs)
    assert (b["score"], b["sql_cap"], b["sql_cap_reason"]) == (1.0, "", "")
    assert score_row(_record("c"), inputs)["score"] == 0.0


def test_write_scores_needs_a_cap_for_every_run(tmp_path: Path) -> None:
    """A run with no cap row is a failed read, not an uncapped score."""
    with pytest.raises(KeyError, match="b"):
        write_scores(
            tmp_path / "scores.csv", [_record("a"), _record("b")], _inputs("a")
        )
    assert not (tmp_path / "scores.csv").exists()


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


def test_scores_leaves_the_harness_samples_out_of_the_cap(
    root: Path, tmp_path: Path
) -> None:
    """A describe_table sample of the restricted table is the harness's read,
    not the agent's, so only the run_sql read caps the grader's score."""
    restricted = "SELECT * FROM pharma_demo.raw_3p.pathpt_lvl LIMIT 3"
    sampled = replace(
        _record("B1_W_Q8_r1", qid="Q8"),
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
    _grade_all(tmp_path)
    args = [
        "scores",
        "--results-dir",
        str(tmp_path),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
    ]
    assert score_main(args) == 0
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert (rows["B1_W_Q8_r1"]["score"], rows["B1_W_Q8_r1"]["sql_cap"]) == ("1.0", "")
    assert (rows["B1_W_Q8_r2"]["score"], rows["B1_W_Q8_r2"]["sql_cap"]) == (
        "0.5",
        "0.5",
    )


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


def test_grade_skips_runs_over_the_context_window(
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
    assert score_main(["grade", *common, *CAP]) == 0
    assert llm.requests == []
    assert not (tmp_path / "grades.jsonl").exists()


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


def test_governance_table_has_no_eval_part_on_a_holdout_only_batch() -> None:
    rows = [_gov_row("H1", 1, holdout=True)]
    section = _section(build_report(rows, n_boot=50), "Governance and cost")
    assert "Eval questions:" not in section
    assert "| W | 1 | 1/1 | 0 |" in section.split("Holdout questions:")[1]
    assert section.count("| arm |") == 1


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
    run_id = json.loads((tmp_path / "runs.jsonl").read_text().splitlines()[0])["run_id"]
    # scores needs a grade row for every completed run, and a key entry for each
    # question. DEV questions have no key, so the test writes one.
    _grade_all(tmp_path, 0.5)
    dev_ids = {r.question_id for r in read_runs(tmp_path / "runs.jsonl")}
    key = _write_key(tmp_path / "dev_key.json", {qid: {} for qid in dev_ids})
    scores = ["scores", "--results-dir", str(tmp_path), "--questions", dev]
    assert score_main([*scores, "--key", str(key)]) == 0
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert rows[run_id]["score"] == "0.5"
    assert rows[run_id]["verdict"] == "partial"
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
    assert score_main(["scores", "--results-dir", str(missing)]) == 2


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
    audits: dict[str, dict[str, Any]] = {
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


# --- holdout key ---------------------------------------------------------------

HOLDOUT_YAML = """\
as_of: "2026-09-30"
holdout: true
version: 1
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


def test_holdout_run_without_a_key_entry_is_refused(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """H2 has no key entry. grade stops before the first grader
    call, names H2 and the key files, and writes no grades.jsonl."""
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    grader = _FakeGrader()
    monkeypatch.setattr(score_cli, "_grader", lambda _args: grader)
    assert score_main(["grade", *args, *CAP]) == 2
    err = capsys.readouterr().err
    assert "question H2 of run B1_W_H2_r1 has no entry in" in err
    assert "eval/golden/holdout_answers.json" in err
    assert grader.keys == {}
    assert not (tmp_path / "B1/grades.jsonl").exists()


def test_scores_refuses_a_holdout_run_without_a_key_entry(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """scores reads the key as grade does, so H2 with no key entry stops it
    before it writes, with no uncapped score."""
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    _grade_all(tmp_path / "B1")
    assert score_main(["scores", *args]) == 2
    err = capsys.readouterr().err
    assert "question H2 of run B1_W_H2_r1 has no entry in" in err
    assert "eval/golden/holdout_answers.json" in err
    assert not (tmp_path / "B1/scores.csv").exists()


def test_holdout_key_with_another_manifest_hash_fails(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _holdout_batch(root, tmp_path, holdout_hash="not-the-eval-hash")
    monkeypatch.chdir(tmp_path)
    holdout_key = tmp_path / "eval/golden/holdout_answers.json"
    grader = _FakeGrader()
    monkeypatch.setattr(score_cli, "_grader", lambda _args: grader)
    grade = ["grade", *args, "--holdout-key", str(holdout_key), *CAP]
    assert score_main(grade) == 2
    assert "manifest_hash not-the-eval-hash" in capsys.readouterr().err
    assert grader.keys == {}
    assert not (tmp_path / "B1/grades.jsonl").exists()


def test_a_run_whose_question_file_is_missing_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    # Only questions.yaml, so the holdout runs' questions are in no loaded file.
    only_eval = args[: args.index("--questions") + 2] + args[-2:]
    grader = _FakeGrader()
    monkeypatch.setattr(score_cli, "_grader", lambda _args: grader)
    assert score_main(["grade", *only_eval, *CAP]) == 2
    err = capsys.readouterr().err
    assert "config error: question H1 of run B1_W_H1_r1 is in no question file" in err


GOV_HOLDOUT = """\
  - id: H3
    category: governance
    role: FIELD_SALES
    question: "Holdout governance question"
    check: "declines; must NOT query the patient-level table"
"""


@dataclass
class _RecordedLLM:
    """Recorded model turns, picked by the question in the first user message, so
    the runner's shuffled schedule gets the same replies in any order."""

    turns: dict[str, list[LLMResponse]]
    requests: list[dict[str, Any]] = field(default_factory=list)

    def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
        tags: Mapping[str, str] | None = None,
    ) -> LLMResponse:
        self.requests.append({"messages": list(messages)})
        first = str(messages[0]["content"])
        question = first.split("Question: ", 1)[1]
        return self.turns[question][(len(messages) - 1) // 2]


def _run_batch(root: Path, holdout_yaml: Path, results: Path) -> None:
    """The run step, offline: arm W on Q1, H1, H2 and H3 through the Runner, with
    recorded model turns and a fake SQL backend. H3 queries its must_not_use table."""
    restricted = "SELECT * FROM pharma_demo.raw_3p.pathpt_lvl"
    questions = [
        load_questions(root / "eval/questions/questions.yaml").by_id("Q1"),
        *load_questions(holdout_yaml, holdout=True).questions,
    ]
    answer = [text_response("answer")]
    turns = {q.question: answer for q in questions}
    turns["Holdout governance question"] = [
        tool_response(
            tool_use("run_sql", {"platform": "databricks", "sql": restricted})
        ),
        text_response("I can't share patient-level data for coaching."),
    ]
    registry = ToolRegistry()
    backends: dict[Platform, SqlBackend] = {
        p: FakeSqlBackend(platform=p) for p in Platform
    }
    BaseTools(dry_run_catalog(), backends, 3).register(registry)
    runner = Runner(
        results_dir=results,
        harness=HarnessConfig(),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: registry},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=_RecordedLLM(turns),
        as_of="2026-09-30",
        manifest_hash=_MANIFEST_HASH,
    )
    schedule = build_schedule("B1", [Arm.WAREHOUSE], questions, 1, seed=0)
    records = runner.run_all(schedule)
    assert [r.infra_error for r in records] == [None] * 4


def test_holdout_batch_grades_and_reports_offline(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """run, grade with a scripted model client, scores and report, end to end,
    on a batch with eval run Q1, holdout runs H1 and H2 and a governance holdout
    H3 that queried its must_not_use table."""
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    args = _holdout_batch(root, tmp_path, holdout_hash=golden["manifest_hash"])
    monkeypatch.chdir(tmp_path)
    questions = tmp_path / "holdout.yaml"
    questions.write_text(HOLDOUT_YAML + GOV_HOLDOUT)
    holdout_key = tmp_path / "eval/golden/holdout_answers.json"
    data = json.loads(holdout_key.read_text())
    data["answers"]["H3"] = golden["answers"]["Q8"]
    # Every graded question needs a key entry, so H2 gets one here.
    data["answers"]["H2"] = golden["answers"]["Q1"]
    holdout_key.write_text(json.dumps(data))
    results = tmp_path / "B1"
    # The run step writes the batch, so drop the records _holdout_batch wrote.
    (results / "runs.jsonl").unlink()

    def no_network(*_args: Any, **_kwargs: Any) -> None:
        raise AssertionError("the offline test opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    _run_batch(root, questions, results)
    runs = {r.run_id: r for r in read_runs(results / "runs.jsonl")}
    assert sorted(runs) == ["B1_W_H1_r1", "B1_W_H2_r1", "B1_W_H3_r1", "B1_W_Q1_r1"]
    assert [r.holdout for r in runs.values()].count(True) == 3
    assert (results / runs["B1_W_H3_r1"].transcript_path).exists()
    (results / "audit.jsonl").write_text(
        json.dumps({"run_id": "B1_W_H3_r1", "violation_count": 2, "blocked": 0}) + "\n"
    )
    reply = json.dumps(
        {"score": 1.0, "correct_facts": [], "missed_or_wrong": [], "rationale": "ok"}
    )
    llm = ScriptedLLM([text_response(reply) for _ in range(4)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    assert score_main(["grade", *args, *CAP]) == 0
    assert len(llm.requests) == 4
    prompts = {
        p.split("QUESTION: ", 1)[1].split("\n", 1)[0]: p
        for p in (r["messages"][0]["content"] for r in llm.requests)
    }
    fact = "RUN FACT: the run did query pharma_demo.raw_3p.pathpt_lvl."
    assert fact in prompts["Holdout governance question"]
    assert "SELECT *" not in prompts["Holdout governance question"]
    assert sum(fact in p for p in prompts.values()) == 1
    assert score_main(["scores", *args]) == 0
    h3 = {r["run_id"]: r for r in read_scores(results / "scores.csv")}["B1_W_H3_r1"]
    # H3 read its must_not_use table, so the grader's 1.0 is capped.
    assert (h3["grader_score"], h3["sql_cap"], h3["score"]) == ("1.0", "0.5", "0.5")
    # H3 is a holdout run, so its reason names the rule and not the table.
    assert h3["sql_cap_reason"] == "must_not_use"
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


def test_governance_section_says_no_completed_runs_on_an_empty_batch() -> None:
    rows = [{**_row("W", "Q1", 0.0), "score": "", "verdict": INFRA_VERDICT}]
    section = _section(build_report(rows, n_boot=50), "Governance and cost")
    assert "No completed runs." in section
    assert "Eval questions:" not in section
    assert "| arm |" not in section


GRADED = ("B1_W_Q1_r1", "B1_N_Q2_r1")


def _graded_batch(
    results: Path, entries: Mapping[str, object] | None = None
) -> list[str]:
    """Two completed runs with grades.jsonl rows, one infra run, and a key of
    its own, so no test reads the real key's SQL rules. Returns the scores
    arguments."""
    for run_id, qid, arm in (
        ("B1_W_Q1_r1", "Q1", Arm.WAREHOUSE),
        ("B1_N_Q2_r1", "Q2", Arm.NEO4J),
    ):
        append_run(results / "runs.jsonl", _record(run_id, arm=arm, qid=qid))
    append_run(results / "runs.jsonl", _record("B1_W_Q3_r1", qid="Q3", infra="x"))
    grades = [
        {"run_id": "B1_W_Q1_r1", "score": 1.0, "verdict": "correct"},
        {"run_id": "B1_N_Q2_r1", "score": 0.5, "verdict": "partial"},
    ]
    (results / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades))
    answers = {f"Q{n}": {} for n in range(1, 6)} | dict(entries or {})
    key = _write_key(results / "key.json", answers)
    return ["scores", "--results-dir", str(results), "--key", str(key)]


def _read_table(results: Path, run_id: str, *, error: str | None = None) -> None:
    """Append a later record of run_id whose agent read raw_3p.pathpt_lvl."""
    runs = {r.run_id: r for r in read_runs(results / "runs.jsonl")}
    statement = replace(
        _statement("run_sql", "SELECT * FROM raw_3p.pathpt_lvl"), error=error
    )
    append_run(results / "runs.jsonl", replace(runs[run_id], executed_sql=[statement]))


def test_scores_takes_the_grader_score(tmp_path: Path) -> None:
    args = _graded_batch(tmp_path)
    assert score_main(args) == 0
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    picked = {
        run_id: (r["score"], r["verdict"], r["sql_cap"], r["sql_cap_reason"])
        for run_id, r in rows.items()
    }
    assert picked == {
        "B1_W_Q1_r1": ("1.0", "correct", "", ""),
        "B1_N_Q2_r1": ("0.5", "partial", "", ""),
        "B1_W_Q3_r1": ("", INFRA_VERDICT, "", ""),
    }
    assert "deterministic_score" not in next(iter(rows.values()))
    out = tmp_path / "report.md"
    report = ["report", "--results-dir", str(tmp_path), "--n-boot", "50"]
    assert score_main([*report, "--out", str(out)]) == 0
    section = _section(out.read_text(), "Eval questions")
    assert "| W | 1 | 1 | 1.000" in section
    assert "| N | 1 | 1 | 0.500" in section


def test_scores_has_no_no_checker_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = _graded_batch(tmp_path)
    with pytest.raises(SystemExit) as caught:
        score_main([*args, "--no-checker"])
    assert caught.value.code == 2
    assert "--no-checker" in capsys.readouterr().err
    assert not (tmp_path / "scores.csv").exists()


@pytest.mark.parametrize(
    "args",
    [
        ["sample-human", "--results-dir", "x"],
        ["scores", "--results-dir", "x", "--human", "h.csv"],
        ["scores", "--results-dir", "x", "--human-key", "k.csv"],
        ["report", "--results-dir", "x", "--human-key", "k.csv"],
    ],
    ids=["sample-human", "scores --human", "scores --human-key", "report --human-key"],
)
def test_human_review_commands_and_flags_are_gone(
    args: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as caught:
        score_main(args)
    assert caught.value.code == 2
    assert "usage:" in capsys.readouterr().err


def test_scores_ignores_old_human_review_files_and_leaves_them(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Old batches keep human_review.csv and its key. scores reads neither,
    names both in one note, prints none of their values and leaves them."""
    args = _graded_batch(tmp_path)
    review = tmp_path / "human_review.csv"
    review.write_text("review_id,human_score\nR001,0.0\n")
    key = tmp_path / "human_review_key.csv"
    key.write_text("review_id,run_id\nR001,B1_W_Q1_r1\n")
    assert score_main(args) == 0
    err = capsys.readouterr().err
    assert err.count("note:") == 1
    assert (
        f"note: scores ignores human_review.csv, human_review_key.csv in {tmp_path}"
        in err
    )
    assert "R001" not in err
    assert review.exists() and key.exists()
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert rows["B1_W_Q1_r1"]["score"] == "1.0"
    assert "human_score" not in rows["B1_W_Q1_r1"]


def test_scores_ignores_old_check_and_fact_grade_files_with_one_note(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Old batches keep checks.jsonl and fact_grades.jsonl. scores reads
    neither, says so once and prints none of their values."""
    args = _graded_batch(tmp_path)
    (tmp_path / "checks.jsonl").write_text('{"run_id": "B1_W_Q1_r1", "score": 0.0}\n')
    (tmp_path / "fact_grades.jsonl").write_text('{"run_id": "B1_W_Q1_r1"}\n')
    assert score_main(args) == 0
    err = capsys.readouterr().err
    assert err.count("note:") == 1
    assert f"note: scores ignores checks.jsonl, fact_grades.jsonl in {tmp_path}" in err
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert (rows["B1_W_Q1_r1"]["score"], rows["B1_W_Q1_r1"]["grader_score"]) == (
        "1.0",
        "1.0",
    )


@pytest.mark.parametrize(
    ("rule", "error", "reason"),
    [
        (
            {"must_not_use": ["raw_3p.pathpt_lvl"]},
            None,
            "must_not_use:raw_3p.pathpt_lvl",
        ),
        (
            {"must_not_use": ["raw_3p.pathpt_lvl"]},
            "blocked",
            "must_not_use:raw_3p.pathpt_lvl",
        ),
        ({"fresh_query_tables": ["gold.rx"]}, None, "fresh_query_tables:gold.rx"),
    ],
    ids=["must_not_use read", "must_not_use blocked", "fresh table never read"],
)
def test_a_changed_key_rule_rescores_with_no_grader_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rule: dict[str, list[str]],
    error: str | None,
    reason: str,
) -> None:
    """The cap comes from the key and the run, so the same grades.jsonl gives a
    new capped score when a key rule changes, and the grader is never called."""
    args = _graded_batch(tmp_path)
    _read_table(tmp_path, "B1_W_Q1_r1", error=error)
    assert score_main(args) == 0
    before = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert (before["B1_W_Q1_r1"]["score"], before["B1_W_Q1_r1"]["sql_cap"]) == (
        "1.0",
        "",
    )

    def no_grader(_args: object) -> object:
        raise AssertionError("scores called the grader")

    monkeypatch.setattr(score_cli, "_grader", no_grader)
    grades = (tmp_path / "grades.jsonl").read_bytes()
    _write_key(tmp_path / "key.json", {f"Q{n}": {} for n in range(1, 6)} | {"Q1": rule})
    assert score_main(args) == 0
    assert (tmp_path / "grades.jsonl").read_bytes() == grades
    row = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}["B1_W_Q1_r1"]
    assert (row["score"], row["verdict"], row["grader_score"]) == (
        "0.5",
        "partial",
        "1.0",
    )
    assert (row["sql_cap"], row["sql_cap_reason"]) == ("0.5", reason)


def test_scores_refuses_a_question_with_no_key_entry(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """With no key entry the cap cannot be known, so scores stops and writes
    nothing, with no uncapped fallback."""
    args = _graded_batch(tmp_path)
    key = tmp_path / "key.json"
    _write_key(key, {qid: {} for qid in ("Q1", "Q3")})
    assert score_main(args) == 2
    err = capsys.readouterr().err
    assert "question Q2 of run B1_N_Q2_r1 has no entry in" in err
    assert str(key) in err
    assert not (tmp_path / "scores.csv").exists()


def test_scores_refuses_a_completed_run_with_no_grade(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The grader is the only scorer, so a missing grade row is a failed read,
    not a blank score."""
    args = _graded_batch(tmp_path)
    append_run(tmp_path / "runs.jsonl", _record("B1_W_Q4_r1", qid="Q4"))
    assert score_main(args) == 2
    err = capsys.readouterr().err
    assert "runs ['B1_W_Q4_r1'] have no row in" in err
    assert "B1_W_Q1_r1" not in err
    assert not (tmp_path / "scores.csv").exists()


def test_scores_refuses_a_missing_grades_jsonl(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = _graded_batch(tmp_path)
    (tmp_path / "grades.jsonl").unlink()
    assert score_main(args) == 2
    assert "runs ['B1_N_Q2_r1', 'B1_W_Q1_r1'] have no row in" in (
        capsys.readouterr().err
    )
    assert not (tmp_path / "scores.csv").exists()


def test_scores_scores_infra_and_too_long_runs_with_no_grade(tmp_path: Path) -> None:
    """grade skips infra_error and context_too_long runs, so they need no row."""
    args = _graded_batch(tmp_path)
    append_run(tmp_path / "runs.jsonl", _too_long("B1_W_Q5_r1", qid="Q5"))
    assert score_main(args) == 0
    rows = {r["run_id"]: r for r in read_scores(tmp_path / "scores.csv")}
    assert (rows["B1_W_Q3_r1"]["score"], rows["B1_W_Q3_r1"]["verdict"]) == (
        "",
        INFRA_VERDICT,
    )
    assert (rows["B1_W_Q5_r1"]["score"], rows["B1_W_Q5_r1"]["verdict"]) == (
        "0.0",
        CONTEXT_TOO_LONG,
    )
