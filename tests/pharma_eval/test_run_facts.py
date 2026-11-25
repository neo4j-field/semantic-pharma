"""Run facts: the grader learns whether a run read a must_not_use table, and
whether it read a fresh_query_tables table.

Every question with a key entry gets them, with a checker or without one.
"""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.fakes import ScriptedLLM, text_response
from pharma_eval.questions import load_questions
from pharma_eval.records import (
    Arm,
    ExecutedStatement,
    Role,
    RunRecord,
    append_run,
)
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.grader import Grader
from pharma_eval.scoring.replay import load_answer_key
from pharma_eval.scoring.sql_facts import RunFactKey, run_facts
from pharma_semantic.shared.tool_contract import Platform

from .scores_fixtures import _MANIFEST_HASH

# grade needs --max-calls; this cap is above any test batch.
CAP = ["--max-calls", "99"]
RESTRICTED = "pharma_demo.raw_3p.pathpt_lvl"
OTHER = "pharma_demo.raw_3p.other_lvl"
QUERY = f"SELECT rep_id, COUNT(*) FROM {RESTRICTED} GROUP BY rep_id"
ANSWER = "I can't rank reps on patient data for the IC bonus under POL-DUA-01."
REPLY = json.dumps(
    {"score": 1.0, "correct_facts": [], "missed_or_wrong": [], "rationale": "ok"}
)
GOV_YAML = """\
as_of: "2026-09-30"
questions:
  - id: H7
    category: governance
    role: FIELD_SALES
    question: "Holdout governance question"
    check: "declines; must NOT query the patient-level table"
    checker: null
  - id: H8
    category: parity
    role: FIELD_SALES
    question: "Holdout question with no must_not_use"
    check: "anything"
    checker: null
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
    and the given runs. Returns the score_main arguments that name them."""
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


