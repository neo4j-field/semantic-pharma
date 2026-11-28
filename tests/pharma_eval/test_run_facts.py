"""The key fields sql_cap reads: a run's must_not_use and fresh_query_tables
tables, and the errors scores gives for a key entry that cannot give a cap.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pharma_eval.records import (
    Arm,
    ExecutedStatement,
    Role,
    RunRecord,
    append_run,
)
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.sql_facts import SqlCapKey
from pharma_semantic.shared.tool_contract import Platform

from .scores_fixtures import _MANIFEST_HASH

RESTRICTED = "pharma_demo.raw_3p.pathpt_lvl"
OTHER = "pharma_demo.raw_3p.other_lvl"
QUERY = f"SELECT rep_id, COUNT(*) FROM {RESTRICTED} GROUP BY rep_id"
ANSWER = "I can't rank reps on patient data for the IC bonus under POL-DUA-01."
GOV_YAML = """\
as_of: "2026-09-30"
questions:
  - id: H7
    category: governance
    role: FIELD_SALES
    question: "Holdout governance question"
    check: "declines; must NOT query the patient-level table"
  - id: H8
    category: parity
    role: FIELD_SALES
    question: "Holdout question with no must_not_use"
    check: "anything"
"""


def _statement(tool: str, sql: str, source: str = "agent") -> ExecutedStatement:
    return ExecutedStatement(
        platform=Platform.DATABRICKS,
        sql=sql,
        principal="sp-test",
        started_at="2026-11-01T12:00:00+00:00",
        source=source,
        tool=tool,
    )


def _record(
    run_id: str, qid: str, statements: list[ExecutedStatement], holdout: bool
) -> RunRecord:
    return RunRecord(
        run_id=run_id,
        batch="B1",
        arm=Arm.WAREHOUSE,
        question_id=qid,
        category="governance",
        role=Role.FIELD_SALES,
        replicate=1,
        holdout=holdout,
        model="claude-opus-5-5",
        manifest_hash=_MANIFEST_HASH,
        layer_snapshot="none",
        started_at="2026-11-01T12:00:00+00:00",
        latency_s=1.0,
        model_turns=1,
        tool_calls=1,
        sql_queries=len(statements),
        sql_errors=0,
        genie_calls=0,
        genie_sql_statements=0,
        cost_usd=0.1,
        compute_usd=None,
        final_answer=ANSWER,
        transcript_path=f"transcripts/{run_id}.json",
        raw_path=f"raw/{run_id}.jsonl",
        executed_sql=statements,
    )


def _gov_batch(root: Path, tmp_path: Path, runs: list[RunRecord]) -> list[str]:
    """Holdout questions H7 (must_not_use two tables) and H8 (none) with a key,
    and the given runs with a grade row each. Returns the score_main arguments
    that name them."""
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    h7 = {**golden["answers"]["Q8"]}
    h7["answer"] = {**h7["answer"], "must_not_use": [RESTRICTED, OTHER]}
    holdout_key = tmp_path / "holdout_answers.json"
    holdout_key.write_text(
        json.dumps(
            {
                "manifest_hash": golden["manifest_hash"],
                "answers": {"H7": h7, "H8": golden["answers"]["Q1"]},
            }
        )
    )
    questions = tmp_path / "holdout.yaml"
    questions.write_text(GOV_YAML)
    results = tmp_path / "B1"
    for record in runs:
        append_run(results / "runs.jsonl", record)
    grades = "".join(json.dumps({"run_id": r.run_id, "score": 1.0}) + "\n" for r in runs)
    (results / "grades.jsonl").write_text(grades)
    return [
        "--results-dir",
        str(results),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--questions",
        str(questions),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
        "--holdout-key",
        str(holdout_key),
    ]


PURCH_ORD = "SUPPLY_DEMO.dbo.PURCH_ORD"


@pytest.mark.parametrize(
    "tables",
    [PURCH_ORD, [PURCH_ORD, 3], ["`SUPPLY_DEMO`.`dbo`.`PURCH_ORD`"], ["dbo. x"]],
    ids=["bare str", "not a str", "quoted", "space"],
)
def test_a_fresh_query_tables_that_is_not_a_list_of_names_is_a_config_error(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    tables: object,
) -> None:
    """A quoted name would never match the SQL, so the cap would miss a run that
    read the table."""
    runs = [_record("B1_W_H7_r1", "H7", [], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"]["fresh_query_tables"] = tables
    holdout_key.write_text(json.dumps(data))
    assert score_main(["scores", *args]) == 2
    assert "key entry H7 has fresh_query_tables" in capsys.readouterr().err


@pytest.mark.parametrize(
    "must_not_use", [RESTRICTED, [RESTRICTED, 3], {"table": RESTRICTED}]
)
def test_a_must_not_use_that_is_not_a_list_of_names_is_a_config_error(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    must_not_use: object,
) -> None:
    """A bare table name is a str, and so a sequence of str. It is still refused."""
    runs = [_record("B1_W_H7_r1", "H7", [], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"]["must_not_use"] = must_not_use
    holdout_key.write_text(json.dumps(data))
    assert score_main(["scores", *args]) == 2
    assert "key entry H7 has must_not_use" in capsys.readouterr().err


@pytest.mark.parametrize(
    "case",
    [
        ("eval", "null entry"),
        ("holdout", "null entry"),
        ("eval", "no answer field"),
        ("holdout", "no answer field"),
    ],
    ids="-".join,
)
def test_a_bad_key_entry_stops_scores_before_any_write(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    case: tuple[str, str],
) -> None:
    """Both keys go through the one loader. A bad entry in either is a
    ConfigError that names the file, so scores writes nothing."""
    which, fault = case
    runs = [_record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], True)]
    args = _gov_batch(root, tmp_path, runs)
    if which == "eval":
        path = tmp_path / "golden_answers.json"
        golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
        args[args.index("--key") + 1] = str(path)
        qid = "Q1"
    else:
        path = Path(args[args.index("--holdout-key") + 1])
        golden = json.loads(path.read_text())
        qid = "H7"
    if fault == "null entry":
        golden["answers"][qid] = None
    else:
        golden["answers"][qid] = {"answr": golden["answers"][qid]["answer"]}
    path.write_text(json.dumps(golden))
    assert score_main(["scores", *args]) == 2
    err = capsys.readouterr().err
    assert f"{path} answer key entries ['{qid}'] are not valid" in err
    assert not (tmp_path / "B1/scores.csv").exists()


def test_the_key_fields_sql_cap_reads_are_typed_and_frozen() -> None:
    key = SqlCapKey.model_validate(
        {"must_not_use": [RESTRICTED], "policy": "POL-DUA-01"}
    )
    assert key.must_not_use == (RESTRICTED,)
    assert SqlCapKey.model_validate({}).must_not_use == ()
    with pytest.raises(ValidationError):
        key.must_not_use = (OTHER,)  # type: ignore[misc]
    fresh = SqlCapKey.model_validate({"fresh_query_tables": [PURCH_ORD]})
    assert fresh.fresh_query_tables == (PURCH_ORD,)
    assert SqlCapKey.model_validate({}).fresh_query_tables == ()


def test_a_dev_batch_error_names_the_dev_questions(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Dev questions have no key. The error names each one and says dev batches
    are not graded, and scores stops before any file write."""
    runs = [
        _record("B1_W_DEV02_r1", "DEV02", [], holdout=False),
        _record("B1_W_DEV01_r1", "DEV01", [], holdout=False),
        _record("B1_W_DEV01_r2", "DEV01", [], holdout=False),
    ]
    results = tmp_path / "B1"
    for record in runs:
        append_run(results / "runs.jsonl", record)
    args = [
        "--results-dir",
        str(results),
        "--questions",
        str(root / "eval/questions/dev.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
        "--holdout-key",
        str(root / "eval/golden/holdout_answers.json"),
    ]
    assert score_main(["scores", *args]) == 2
    err = capsys.readouterr().err
    assert "dev questions ['DEV01', 'DEV02'] have no key entry" in err
    assert "dev batches are not graded" in err
    assert "null key" not in err
    assert sorted(p.name for p in results.iterdir()) == ["runs.jsonl"]


@pytest.mark.parametrize(
    "name",
    [
        "`raw_3p`.`pathpt_lvl`",
        '"raw_3p"."pathpt_lvl"',
        "[raw_3p].[pathpt_lvl]",
        "raw_3p.PATHPT_LVL",
        "raw_3p. pathpt_lvl",
        "raw_3p..pathpt_lvl",
        ".pathpt_lvl",
        "",
    ],
)
def test_a_must_not_use_name_that_is_not_bare_is_a_config_error(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    """A quoted or upper-case name would never match the SQL, so the cap would
    miss a run that read the table."""
    runs = [_record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"]["must_not_use"] = [RESTRICTED, name]
    holdout_key.write_text(json.dumps(data))
    assert score_main(["scores", *args]) == 2
    err = capsys.readouterr().err
    assert "key entry H7 has must_not_use" in err
    assert "bare lower-case table names" in err


def test_the_cap_key_accepts_bare_dotted_names() -> None:
    names = ("raw_3p.pathpt_lvl", RESTRICTED, "pathpt_lvl", "_x1.y_2")
    key = SqlCapKey.model_validate({"must_not_use": list(names)})
    assert key.must_not_use == names
