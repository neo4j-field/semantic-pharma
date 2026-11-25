"""Run facts: the grader learns whether a run read a must_not_use table.

Only a question with no checker gets them. A question with a checker, such as Q8
or Q13, gets the grader input it got before run facts existed.
"""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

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
from pharma_semantic.shared.tool_contract import Platform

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
        manifest_hash="abc",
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
    assert score_main(["grade", *args]) == 0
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


@pytest.mark.parametrize("qid", ["Q8", "Q13"])
def test_a_question_with_a_checker_gets_the_same_grader_input(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, qid: str
) -> None:
    runs = [
        _record(f"B1_W_{qid}_r1", qid, [_statement("run_sql", QUERY)], holdout=False)
    ]
    args = _gov_batch(root, tmp_path, runs)
    (sent,) = _grade(root, monkeypatch, args, runs=1).values()
    question = next(
        q
        for q in load_questions(root / "eval/questions/questions.yaml").questions
        if q.id == qid
    )
    entry = load_answer_key(root / "eval/golden/golden_answers.json")[qid]
    grader = Grader.from_dir(ScriptedLLM([]), root / "eval/grader")
    assert sent == grader.prompt(question.question, question.check, entry, ANSWER)
    assert "RUN FACT" not in sent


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
    assert facts == {"Q8": "", "H8": ""}
    assert sorted(r["run_facts"] for r in rows if r["question_id"] == "H7") == [
        f"RUN FACT: the run did not query {RESTRICTED}.\n"
        f"RUN FACT: the run did not query {OTHER}.",
        f"RUN FACT: the run did query {RESTRICTED}.\n"
        f"RUN FACT: the run did not query {OTHER}.",
    ]


def test_a_must_not_use_that_is_not_a_list_of_names_is_a_config_error(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    runs = [_record("B1_W_H7_r1", "H7", [], holdout=True)]
    args = _gov_batch(root, tmp_path, runs)
    holdout_key = Path(args[args.index("--holdout-key") + 1])
    data = json.loads(holdout_key.read_text())
    data["answers"]["H7"]["answer"]["must_not_use"] = RESTRICTED
    holdout_key.write_text(json.dumps(data))
    monkeypatch.setattr(
        score_cli,
        "_grader",
        lambda _args: Grader.from_dir(ScriptedLLM([]), root / "eval/grader"),
    )
    assert score_main(["grade", *args]) == 2
    assert "key entry H7 has must_not_use" in capsys.readouterr().err