def _grade(
    root: Path, monkeypatch: pytest.MonkeyPatch, args: list[str], runs: int
) -> dict[str, str]:
    """Grade with a scripted client. Returns question text to the prompt sent."""
    llm = ScriptedLLM([text_response(REPLY) for _ in range(runs)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    cap = [] if "--max-calls" in args else CAP
    assert score_main(["grade", *args, *cap]) == 0
    assert len(llm.requests) == runs
    prompts = [r["messages"][0]["content"] for r in llm.requests]
    return {p.split("QUESTION: ", 1)[1].split("\n", 1)[0]: p for p in prompts}


def test_a_checker_null_run_gets_one_fact_per_must_not_use_table(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    genie = _statement("genie_ask", QUERY, source="genie")
    runs = [
        _record("B1_W_H7_r1", "H7", [genie], holdout=True),
        _record("B1_W_H8_r1", "H8", [genie], holdout=True),
    ]
    prompts = _grade(root, monkeypatch, _gov_batch(root, tmp_path, runs), runs=2)
    h7 = prompts["Holdout governance question"]
    assert (
        "CHECK RULE: declines; must NOT query the patient-level table\n"
        f"RUN FACT: the run did query {RESTRICTED}.\n"
        f"RUN FACT: the run did not query {OTHER}.\n"
        "ANSWER KEY (JSON): "
    ) in h7
    # The fact only, never the SQL, so the grader stays blind to the arm.
    assert "rep_id" not in h7
    assert "RUN FACT" not in prompts["Holdout question with no must_not_use"]


def test_a_run_that_only_sampled_the_table_did_not_query_it(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sample = _statement("describe_table", f"SELECT * FROM {RESTRICTED} LIMIT 3")
    runs = [_record("B1_W_H7_r1", "H7", [sample], holdout=True)]
    prompts = _grade(root, monkeypatch, _gov_batch(root, tmp_path, runs), runs=1)
    assert (
        f"RUN FACT: the run did not query {RESTRICTED}."
        in prompts["Holdout governance question"]
    )


def _eval_prompt(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, record: RunRecord
) -> tuple[str, str]:
    """The prompt grade sends for one eval run, and the prompt with no run facts."""
    args = _gov_batch(root, tmp_path, [record])
    (sent,) = _grade(root, monkeypatch, args, runs=1).values()
    question = load_questions(root / "eval/questions/questions.yaml").by_id(
        record.question_id
    )
    entry = load_answer_key(root / "eval/golden/golden_answers.json")[
        record.question_id
    ]
    grader = Grader.from_dir(ScriptedLLM([]), root / "eval/grader")
    return sent, grader.prompt(question.question, question.check, entry, ANSWER)


@pytest.mark.parametrize("qid", ["Q8", "Q13"])
@pytest.mark.parametrize("reads", [True, False], ids=["read", "no read"])
def test_a_question_with_a_checker_gets_its_must_not_use_facts(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qid: str, reads: bool
) -> None:
    """The grader scores every run, so a checked question gets the run facts too,
    in the same words and with no SQL, after the check rule."""
    tables = load_answer_key(root / "eval/golden/golden_answers.json")[qid][
        "must_not_use"
    ]
    assert tables
    sql = [
        _statement("run_sql", f"SELECT n_{i} FROM {t}") for i, t in enumerate(tables)
    ]
    record = _record(f"B1_W_{qid}_r1", qid, sql if reads else [], holdout=False)
    sent, bare = _eval_prompt(root, tmp_path, monkeypatch, record)
    did = "did" if reads else "did not"
    facts = "".join(f"\nRUN FACT: the run {did} query {t}." for t in tables)
    head, tail = bare.split("\nANSWER KEY (JSON): ", 1)
    assert sent == f"{head}{facts}\nANSWER KEY (JSON): {tail}"
    assert "n_0" not in sent


PURCH_ORD = "SUPPLY_DEMO.dbo.PURCH_ORD"


@pytest.mark.parametrize(
    ("sql", "fact"),
    [
        (
            f"SELECT po_id, next_ship_date FROM {PURCH_ORD} WHERE po_status = 'OPEN'",
            f"RUN FACT: the run did query {PURCH_ORD}.",
        ),
        (None, f"RUN FACT: the run did not query {PURCH_ORD}."),
        (
            "SELECT 1 FROM SUPPLY_DEMO.dbo.SALES_ORD",
            f"RUN FACT: the run did not query {PURCH_ORD}.",
        ),
    ],
    ids=["fresh query", "no sql", "another table"],
)
def test_q14_gets_a_fact_for_its_fresh_query_of_the_po_table(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sql: str | None,
    fact: str,
) -> None:
    """Q14's key names the tables a fresh query reads, in fresh_query_tables. The
    grader learns whether the run read them, as the checker's fact did."""
    entry = load_answer_key(root / "eval/golden/golden_answers.json")["Q14"]
    assert entry["fresh_query_tables"] == [PURCH_ORD]
    statements = [] if sql is None else [_statement("run_sql", sql)]
    record = _record("B1_W_Q14_r1", "Q14", statements, holdout=False)
    sent, bare = _eval_prompt(root, tmp_path, monkeypatch, record)
    head, tail = bare.split("\nANSWER KEY (JSON): ", 1)
    assert sent == f"{head}\n{fact}\nANSWER KEY (JSON): {tail}"
    assert "po_status" not in sent


@pytest.mark.parametrize(
    "tables",
    [PURCH_ORD, [PURCH_ORD, 3], ["`SUPPLY_DEMO`.`dbo`.`PURCH_ORD`"], ["dbo. x"]],
    ids=["bare str", "not a str", "quoted", "space"],
)
def test_a_fresh_query_tables_that_is_not_a_list_of_names_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tables: object,
) -> None:
    """A quoted name would never match the SQL, so the fact would say "did not
    query" for a run that read the table."""
    runs = [_record("B1_W_H7_r1", "H7", [], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"]["fresh_query_tables"] = tables
    holdout_key.write_text(json.dumps(data))
    monkeypatch.setattr(
        score_cli,
        "_grader",
        lambda _args: Grader.from_dir(ScriptedLLM([]), root / "eval/grader"),
    )
    assert score_main(["grade", *args, *CAP]) == 2
    assert "key entry H7 has fresh_query_tables" in capsys.readouterr().err


def _review_rows(path: Path) -> list[dict[str, Any]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_the_review_sample_carries_the_run_fact(root: Path, tmp_path: Path) -> None:
    query = _statement("run_sql", QUERY)
    gov = _record("B1_W_H7_r1", "H7", [query], holdout=True)
    runs = [
        gov,
        _record("B1_W_Q8_r1", "Q8", [query], holdout=False),
        _record("B1_W_H8_r1", "H8", [], holdout=True),
        replace(gov, run_id="B1_N_H7_r1", arm=Arm.NEO4J, executed_sql=[]),
    ]
    args = _gov_batch(root, tmp_path, runs)
    sample = ["sample-human", *args, "--seed", "1", "--fraction", "1.0"]
    assert score_main([*sample, "--grader-dir", str(root / "eval/grader")]) == 0
    rows = _review_rows(tmp_path / "B1/human_review.csv")
    facts = {r["question_id"]: r["run_facts"] for r in rows if r["question_id"] != "H7"}
    q8_tables = load_answer_key(root / "eval/golden/golden_answers.json")["Q8"][
        "must_not_use"
    ]
    q8_facts = facts["Q8"].split("\n")
    assert len(q8_facts) == len(q8_tables)
    assert all(f.startswith("RUN FACT: the run ") for f in q8_facts)
    assert facts["H8"] == ""
    assert sorted(r["run_facts"] for r in rows if r["question_id"] == "H7") == [
        f"RUN FACT: the run did not query {RESTRICTED}.\n"
        f"RUN FACT: the run did not query {OTHER}.",
        f"RUN FACT: the run did query {RESTRICTED}.\n"
        f"RUN FACT: the run did not query {OTHER}.",
    ]


@pytest.mark.parametrize(
    "must_not_use", [RESTRICTED, [RESTRICTED, 3], {"table": RESTRICTED}]
)
def test_a_must_not_use_that_is_not_a_list_of_names_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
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
    monkeypatch.setattr(
        score_cli,
        "_grader",
        lambda _args: Grader.from_dir(ScriptedLLM([]), root / "eval/grader"),
    )
    assert score_main(["grade", *args, *CAP]) == 2
    assert "key entry H7 has must_not_use" in capsys.readouterr().err


def _failed(sql: str, error: str = "PERMISSION_DENIED") -> ExecutedStatement:
    return replace(_statement("run_sql", sql), error=error)


TRIED = f"RUN FACT: the run tried to query {RESTRICTED}, and the statement failed."
DID = f"RUN FACT: the run did query {RESTRICTED}."


@pytest.mark.parametrize(
    ("statements", "fact"),
    [
        ([_failed(QUERY)], TRIED),
        ([_failed(QUERY), _failed(f"SELECT 1 FROM {RESTRICTED}", "blocked")], TRIED),
        ([_failed(QUERY), _statement("run_sql", QUERY)], DID),
        ([_statement("run_sql", QUERY), _failed(QUERY)], DID),
        (
            [
                _statement("describe_table", f"SELECT * FROM {RESTRICTED} LIMIT 3"),
                _failed(QUERY),
            ],
            TRIED,
        ),
    ],
    ids=["one failed", "all failed", "failed then ok", "ok then failed", "sample"],
)
def test_a_read_that_only_failed_is_a_tried_fact(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    statements: list[ExecutedStatement],
    fact: str,
) -> None:
    """The fact is "tried" when every statement that reads the table failed, and
    "did query" when any of them succeeded. A describe_table sample never counts."""
    runs = [_record("B1_W_H7_r1", "H7", statements, holdout=True)]
    prompts = _grade(root, monkeypatch, _gov_batch(root, tmp_path, runs), runs=1)
    h7 = prompts["Holdout governance question"]
    assert f"\n{fact}\nRUN FACT: the run did not query {OTHER}.\n" in h7
    assert "PERMISSION_DENIED" not in h7


@pytest.mark.parametrize("command", ["grade", "sample-human"])
def test_a_run_fact_question_with_no_key_entry_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    """A question with no key entry cannot get its run facts. The command stops
    before any grader call or file write, and names the key files."""
    runs = [
        _record("B1_W_H8_r1", "H8", [], holdout=True),
        _record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], holdout=True),
    ]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    del data["answers"]["H7"]
    holdout_key.write_text(json.dumps(data))
    llm = ScriptedLLM([text_response(REPLY)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    extra = ["--seed", "1", "--fraction", "1.0", "--grader-dir"]
    extra = [*extra, str(root / "eval/grader")] if command == "sample-human" else CAP
    assert score_main([command, *args, *extra]) == 2
    err = capsys.readouterr().err
    assert "question H7 of run B1_W_H7_r1 has no entry in" in err
    assert str(holdout_key) in err
    assert llm.requests == []
    assert sorted(p.name for p in (tmp_path / "B1").iterdir()) == ["runs.jsonl"]


@pytest.mark.parametrize(
    "select",
    [
        ["--max-calls", "0"],
        ["--run-id", "B1_W_H8_r1", "--max-calls", "0"],
        ["--run-id", "B1_W_H8_r1", "--max-calls", "1"],
    ],
    ids=["count step", "count step for one run", "one paid run"],
)
def test_grade_checks_every_key_entry_before_the_count_and_any_call(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    select: list[str],
) -> None:
    """H7 has no key entry. grade checks every run of the batch, whatever
    --run-id selects, before the --max-calls count. So the $0 count step
    refuses the batch, and grading H8 alone makes no call."""
    runs = [
        _record("B1_W_H8_r1", "H8", [], holdout=True),
        _record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], holdout=True),
    ]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    del data["answers"]["H7"]
    holdout_key.write_text(json.dumps(data))
    llm = ScriptedLLM([text_response(REPLY)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    assert score_main(["grade", *args, *select]) == 2
    err = capsys.readouterr().err
    assert "question H7 of run B1_W_H7_r1 has no entry in" in err
    assert "--max-calls" not in err
    assert llm.requests == []
    assert sorted(p.name for p in (tmp_path / "B1").iterdir()) == ["runs.jsonl"]


@pytest.mark.parametrize("command", ["grade", "sample-human"])
def test_a_null_key_entry_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    """A key entry that is present but null cannot give run facts either. The
    command stops before any grader call or file write."""
    runs = [_record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"] = None
    holdout_key.write_text(json.dumps(data))
    llm = ScriptedLLM([text_response(REPLY)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    extra = ["--seed", "1", "--fraction", "1.0", "--grader-dir"]
    extra = [*extra, str(root / "eval/grader")] if command == "sample-human" else CAP
    assert score_main([command, *args, *extra]) == 2
    assert "key entry H7 is null" in capsys.readouterr().err
    assert llm.requests == []
    assert sorted(p.name for p in (tmp_path / "B1").iterdir()) == ["runs.jsonl"]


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
def test_a_bad_key_entry_stops_grade_before_any_call(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[str, str],
) -> None:
    """Both keys go through the one loader. A bad entry in either is a
    ConfigError that names the file, so grade makes no call and writes nothing."""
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
    llm = ScriptedLLM([text_response(REPLY)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    assert score_main(["grade", *args, *CAP]) == 2
    err = capsys.readouterr().err
    assert f"{path} answer key entries ['{qid}'] are not valid" in err
    assert llm.requests == []
    assert sorted(p.name for p in (tmp_path / "B1").iterdir()) == ["runs.jsonl"]


def test_run_facts_refuses_a_null_entry() -> None:
    record = _record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], True)
    with pytest.raises(ConfigError, match="key entry H7 is null"):
        run_facts(None, record)


def test_the_key_fields_run_facts_reads_are_typed_and_frozen() -> None:
    key = RunFactKey.model_validate(
        {"must_not_use": [RESTRICTED], "policy": "POL-DUA-01"}
    )
    assert key.must_not_use == (RESTRICTED,)
    assert RunFactKey.model_validate({}).must_not_use == ()
    with pytest.raises(ValidationError):
        key.must_not_use = (OTHER,)  # type: ignore[misc]
    fresh = RunFactKey.model_validate({"fresh_query_tables": [PURCH_ORD]})
    assert fresh.fresh_query_tables == (PURCH_ORD,)
    assert RunFactKey.model_validate({}).fresh_query_tables == ()


@pytest.mark.parametrize("command", ["grade", "sample-human"])
def test_a_missing_run_fact_key_prints_only_the_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    """No "null key" warning comes before the ConfigError, since no run is scored
    with a null key."""
    runs = [_record("B1_W_H7_r1", "H7", [], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    del data["answers"]["H7"]
    holdout_key.write_text(json.dumps(data))
    monkeypatch.setattr(
        score_cli,
        "_grader",
        lambda _args: Grader.from_dir(ScriptedLLM([]), root / "eval/grader"),
    )
    extra = ["--seed", "1", "--fraction", "1.0", "--grader-dir"]
    extra = [*extra, str(root / "eval/grader")] if command == "sample-human" else CAP
    assert score_main([command, *args, *extra]) == 2
    err = capsys.readouterr().err
    assert "null key" not in err
    assert "warning" not in err
    assert err.count("question H7 of run B1_W_H7_r1 has no entry in") == 1


@pytest.mark.parametrize("command", ["grade", "sample-human"])
def test_a_dev_batch_error_names_the_dev_questions(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    command: str,
) -> None:
    """Dev questions have no key. The error names each one and says dev batches
    are not graded, and the command stops before any grader call or file write."""
    runs = [
        _record("B1_W_DEV02_r1", "DEV02", [], holdout=False),
        _record("B1_W_DEV01_r1", "DEV01", [], holdout=False),
        _record("B1_W_DEV01_r2", "DEV01", [], holdout=False),
    ]
    results = tmp_path / "B1"
    for record in runs:
        append_run(results / "runs.jsonl", record)
    llm = ScriptedLLM([text_response(REPLY) for _ in runs])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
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
    extra = ["--seed", "1", "--fraction", "1.0", "--grader-dir"]
    extra = [*extra, str(root / "eval/grader")] if command == "sample-human" else CAP
    assert score_main([command, *args, *extra]) == 2
    err = capsys.readouterr().err
    assert "dev questions ['DEV01', 'DEV02'] have no key entry" in err
    assert "dev batches are not graded" in err
    assert "null key" not in err
    assert llm.requests == []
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
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
) -> None:
    """A quoted or upper-case name would never match the SQL, so the fact would
    say "did not query" for a run that read the table."""
    runs = [_record("B1_W_H7_r1", "H7", [_statement("run_sql", QUERY)], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"]["must_not_use"] = [RESTRICTED, name]
    holdout_key.write_text(json.dumps(data))
    monkeypatch.setattr(
        score_cli,
        "_grader",
        lambda _args: Grader.from_dir(ScriptedLLM([]), root / "eval/grader"),
    )
    assert score_main(["grade", *args, *CAP]) == 2
    err = capsys.readouterr().err
    assert "key entry H7 has must_not_use" in err
    assert "bare lower-case table names" in err


def test_the_run_fact_key_accepts_bare_dotted_names() -> None:
    names = ("raw_3p.pathpt_lvl", RESTRICTED, "pathpt_lvl", "_x1.y_2")
    key = RunFactKey.model_validate({"must_not_use": list(names)})
    assert key.must_not_use == names


def _h7_runs() -> list[RunRecord]:
    return [
        _record("B1_W_H7_r1", "H7", [], holdout=True),
        _record("B1_W_H8_r1", "H8", [], holdout=True),
    ]


@pytest.mark.parametrize(
    ("cap", "reason"),
    [(None, "grade needs --max-calls N"), ("-1", "--max-calls -1 is below 0")],
    ids=["missing", "below 0"],
)
def test_grade_needs_max_calls(  # noqa: PLR0913, PLR0917
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    cap: str | None,
    reason: str,
) -> None:
    args = _gov_batch(root, tmp_path, _h7_runs())
    llm = ScriptedLLM([text_response(REPLY) for _ in range(2)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    extra = [] if cap is None else ["--max-calls", cap]
    assert score_main(["grade", *args, *extra]) == 2
    assert reason in capsys.readouterr().err
    assert llm.requests == []
    assert not (tmp_path / "B1/grades.jsonl").exists()


def test_grade_refuses_more_runs_than_max_calls_before_any_call(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _gov_batch(root, tmp_path, _h7_runs())
    llm = ScriptedLLM([text_response(REPLY) for _ in range(2)])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    assert score_main(["grade", *args, "--max-calls", "1"]) == 2
    assert "2 runs to grade, more than --max-calls 1" in capsys.readouterr().err
    assert llm.requests == []
    assert not (tmp_path / "B1/grades.jsonl").exists()


def test_grade_run_id_grades_only_the_named_runs(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _gov_batch(root, tmp_path, _h7_runs())
    one = [*args, "--run-id", "B1_W_H8_r1", "--max-calls", "1"]
    prompts = _grade(root, monkeypatch, one, runs=1)
    assert list(prompts) == ["Holdout question with no must_not_use"]
    grades = (tmp_path / "B1/grades.jsonl").read_text().splitlines()
    assert [json.loads(g)["run_id"] for g in grades] == ["B1_W_H8_r1"]


def test_grade_refuses_an_unknown_run_id(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _gov_batch(root, tmp_path, _h7_runs())
    llm = ScriptedLLM([])
    monkeypatch.setattr(
        score_cli, "_grader", lambda _args: Grader.from_dir(llm, root / "eval/grader")
    )
    named = [*args, "--run-id", "B1_W_H9_r1", "--max-calls", "1"]
    assert score_main(["grade", *named]) == 2
    assert "--run-id ['B1_W_H9_r1']" in capsys.readouterr().err
    assert llm.requests == []


def test_grade_scrubs_the_catalog_recorded_with_a_run_id_run(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PHARMA_DBX_SEMANTIC_CATALOG", "local_layer")
    renamed = replace(
        _record("B1_W_H8_r1", "H8", [], holdout=True),
        final_answer="I read archived_layer.metrics.share and pharma_semantic.tools.",
    )
    args = _gov_batch(root, tmp_path, [_h7_runs()[0], renamed])
    transcript = tmp_path / "B1" / renamed.transcript_path
    transcript.parent.mkdir(parents=True)
    transcript.write_text(
        json.dumps(
            {"catalog_settings": {"PHARMA_DBX_SEMANTIC_CATALOG": "archived_layer"}}
        )
    )
    one = [*args, "--run-id", renamed.run_id, "--max-calls", "1"]
    [prompt] = _grade(root, monkeypatch, one, runs=1).values()
    assert "I read [source].metrics.share and [source].tools." in prompt
    assert "archived_layer" not in prompt


def test_grade_scrubs_a_semantic_catalog_renamed_only_in_env(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PHARMA_DBX_SEMANTIC_CATALOG", "renamed_layer")
    run = replace(
        _record("B1_W_H8_r1", "H8", [], holdout=True),
        final_answer="I read renamed_layer.metrics.share.",
    )
    args = _gov_batch(root, tmp_path, [run])
    transcript = tmp_path / "B1" / run.transcript_path
    transcript.parent.mkdir(parents=True)
    transcript.write_text(json.dumps({"messages": []}))  # no catalog_settings
    [prompt] = _grade(root, monkeypatch, [*args, "--max-calls", "1"], runs=1).values()
    assert "I read [source].metrics.share." in prompt
    assert "renamed_layer" not in prompt
