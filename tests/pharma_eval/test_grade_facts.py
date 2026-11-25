"""grade-facts: one fact-grader call per run with deferred facts, reused while the
prompt and model hash still match. Every test uses a scripted LLM and makes no
network call."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.fakes import ScriptedLLM, text_response
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, Role, RunRecord, append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.grader import Grader
from pharma_eval.scoring.mixed import check_sha256, key_subset, render_check
from pharma_eval.scoring.replay import load_answer_key
from pharma_eval.scoring.scores import FactGradeRow, read_checks, read_fact_grades

Q7, Q8, Q2 = "B1_W_Q7_r1", "B1_W_Q8_r1", "B1_W_Q2_r1"


def _record(run_id: str, *, qid: str, answer: str = "answer") -> RunRecord:
    return RunRecord(
        run_id=run_id,
        batch="B1",
        arm=Arm.WAREHOUSE,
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
        final_answer=answer,
        transcript_path=f"transcripts/{run_id}.json",
        raw_path=f"raw/{run_id}.jsonl",
    )


def _reply(score: float) -> Any:
    return text_response(
        json.dumps(
            {
                "score": score,
                "correct_facts": ["at risk"],
                "missed_or_wrong": [],
                "rationale": "The answer states each fact.",
            }
        )
    )


class _Graders:
    """Hands grade-facts a real Grader over a scripted LLM, and keeps every LLM."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.llms: list[ScriptedLLM] = []

    def script(self, *scores: float) -> ScriptedLLM:
        self.llms.append(ScriptedLLM([_reply(s) for s in scores]))
        return self.llms[-1]

    def __call__(self, _args: object) -> Grader:
        return Grader.from_dir(self.llms[-1], self.root / "eval/grader")


@pytest.fixture
def graders(root: Path, monkeypatch: pytest.MonkeyPatch) -> _Graders:
    graders = _Graders(root)
    monkeypatch.setattr(score_cli, "_grader", graders)
    return graders


def _batch(root: Path, results: Path, *runs: tuple[str, str]) -> list[str]:
    for run_id, qid in runs:
        append_run(results / "runs.jsonl", _record(run_id, qid=qid))
    args = [
        "--results-dir",
        str(results),
        "--questions",
        str(root / "eval/questions/questions.yaml"),
        "--key",
        str(root / "eval/golden/golden_answers.json"),
    ]
    assert score_main(["check", *args]) == 0
    return args


def _grade(args: list[str], model: str = "model-a") -> int:
    return score_main(["grade-facts", *args, "--grader-endpoint", model])


def test_grade_facts_grades_only_runs_with_deferred_facts(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q2, "Q2"))
    llm = graders.script(0.5)
    assert _grade(args) == 0
    assert len(llm.requests) == 1
    rows = read_fact_grades(tmp_path / "fact_grades.jsonl")
    assert list(rows) == [Q7]
    row = rows[Q7]
    deferred = read_checks(tmp_path / "checks.jsonl")[Q7].deferred
    q7 = load_questions(root / "eval/questions/questions.yaml").by_id("Q7")
    facts = [g for g in q7.grader_facts if g.name in deferred]
    entry = load_answer_key(root / "eval/golden/golden_answers.json")["Q7"]
    subset = key_subset("Q7", entry, facts)
    prompt = graders(None).prompt(q7.question, render_check(facts), subset, "answer")
    assert llm.requests[0]["messages"][0]["content"] == prompt
    assert (row.facts, row.owns_main) == (deferred, True)
    assert (row.score, row.verdict) == (0.5, "partial")
    assert row.check_sha256 == check_sha256(prompt, "model-a")


def test_a_run_with_no_deferred_facts_makes_no_call(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q2, "Q2"))
    llm = graders.script()
    assert _grade(args) == 0
    assert llm.requests == []
    assert read_fact_grades(tmp_path / "fact_grades.jsonl") == {}


