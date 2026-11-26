"""Holdout runs keep their key tables out of scores.csv and report.md.

sql_cap_reason names the tables that capped a run. For a holdout run those names
are holdout key content, so scores writes the rule names only. The redaction keys
on record.holdout, so grade and scores first refuse a run whose holdout flag does
not match the key its entry comes from. Every key here is synthetic.
"""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.records import ExecutedStatement, RunRecord, append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.scores import read_scores
from pharma_eval.scoring.sql_facts import SQL_CAP, SqlCap
from pharma_semantic.shared.tool_contract import Platform

from .scores_fixtures import _MANIFEST_HASH, _record

EVAL_TABLE = "zz_eval.cap_tbl"
HOLDOUT_TABLE = "zz_hold.secret_tbl"
HOLDOUT_FRESH = ("ZZ_HOLD.dbo.FRESH_A", "ZZ_HOLD.dbo.FRESH_B")
HOLDOUT_NAMES = (HOLDOUT_TABLE, *HOLDOUT_FRESH)
EVAL_SQL = "SELECT * FROM zz_eval.cap_tbl"
HOLDOUT_SQL = "SELECT * FROM zz_hold.secret_tbl"

EVAL_YAML = """\
as_of: "2026-09-30"
questions:
  - id: Q1
    category: parity
    role: MARKET_ACCESS
    question: "Synthetic eval question"
    check: "anything"
"""

HOLDOUT_YAML = """\
as_of: "2026-09-30"
holdout: true
version: 1
questions:
  - id: H1
    category: parity
    role: MARKET_ACCESS
    question: "Synthetic holdout question"
    check: "anything"
"""


def _reading(record: RunRecord, sql: str) -> RunRecord:
    """The run with one successful agent statement."""
    statement = ExecutedStatement(
        platform=Platform.DATABRICKS,
        sql=sql,
        principal="sp-test",
        started_at="2026-11-01T12:00:00+00:00",
        source="agent",
        tool="run_sql",
    )
    return replace(record, executed_sql=[statement])


def _key(path: Path, answers: dict[str, object]) -> Path:
    path.write_text(json.dumps({"manifest_hash": _MANIFEST_HASH, "answers": answers}))
    return path


def _batch(tmp_path: Path, *, q1_holdout: bool, h1_holdout: bool) -> list[str]:
    """Eval run Q1 reads its must_not_use table, holdout run H1 reads its own and
    no fresh table. Returns the arguments grade and scores share."""
    (tmp_path / "eval.yaml").write_text(EVAL_YAML)
    (tmp_path / "holdout.yaml").write_text(HOLDOUT_YAML)
    key = _key(
        tmp_path / "eval_key.json",
        {"Q1": {"answer": {"value": "x", "must_not_use": [EVAL_TABLE]}}},
    )
    holdout_entry = {
        "value": "y",
        "must_not_use": [HOLDOUT_TABLE],
        "fresh_query_tables": list(HOLDOUT_FRESH),
    }
    holdout_key = _key(tmp_path / "holdout_key.json", {"H1": {"answer": holdout_entry}})
    results = tmp_path / "B1"
    q1 = replace(_record("B1_W_Q1_r1", qid="Q1"), holdout=q1_holdout)
    h1 = replace(_record("B1_W_H1_r1", qid="H1"), holdout=h1_holdout)
    append_run(results / "runs.jsonl", _reading(q1, EVAL_SQL))
    append_run(results / "runs.jsonl", _reading(h1, HOLDOUT_SQL))
    grades = [{"run_id": r, "score": 1.0} for r in ("B1_W_Q1_r1", "B1_W_H1_r1")]
    (results / "grades.jsonl").write_text("".join(json.dumps(g) + "\n" for g in grades))
    return [
        "--results-dir",
        str(results),
        "--questions",
        str(tmp_path / "eval.yaml"),
        "--questions",
        str(tmp_path / "holdout.yaml"),
        "--key",
        str(key),
        "--holdout-key",
        str(holdout_key),
    ]


def test_rules_names_each_rule_once_without_tables() -> None:
    cap = SqlCap(
        SQL_CAP,
        (
            f"must_not_use:{HOLDOUT_TABLE}",
            f"fresh_query_tables:{HOLDOUT_FRESH[0]}",
            f"fresh_query_tables:{HOLDOUT_FRESH[1]}",
        ),
    )
    assert cap.rules() == ("must_not_use", "fresh_query_tables")
    assert SqlCap(None).rules() == ()


def test_a_holdout_cap_reason_names_rules_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(tmp_path, q1_holdout=False, h1_holdout=True)
    monkeypatch.chdir(tmp_path)
    assert score_main(["scores", *args]) == 0
    results = tmp_path / "B1"
    assert score_main(["report", "--results-dir", str(results), "--n-boot", "10"]) == 0

    rows = {r["run_id"]: r for r in read_scores(results / "scores.csv")}
    holdout = rows["B1_W_H1_r1"]
    assert (holdout["score"], holdout["grader_score"]) == ("0.5", "1.0")
    assert holdout["sql_cap"] == "0.5"
    assert holdout["sql_cap_reason"] == "must_not_use;fresh_query_tables"
    # An eval run keeps its table names.
    assert rows["B1_W_Q1_r1"]["sql_cap_reason"] == f"must_not_use:{EVAL_TABLE}"

    out = capsys.readouterr()
    written = (results / "scores.csv").read_text() + (results / "report.md").read_text()
    for name in HOLDOUT_NAMES:
        assert name not in written
        assert name not in out.out + out.err


@pytest.mark.parametrize(
    "case",
    [
        (False, False, "B1_W_H1_r1", "holdout key id, run not flagged holdout"),
        (True, True, "B1_W_Q1_r1", "run flagged holdout, id not in the holdout key"),
    ],
)
@pytest.mark.parametrize("command", ["grade", "scores"])
def test_a_holdout_flag_that_does_not_match_the_key_stops_before_any_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
    case: tuple[bool, bool, str, str],
) -> None:
    q1_holdout, h1_holdout, run_id, direction = case
    args = _batch(tmp_path, q1_holdout=q1_holdout, h1_holdout=h1_holdout)
    monkeypatch.chdir(tmp_path)
    results = tmp_path / "B1"
    (results / "grades.jsonl").unlink()

    def unexpected_grader(_args: object) -> None:
        pytest.fail("the holdout check must precede grader setup")

    monkeypatch.setattr(score_cli, "_grader", unexpected_grader)
    extra = ["--max-calls", "99"] if command == "grade" else []
    assert score_main([command, *args, *extra]) == 2

    err = capsys.readouterr().err
    assert run_id in err
    assert direction in err
    for name in (*HOLDOUT_NAMES, EVAL_TABLE):
        assert name not in err
    assert not (results / "grades.jsonl").exists()
    assert not (results / "scores.csv").exists()