def test_a_matching_hash_reuses_and_a_stale_hash_regrades(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    graders.script(1.0)
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    first = read_fact_grades(path)[Q7]
    assert graders.script().requests == []
    assert _grade(args) == 0
    assert graders.llms[-1].requests == []
    assert read_fact_grades(path)[Q7] == first
    stale = first.model_copy(update={"check_sha256": "0" * 64})
    path.write_text(stale.model_dump_json() + "\n")
    assert len(graders.script(0.0).responses) == 1
    assert _grade(args) == 0
    assert len(graders.llms[-1].requests) == 1
    assert read_fact_grades(path)[Q7].check_sha256 == first.check_sha256
    assert read_fact_grades(path)[Q7].score == 0.0


def test_a_run_that_stops_deferring_keeps_its_paid_fact_grade(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    graders.script(1.0, 1.0)
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    first = read_fact_grades(path)
    # Q7's re-run hit an infra error, so check writes no row and it defers nothing.
    rerun = replace(_record(Q7, qid="Q7"), infra_error="gateway timeout")
    append_run(tmp_path / "runs.jsonl", rerun)
    assert score_main(["check", *args]) == 0
    assert Q7 not in read_checks(tmp_path / "checks.jsonl")
    stale = first[Q8].model_copy(update={"check_sha256": "0" * 64})
    path.write_text(first[Q7].model_dump_json() + "\n" + stale.model_dump_json() + "\n")
    graders.script(0.5)
    assert _grade(args) == 0
    assert len(graders.llms[-1].requests) == 1
    rows = read_fact_grades(path)
    assert set(rows) == {Q7, Q8}
    assert rows[Q7] == first[Q7]
    assert (rows[Q8].score, rows[Q8].check_sha256) == (0.5, first[Q8].check_sha256)


def _hash(path: Path) -> str:
    return read_fact_grades(path)[Q7].check_sha256


def test_a_new_answer_key_or_model_changes_the_hash(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    path = tmp_path / "fact_grades.jsonl"
    graders.script(1.0)
    assert _grade(args) == 0
    seen = {_hash(path)}
    # A new model.
    graders.script(1.0)
    assert _grade(args, model="model-b") == 0
    assert len(graders.llms[-1].requests) == 1
    seen.add(_hash(path))
    # A re-run appends a new answer for the same run id.
    append_run(tmp_path / "runs.jsonl", _record(Q7, qid="Q7", answer="a new one"))
    assert score_main(["check", *args]) == 0
    graders.script(1.0)
    assert _grade(args, model="model-b") == 0
    assert len(graders.llms[-1].requests) == 1
    seen.add(_hash(path))
    # A new key value in a field the deferred facts name.
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    golden["answers"]["Q7"]["answer"]["trx_trend"] = "flat"
    key = tmp_path / "golden.json"
    key.write_text(json.dumps(golden))
    graders.script(1.0)
    assert _grade([*args, "--key", str(key)], model="model-b") == 0
    assert len(graders.llms[-1].requests) == 1
    seen.add(_hash(path))
    assert len(seen) == 4


def test_a_missing_key_field_stops_the_batch_before_any_call(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    q8 = load_questions(root / "eval/questions/questions.yaml").by_id("Q8")
    field = next(f for g in q8.grader_facts if not g.either for f in g.key_fields)
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    del golden["answers"]["Q8"]["answer"][field]
    key = tmp_path / "golden.json"
    key.write_text(json.dumps(golden))
    llm = graders.script(1.0, 1.0)
    assert _grade([*args, "--key", str(key)]) == 2
    err = capsys.readouterr().err
    assert "Q8" in err
    assert field in err
    assert llm.requests == []
    assert not (tmp_path / "fact_grades.jsonl").exists()


def test_grade_facts_refuses_a_check_row_that_differs_from_a_fresh_check(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    path = tmp_path / "checks.jsonl"
    row = read_checks(path)[Q7]
    path.write_text(
        row.model_copy(update={"deferred": row.deferred[:1]}).model_dump_json() + "\n"
    )
    llm = graders.script(1.0)
    assert _grade(args) == 2
    assert Q7 in capsys.readouterr().err
    assert llm.requests == []


def test_grade_facts_needs_the_check_file(
    tmp_path: Path, graders: _Graders, capsys: pytest.CaptureFixture[str]
) -> None:
    append_run(tmp_path / "runs.jsonl", _record(Q7, qid="Q7"))
    graders.script()
    assert _grade(["--results-dir", str(tmp_path)]) == 2
    assert "pharma-score check" in capsys.readouterr().err


def test_fact_grade_row_checks_its_verdict_and_hash() -> None:
    row = {
        "run_id": Q7,
        "facts": ["at risk"],
        "owns_main": True,
        "check_sha256": "a" * 64,
        "score": 0.5,
        "verdict": "partial",
        "correct_facts": [],
        "missed_or_wrong": ["at risk"],
        "rationale": "",
        "usage": {"input_tokens": 1},
    }
    assert FactGradeRow.model_validate(row).score == 0.5
    with pytest.raises(ValueError, match="verdict"):
        FactGradeRow.model_validate({**row, "verdict": "correct"})
    with pytest.raises(ValueError, match="check_sha256"):
        FactGradeRow.model_validate({**row, "check_sha256": "abc"})
    with pytest.raises(ValueError, match="facts"):
        FactGradeRow.model_validate({**row, "facts": []})
