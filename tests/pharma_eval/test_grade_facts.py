"""grade-facts: one fact-grader call per run with deferred facts, reused while the
hash of the full request still matches. A fake gateway hands the real client a
scripted SDK, so every test makes no network call."""

from __future__ import annotations

import gzip
import json
import shutil
from collections.abc import Callable, Generator, Sequence
from dataclasses import replace
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Any, NoReturn

import httpx2
import pytest
import yaml
from anthropic.types import Message, TextBlock, Usage
from pydantic import ValidationError

from pharma_eval.agent.config import ConfigError, load_harness_config
from pharma_eval.agent.fakes import ScriptedLLM
from pharma_eval.agent.llm import Gateway
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, Role, RunRecord, append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring import grader as grader_module
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.grader import Grader
from pharma_eval.scoring.mixed import (
    FactGradeRequest,
    check_sha256,
    key_subset,
    render_check,
)
from pharma_eval.scoring.recording import CapturingTransport
from pharma_eval.scoring.replay import load_answer_key
from pharma_eval.scoring.scores import FactGradeRow, read_checks, read_fact_grades
from pharma_semantic.shared.cli_common import EXIT_FAILED, EXIT_OK

from .scores_fixtures import _MANIFEST_HASH

Q7, Q8, Q2, Q1 = "B1_W_Q7_r1", "B1_W_Q8_r1", "B1_W_Q2_r1", "B1_W_Q1_r1"
# The id the stub responses carry. It differs from every endpoint the tests send,
# as a gateway endpoint name differs from the model id it serves.
RESPONSE_MODEL = "claude-opus-5-5-20261101"
REFUSAL = (
    "config error: runs {runs} have deferred facts and no checker score; run "
    "pharma-score grade-facts\n"
)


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
        manifest_hash=_MANIFEST_HASH,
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


def _message(score: float, model: str, text: str | None = None) -> Message:
    """A reply with score, or with text as the raw reply instead."""
    reply = {
        "score": score,
        "correct_facts": ["at risk"],
        "missed_or_wrong": [],
        "rationale": "The answer states each fact.",
    }
    return Message(
        id="msg_stub",
        type="message",
        role="assistant",
        model=model,
        content=[
            TextBlock(type="text", text=json.dumps(reply) if text is None else text)
        ],
        stop_reason="end_turn",
        stop_sequence=None,
        usage=Usage(
            input_tokens=10,
            output_tokens=5,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        ),
    )


class _Stream:
    """What messages.stream opens: one final message."""

    def __init__(self, message: Message) -> None:
        self.message = message

    def __enter__(self) -> _Stream:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def get_final_message(self) -> Message:
        return self.message


class _Messages:
    """The SDK's messages resource. Each call takes the next scripted score or
    raw reply text, or raises the next scripted exception, and keeps the request
    it was sent. The response of call i carries models[i], or RESPONSE_MODEL."""

    def __init__(
        self, replies: Sequence[float | str | Exception], models: Sequence[str] = ()
    ) -> None:
        self.replies = list(replies)
        self.models = list(models)
        self.requests: list[dict[str, Any]] = []

    def stream(self, **kwargs: Any) -> _Stream:
        self.requests.append(kwargs)
        index = len(self.requests) - 1
        reply = self.replies[index]
        if isinstance(reply, Exception):
            raise reply
        model = self.models[index] if self.models else RESPONSE_MODEL
        if isinstance(reply, str):
            return _Stream(_message(0.0, model, text=reply))
        return _Stream(_message(reply, model))


class _Graders:
    """Stands in for Gateway, so grade-facts builds its real client over the last
    scripted SDK. Keeps every script."""

    def __init__(self) -> None:
        self.scripts: list[_Messages] = []

    def script(
        self, *replies: float | str | Exception, models: Sequence[str] = ()
    ) -> _Messages:
        self.scripts.append(_Messages(replies, models))
        return self.scripts[-1]

    def from_env(self, _harness: object) -> _Graders:
        return self

    def auth(self) -> None:
        return None

    def check_sign_in(self, _auth: object) -> None:
        return None

    def sdk_client(
        self, _auth: object, *, max_retries: int, transport: object = None
    ) -> SimpleNamespace:
        return SimpleNamespace(messages=self.scripts[-1])


@pytest.fixture
def graders(monkeypatch: pytest.MonkeyPatch) -> _Graders:
    graders = _Graders()
    monkeypatch.setattr(score_cli, "Gateway", graders)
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


def _grade(args: list[str], model: str = "model-a", max_calls: int = 9) -> int:
    return score_main(
        [
            "grade-facts",
            *args,
            "--grader-endpoint",
            model,
            "--max-calls",
            str(max_calls),
        ]
    )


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
    grader = Grader.from_dir(ScriptedLLM([]), root / "eval/grader")
    prompt = grader.prompt(q7.question, render_check(facts), subset, "answer")
    sent = llm.requests[0]
    assert sent["messages"] == [{"role": "user", "content": prompt}]
    assert sent["model"] == "model-a"
    assert (row.facts, row.owns_main) == (deferred, True)
    assert (row.score, row.verdict) == (0.5, "partial")
    harness = load_harness_config(root / "eval/config/harness.yaml")
    assert row.check_sha256 == check_sha256(FactGradeRequest(sent), harness.model)


def test_a_run_whose_deferred_facts_are_not_main_does_not_own_main(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q1, "Q1"))
    graders.script(0.0)
    assert _grade(args) == 0
    row = read_fact_grades(tmp_path / "fact_grades.jsonl")[Q1]
    q1 = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    assert row.facts == tuple(g.name for g in q1.grader_facts)
    assert not any(g.main for g in q1.grader_facts)
    assert row.owns_main is False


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
    assert graders.scripts[-1].requests == []
    assert read_fact_grades(path)[Q7] == first
    stale = first.model_copy(update={"check_sha256": "0" * 64})
    path.write_text(stale.model_dump_json() + "\n")
    assert len(graders.script(0.0).replies) == 1
    assert _grade(args) == 0
    assert len(graders.scripts[-1].requests) == 1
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
    assert len(graders.scripts[-1].requests) == 1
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
    assert len(graders.scripts[-1].requests) == 1
    seen.add(_hash(path))
    # A re-run appends a new answer for the same run id.
    append_run(tmp_path / "runs.jsonl", _record(Q7, qid="Q7", answer="a new one"))
    assert score_main(["check", *args]) == 0
    graders.script(1.0)
    assert _grade(args, model="model-b") == 0
    assert len(graders.scripts[-1].requests) == 1
    seen.add(_hash(path))
    # A new key value in a field the deferred facts name.
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    golden["answers"]["Q7"]["answer"]["trx_trend"] = "flat"
    key = tmp_path / "golden.json"
    key.write_text(json.dumps(golden))
    graders.script(1.0)
    assert _grade([*args, "--key", str(key)], model="model-b") == 0
    assert len(graders.scripts[-1].requests) == 1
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
        "response_model": RESPONSE_MODEL,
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


def test_fact_grade_row_refuses_a_bad_score_and_an_extra_field() -> None:
    row = {
        "run_id": Q7,
        "facts": ["at risk"],
        "owns_main": True,
        "check_sha256": "a" * 64,
        "response_model": RESPONSE_MODEL,
        "score": 0.5,
        "verdict": "partial",
        "correct_facts": [],
        "missed_or_wrong": [],
        "rationale": "",
        "usage": {},
    }
    with pytest.raises(ValidationError, match=r"score 0\.7 and verdict partial differ"):
        FactGradeRow.model_validate({**row, "score": 0.7})
    with pytest.raises(ValidationError, match="extra_forbidden"):
        FactGradeRow.model_validate({**row, "response": "text"})


def _lines(path: Path) -> dict[str, str]:
    """Each fact_grades.jsonl line as written, by run id."""
    return {
        json.loads(line)["run_id"]: line
        for line in path.read_text(encoding="utf-8").splitlines()
    }


def test_a_run_whose_check_row_stops_deferring_keeps_its_fact_grade(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    graders.script(1.0)
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    before = path.read_text(encoding="utf-8")
    checks = tmp_path / "checks.jsonl"
    row = read_checks(checks)[Q7]
    passed = tuple(f.model_copy(update={"ok": True}) for f in row.facts)
    update = {
        "deferred": (),
        "score": 1.0,
        "checker_part": 1.0,
        "verdict": "correct",
        "facts": passed,
    }
    checks.write_text(row.model_copy(update=update).model_dump_json() + "\n")
    script = graders.script()
    assert _grade(args) == 0
    assert script.requests == []
    assert path.read_text(encoding="utf-8") == before


def test_a_write_keeps_the_lines_of_runs_it_did_not_grade_byte_for_byte(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    graders.script(1.0, 1.0)
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    rows = read_fact_grades(path)
    # Another writer's layout: compact, with the fields in model order.
    kept = rows[Q8].model_dump_json()
    stale = rows[Q7].model_copy(update={"check_sha256": "0" * 64}).model_dump_json()
    path.write_text(stale + "\n" + kept + "\n", encoding="utf-8")
    script = graders.script(0.5)
    assert _grade(args) == 0
    assert len(script.requests) == 1
    lines = _lines(path)
    assert list(lines) == [Q7, Q8]
    assert lines[Q8] == kept
    assert read_fact_grades(path)[Q7].score == 0.5


def test_a_crash_keeps_every_paid_row_and_a_stale_row_is_never_used(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    graders.script(1.0, 1.0)
    assert _grade(args, model="endpoint-a") == 0
    path = tmp_path / "fact_grades.jsonl"
    before = _lines(path)
    old = read_fact_grades(path)
    graders.script(0.5, RuntimeError("connection dropped"))
    with pytest.raises(RuntimeError, match="connection dropped"):
        _grade(args, model="endpoint-b")
    after = _lines(path)
    assert list(after) == [Q7, Q8]
    assert after[Q8] == before[Q8]
    new = read_fact_grades(path)[Q7]
    assert new.score == 0.5
    assert new.check_sha256 != old[Q7].check_sha256
    # scores refuses Q8, whose only row is stale. The rule_score merge in wave 3
    # will read only rows with the current hash.
    capsys.readouterr()
    assert score_main(["scores", "--results-dir", str(tmp_path)]) == 2
    assert capsys.readouterr().err == REFUSAL.format(runs=[Q7, Q8])
    # The next batch reuses Q7's new row and regrades Q8's stale one.
    script = graders.script(0.0)
    assert _grade(args, model="endpoint-b") == 0
    assert len(script.requests) == 1
    rows = read_fact_grades(path)
    assert rows[Q7] == new
    assert rows[Q8].score == 0.0
    assert rows[Q8].check_sha256 != old[Q8].check_sha256


def test_a_completed_run_with_no_check_row_stops_the_batch_before_any_call(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q8, "Q8"))
    for run_id, qid in ((Q7, "Q7"), (Q1, "Q1")):
        append_run(tmp_path / "runs.jsonl", _record(run_id, qid=qid))
    script = graders.script(1.0, 1.0, 1.0)
    capsys.readouterr()
    assert _grade(args) == 2
    assert capsys.readouterr().err == _no_row_error(
        tmp_path, {Q1: STALE.format(qid="Q1"), Q7: STALE.format(qid="Q7")}
    )
    assert script.requests == []
    assert not (tmp_path / "fact_grades.jsonl").exists()


STALE = "checks.jsonl is older than the run; run pharma-score check again"
NO_KEY = "question {qid} has no key entry, so check skips it; add it to the answer key"
CHECKER_ERROR = (
    "the {qid} checker raises on it, and pharma-score check prints why; fix the "
    "key entry or the checker rule"
)


def _no_row_error(results: Path, causes: dict[str, str]) -> str:
    why = "; ".join(f"{run_id}: {cause}" for run_id, cause in causes.items())
    return (
        f"config error: runs {list(causes)} have no row in "
        f"{results / 'checks.jsonl'}: {why}\n"
    )


def _key_without(
    root: Path, tmp_path: Path, edit: Callable[[dict[str, Any]], None]
) -> Path:
    golden = json.loads((root / "eval/golden/golden_answers.json").read_text())
    edit(golden["answers"])
    key = tmp_path / "golden.json"
    key.write_text(json.dumps(golden))
    return key


@pytest.mark.parametrize(
    ("edit", "cause"),
    [
        (lambda answers: answers.pop("Q7"), NO_KEY),
        (lambda answers: answers["Q7"].update(answer={}), CHECKER_ERROR),
    ],
    ids=["no key entry", "checker error"],
)
def test_a_run_check_skips_names_why_and_a_second_check_does_not_hide_it(
    edit: Callable[[dict[str, Any]], None],
    cause: str,
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    key = _key_without(root, tmp_path, edit)
    results = tmp_path / "results"
    args = [*_batch(root, results, (Q7, "Q7"), (Q8, "Q8")), "--key", str(key)]
    script = graders.script(1.0)
    for _attempt in (1, 2):
        assert score_main(["check", *args]) == 0
        capsys.readouterr()
        assert _grade(args) == 2
        err = capsys.readouterr().err
        assert err == _no_row_error(results, {Q7: cause.format(qid="Q7")})
    assert script.requests == []


def test_a_run_of_a_question_with_no_checker_needs_no_check_row(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    data = yaml.safe_load((root / "eval/questions/questions.yaml").read_text())
    for question in data["questions"]:
        if question["id"] == "Q1":
            question["checker"] = None
    questions = tmp_path / "questions.yaml"
    questions.write_text(yaml.safe_dump(data, sort_keys=False))
    results = tmp_path / "results"
    args = [*_batch(root, results, (Q7, "Q7")), "--questions", str(questions)]
    append_run(results / "runs.jsonl", _record(Q1, qid="Q1"))
    script = graders.script(1.0)
    assert _grade(args) == 0
    assert len(script.requests) == 1
    assert list(read_fact_grades(results / "fact_grades.jsonl")) == [Q7]


def test_two_lines_for_one_run_raise_naming_the_run(tmp_path: Path) -> None:
    row = FactGradeRow(
        run_id=Q7,
        facts=("at risk",),
        owns_main=True,
        check_sha256="a" * 64,
        response_model=RESPONSE_MODEL,
        score=1.0,
        verdict="correct",
        correct_facts=(),
        missed_or_wrong=(),
        rationale="first",
        usage={},
    )
    second = row.model_copy(update={"rationale": "second"})
    other = row.model_copy(update={"run_id": Q8})
    path = tmp_path / "fact_grades.jsonl"
    path.write_text(
        "".join(r.model_dump_json() + "\n" for r in (row, other, second, second))
    )
    with pytest.raises(ConfigError) as caught:
        read_fact_grades(path)
    assert str(caught.value) == (
        f"{path} has more than one line for runs {[Q7]}; one run has one fact grade"
    )


def test_a_failed_rename_leaves_the_old_file_byte_for_byte(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Two grade-facts runs on one folder at once are a known limit: no lock."""
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    graders.script(1.0, 1.0)
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    rows = read_fact_grades(path)
    stale = rows[Q7].model_copy(update={"check_sha256": "0" * 64})
    before = (
        stale.model_dump_json() + "\n" + rows[Q8].model_dump_json() + "\n"
    ).encode()
    path.write_bytes(before)

    def fail(_self: Path, _target: object) -> Path:
        raise OSError("rename failed")

    monkeypatch.setattr(Path, "replace", fail)
    script = graders.script(0.5)
    with pytest.raises(OSError, match="rename failed"):
        _grade(args)
    assert len(script.requests) == 1
    assert path.read_bytes() == before


Change = Callable[[Path, pytest.MonkeyPatch], list[str]]


def _setting(keys: tuple[str, ...], value: object) -> Change:
    """Writes harness.yaml with one setting changed, and points at it."""

    def change(base: Path, _monkeypatch: pytest.MonkeyPatch) -> list[str]:
        config = base / "changed-config"
        config.mkdir()
        data = yaml.safe_load((base / "config/harness.yaml").read_text())
        node = data
        for key in keys[:-1]:
            node = node[key]
        assert node[keys[-1]] != value
        node[keys[-1]] = value
        (config / "harness.yaml").write_text(yaml.safe_dump(data))
        return ["--config-dir", str(config)]

    return change


def _grader_file(name: str, edit: Callable[[str], str]) -> Change:
    """Copies the grader dir with one file changed, and points at it."""

    def change(base: Path, _monkeypatch: pytest.MonkeyPatch) -> list[str]:
        grader_dir = base / "changed-grader"
        shutil.copytree(base / "grader", grader_dir)
        path = grader_dir / name
        path.write_text(edit(path.read_text(encoding="utf-8")), encoding="utf-8")
        return ["--grader-dir", str(grader_dir)]

    return change


def _system(_base: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    monkeypatch.setattr(grader_module, "GRADER_SYSTEM", "You are a lenient grader.")
    return []


def _schema(text: str) -> str:
    schema = json.loads(text)
    schema["description"] = "a changed reply schema"
    return json.dumps(schema)


HASH_INPUTS: dict[str, Change] = {
    "endpoint override": lambda _b, _m: ["--grader-endpoint", "endpoint-b"],
    "harness endpoint": _setting(("llm", "endpoint"), "endpoint-b"),
    "harness model": _setting(("model",), "claude-other"),
    "effort": _setting(("effort",), "low"),
    "max_tokens": _setting(("max_tokens",), 8000),
    "thinking display": _setting(("thinking_display",), "omitted"),
    "system text": _system,
    "reply schema": _grader_file("grader_schema.json", _schema),
    "prompt template": _grader_file("grader_prompt.md", lambda t: t + "\nBe brief.\n"),
}


@pytest.mark.parametrize("name", HASH_INPUTS)
def test_changing_one_request_input_changes_the_hash(
    name: str,
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    base = tmp_path / "base"
    (base / "config").mkdir(parents=True)
    shutil.copy(root / "eval/config/harness.yaml", base / "config/harness.yaml")
    shutil.copytree(root / "eval/grader", base / "grader")
    results = tmp_path / "results"
    flags = [
        *_batch(root, results, (Q7, "Q7")),
        "--config-dir",
        str(base / "config"),
        "--grader-dir",
        str(base / "grader"),
    ]
    path = results / "fact_grades.jsonl"
    graders.script(1.0)
    assert score_main(["grade-facts", *flags, "--max-calls", "1"]) == 0
    first = read_fact_grades(path)[Q7].check_sha256
    # Changing nothing keeps the hash, so nothing is graded again.
    unchanged = graders.script()
    assert score_main(["grade-facts", *flags, "--max-calls", "1"]) == 0
    assert unchanged.requests == []
    assert read_fact_grades(path)[Q7].check_sha256 == first
    changed = graders.script(1.0)
    extra = HASH_INPUTS[name](base, monkeypatch)
    assert score_main(["grade-facts", *flags, *extra, "--max-calls", "1"]) == 0
    assert len(changed.requests) == 1
    assert read_fact_grades(path)[Q7].check_sha256 != first


def test_a_row_records_the_response_model_not_the_request_model(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    script = graders.script(1.0, models=["claude-served-model"])
    assert _grade(args, model="endpoint-a") == 0
    assert script.requests[0]["model"] == "endpoint-a"
    row = read_fact_grades(tmp_path / "fact_grades.jsonl")[Q7]
    assert row.response_model == "claude-served-model"


@pytest.mark.parametrize("blank", ["", " "])
def test_a_response_with_no_model_id_keeps_the_reply_and_raises(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
    blank: str,
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    reply = {"score": 1.0, "correct_facts": [], "missed_or_wrong": []}
    text = json.dumps(reply | {"rationale": MARKER})
    script = graders.script(text, models=[blank])
    capsys.readouterr()
    assert _grade(args, model="endpoint-a") == 2
    out, err = capsys.readouterr()
    assert err.endswith(
        f"config error: run {Q7}: the fact grader's response from endpoint-a has "
        "no model id, so its row could not say which model graded it\n"
    )
    assert MARKER not in out + err
    assert len(script.requests) == 1
    assert not (tmp_path / "fact_grades.jsonl").exists()
    harness = load_harness_config(root / "eval/config/harness.yaml")
    failures = (tmp_path / "fact_grade_failures.jsonl").read_text().splitlines()
    assert [json.loads(line) for line in failures] == [
        {
            "run_id": Q7,
            "check_sha256": check_sha256(
                FactGradeRequest(script.requests[0]), harness.model
            ),
            "reply": text,
            "error": "response has no model id",
        }
    ]
    assert score_main(["scores", "--results-dir", str(tmp_path)]) == 2
    assert Q7 in capsys.readouterr().err


def test_fact_grade_row_needs_a_response_model() -> None:
    row = {
        "run_id": Q7,
        "facts": ["at risk"],
        "owns_main": True,
        "check_sha256": "a" * 64,
        "score": 1.0,
        "verdict": "correct",
        "correct_facts": [],
        "missed_or_wrong": [],
        "rationale": "",
        "usage": {},
    }
    with pytest.raises(ValidationError, match="response_model"):
        FactGradeRow.model_validate(row)
    with pytest.raises(ValidationError, match="response_model"):
        FactGradeRow.model_validate({**row, "response_model": " "})


def _mixed_error(path: Path, ids: dict[str, list[str]]) -> str:
    return (
        f"config error: {path} rows record more than one response model, {ids}; "
        "one file holds one grader model, so move it aside to grade under "
        "another\n"
    )


def test_matching_stored_ids_reuse_and_mixed_stored_ids_raise_before_any_call(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"), (Q1, "Q1"))
    graders.script(1.0, 1.0, 1.0, models=["a", "a", "a"])
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    reuse = graders.script()
    assert _grade(args) == 0
    assert reuse.requests == []
    rows = read_fact_grades(path)
    rows[Q1] = rows[Q1].model_copy(update={"response_model": "b"})
    rows[Q7] = rows[Q7].model_copy(update={"check_sha256": "0" * 64})
    path.write_text("".join(r.model_dump_json() + "\n" for r in rows.values()))
    script = graders.script(1.0, models=["a"])
    capsys.readouterr()
    assert _grade(args) == 2
    assert capsys.readouterr().err == _mixed_error(path, {"a": [Q7, Q8], "b": [Q1]})
    assert script.requests == []


def test_a_new_row_with_another_id_is_written_and_then_the_run_raises(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"), (Q1, "Q1"))
    script = graders.script(1.0, 0.5, 0.0, models=["a", "b", "b"])
    capsys.readouterr()
    assert _grade(args) == 2
    path = tmp_path / "fact_grades.jsonl"
    assert capsys.readouterr().err.endswith(_mixed_error(path, {"a": [Q7], "b": [Q8]}))
    assert len(script.requests) == 2
    rows = read_fact_grades(path)
    assert {r: rows[r].response_model for r in rows} == {Q7: "a", Q8: "b"}


def test_scores_refuses_fact_grades_with_mixed_ids(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    graders.script(1.0, 1.0, models=["a", "a"])
    assert _grade(args) == 0
    path = tmp_path / "fact_grades.jsonl"
    rows = read_fact_grades(path)
    rows[Q8] = rows[Q8].model_copy(update={"response_model": "b"})
    path.write_text("".join(r.model_dump_json() + "\n" for r in rows.values()))
    capsys.readouterr()
    assert score_main(["scores", "--results-dir", str(tmp_path)]) == 2
    assert capsys.readouterr().err == _mixed_error(path, {"a": [Q7], "b": [Q8]})


MARKER = "MARKER-7f3a-quoted-key-value"


def test_a_bad_fact_grade_row_error_quotes_no_row_value(tmp_path: Path) -> None:
    row = {
        "run_id": Q7,
        "facts": ["at risk"],
        "owns_main": True,
        "check_sha256": "a" * 64,
        "response_model": RESPONSE_MODEL,
        "score": 0.7,
        "verdict": "partial",
        "correct_facts": [MARKER],
        "missed_or_wrong": [MARKER],
        "rationale": MARKER,
        "usage": {},
    }
    path = tmp_path / "fact_grades.jsonl"
    # pydantic quotes a short wrong-type value whole, and a long one cut short.
    short = {**row, "run_id": Q8, "score": 1.0, "verdict": "correct"}
    short["correct_facts"] = MARKER
    path.write_text(json.dumps(row) + "\n" + json.dumps(short) + "\n")
    with pytest.raises(ConfigError) as caught:
        read_fact_grades(path)
    text = str(caught.value)
    assert MARKER not in text
    assert f"runs {[Q7, Q8]}" in text
    assert "score 0.7 and verdict partial differ" in text
    assert f"{Q8}: correct_facts: Input should be a valid tuple" in text


@pytest.mark.parametrize(
    ("bad", "error"),
    [
        (f'{{"rationale": "{MARKER}"', "line 3 is not JSON: "),
        (f'{{"rationale": "{MARKER}"}}', "line 3 is not a row with a run_id"),
        (f'["{MARKER}"]', "line 3 is not a row with a run_id"),
    ],
)
def test_a_line_that_is_not_a_row_raises_naming_its_number(
    tmp_path: Path, bad: str, error: str
) -> None:
    path = tmp_path / "fact_grades.jsonl"
    path.write_text(f'{{"run_id": "{Q7}"}}\n\n{bad}\n', encoding="utf-8")
    with pytest.raises(ConfigError) as caught:
        read_fact_grades(path)
    assert str(caught.value).startswith(f"{path} {error}")
    assert MARKER not in str(caught.value)


def test_an_unparseable_reply_is_kept_and_the_batch_goes_on(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    bad = f"Here is my grade: {MARKER}"
    script = graders.script(bad, 1.0)
    capsys.readouterr()
    assert _grade(args) == EXIT_FAILED != EXIT_OK
    out, err = capsys.readouterr()
    assert MARKER not in out
    assert MARKER not in err
    assert err == (
        f"fact grader replies of runs {[Q7]} did not parse; a rerun of grade-facts "
        "retries them\n"
    )
    assert len(script.requests) == 2
    rows = read_fact_grades(tmp_path / "fact_grades.jsonl")
    assert list(rows) == [Q8]
    failures = [
        json.loads(line)
        for line in (tmp_path / "fact_grade_failures.jsonl").read_text().splitlines()
    ]
    harness = load_harness_config(root / "eval/config/harness.yaml")
    assert failures == [
        {
            "run_id": Q7,
            "check_sha256": check_sha256(
                FactGradeRequest(script.requests[0]), harness.model
            ),
            "reply": bad,
            "error": failures[0]["error"],
        }
    ]
    assert failures[0]["error"].startswith("unparseable grader reply")
    # No row, so scores still refuses the failed run.
    assert score_main(["scores", "--results-dir", str(tmp_path)]) == 2
    assert Q7 in capsys.readouterr().err
    # A rerun that fails again adds a line and keeps the first.
    again = graders.script(f"still {MARKER}")
    assert _grade(args) == EXIT_FAILED
    assert len(again.requests) == 1
    assert MARKER not in "".join(capsys.readouterr())
    assert len((tmp_path / "fact_grade_failures.jsonl").read_text().splitlines()) == 2
    # A rerun with a good reply grades it and keeps the failure lines.
    retry = graders.script(0.5)
    assert _grade(args) == EXIT_OK
    assert len(retry.requests) == 1
    assert read_fact_grades(tmp_path / "fact_grades.jsonl")[Q7].score == 0.5
    assert len((tmp_path / "fact_grade_failures.jsonl").read_text().splitlines()) == 2


def _many(root: Path, results: Path, count: int) -> tuple[list[str], list[str]]:
    run_ids = [f"B1_W_Q7_r{n}" for n in range(1, count + 1)]
    return _batch(root, results, *((run_id, "Q7") for run_id in run_ids)), run_ids


def test_more_runs_to_grade_than_max_calls_grades_none(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args, _ = _many(root, tmp_path, 74)
    script = graders.script(*([1.0] * 74))
    capsys.readouterr()
    assert _grade(args, max_calls=1) == 2
    out, err = capsys.readouterr()
    assert out == "0 fact grades still match; grading 74 runs, --max-calls 1\n"
    assert err == (
        "config error: 74 runs to grade, more than --max-calls 1; raise --max-calls "
        "or name runs with --run-id\n"
    )
    assert script.requests == []
    assert not (tmp_path / "fact_grades.jsonl").exists()


def test_one_run_id_with_max_calls_one_sends_one_request(
    root: Path, tmp_path: Path, graders: _Graders
) -> None:
    args, run_ids = _many(root, tmp_path, 3)
    script = graders.script(1.0, 1.0, 1.0)
    assert _grade([*args, "--run-id", run_ids[1]], max_calls=1) == 0
    assert len(script.requests) == 1
    assert list(read_fact_grades(tmp_path / "fact_grades.jsonl")) == [run_ids[1]]


def test_grade_facts_needs_max_calls(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    script = graders.script(1.0)
    capsys.readouterr()
    assert score_main(["grade-facts", *args, "--grader-endpoint", "model-a"]) == 2
    assert capsys.readouterr().err == (
        "config error: grade-facts needs --max-calls N, the most fact-grader calls "
        "this run may make\n"
    )
    assert script.requests == []


def test_an_unknown_run_id_grades_none(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q2, "Q2"))
    script = graders.script(1.0)
    capsys.readouterr()
    assert _grade([*args, "--run-id", Q7, "--run-id", Q2, "--run-id", "B9"]) == 2
    assert capsys.readouterr().err == (
        f"config error: --run-id {[Q2, 'B9']} are not runs with deferred facts in "
        f"{tmp_path}\n"
    )
    assert script.requests == []


def test_the_count_line_prints_before_the_first_request(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    script = graders.script(1.0, 1.0)
    stream = script.stream
    printed: list[str] = []

    def watched(**kwargs: Any) -> object:
        printed.append(capsys.readouterr().out)
        return stream(**kwargs)

    script.stream = watched  # type: ignore[method-assign]
    capsys.readouterr()
    assert _grade(args, max_calls=2) == 0
    assert printed[0] == "0 fact grades still match; grading 2 runs, --max-calls 2\n"


TOKEN = "dapi-TOKEN-5c1e"
CANNED_HEADERS = {
    "content-type": "text/event-stream",
    "content-encoding": "gzip",
    "x-request-id": "req-1",
    "x-databricks-org-id": "1234567890",
    "authorization": f"Bearer {TOKEN}",
}


class _TokenAuth(httpx2.Auth):
    def auth_flow(
        self, request: httpx2.Request
    ) -> Generator[httpx2.Request, httpx2.Response]:
        request.headers["Authorization"] = f"Bearer {TOKEN}"
        yield request


class _HttpGateway:
    """Stands in for Gateway with the real SDK over a MockTransport that serves
    one canned gzip stream, so --record-response sees a real HTTP response."""

    def __init__(self, body: str) -> None:
        self.body = body
        self.requests: list[httpx2.Request] = []

    def from_env(self, _harness: object) -> _HttpGateway:
        return self

    def auth(self) -> httpx2.Auth:
        return _TokenAuth()

    def check_sign_in(self, _auth: object) -> None:
        return None

    def sdk_client(
        self,
        auth: httpx2.Auth,
        *,
        max_retries: int,
        transport: CapturingTransport | None = None,
    ) -> object:
        mock = httpx2.MockTransport(self._serve)
        if transport is not None:
            transport.inner = mock
        gateway = Gateway(host="gateway.invalid", profile="test")
        return gateway.sdk_client(auth, max_retries=0, transport=transport or mock)

    def _serve(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        content = gzip.compress(self.body.encode())
        return httpx2.Response(200, headers=CANNED_HEADERS, content=content)


def _recording(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    body: str,
) -> tuple[list[str], _HttpGateway]:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    gateway = _HttpGateway(body)
    monkeypatch.setattr(score_cli, "Gateway", gateway)
    return [*args, "--run-id", Q7, "--record-response"], gateway


def test_record_response_writes_the_one_response_with_allowed_headers(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    sse_body: Callable[[str, str], str],
) -> None:
    reply = {"score": 1.0, "correct_facts": [], "missed_or_wrong": []}
    body = sse_body(RESPONSE_MODEL, json.dumps(reply | {"rationale": MARKER}))
    args, gateway = _recording(root, tmp_path, monkeypatch, body)
    path = tmp_path / "fact_grade_response.json"
    capsys.readouterr()
    assert _grade([*args, str(path)], model="endpoint-a", max_calls=1) == 0
    assert MARKER not in "".join(capsys.readouterr())
    assert len(gateway.requests) == 1
    assert gateway.requests[0].headers["authorization"] == f"Bearer {TOKEN}"
    text = path.read_text(encoding="utf-8")
    assert TOKEN not in text
    assert json.loads(text) == {
        "source": "recorded",
        "date": date.today().isoformat(),
        "endpoint": "endpoint-a",
        "status": 200,
        "headers": {"content-type": "text/event-stream"},
        "body": body,
    }
    row = read_fact_grades(tmp_path / "fact_grades.jsonl")[Q7]
    assert row.response_model == RESPONSE_MODEL
    assert not path.with_name(path.name + ".tmp").exists()


def test_record_response_writes_nothing_when_no_row_is_written(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sse_body: Callable[[str, str], str],
) -> None:
    args, gateway = _recording(
        root, tmp_path, monkeypatch, sse_body(RESPONSE_MODEL, f"no JSON {MARKER}")
    )
    path = tmp_path / "fact_grade_response.json"
    assert _grade([*args, str(path)], max_calls=1) == EXIT_FAILED
    assert len(gateway.requests) == 1
    assert not path.exists()


RECORD_ONE = (
    "config error: --record-response needs exactly one --run-id and --max-calls "
    "1, so the file holds one paid response\n"
)


@pytest.mark.parametrize(
    ("run_ids", "max_calls"),
    [((), 1), ((Q7, Q8), 1), ((Q7,), 2), ((Q7,), 0), ((Q7, Q7), 1)],
)
def test_record_response_needs_one_run_id_and_max_calls_one(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
    run_ids: tuple[str, ...],
    max_calls: int,
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"), (Q8, "Q8"))
    script = graders.script(1.0, 1.0)
    named = [arg for run_id in run_ids for arg in ("--run-id", run_id)]
    path = tmp_path / "fact_grade_response.json"
    capsys.readouterr()
    assert (
        _grade([*args, *named, "--record-response", str(path)], max_calls=max_calls)
        == 2
    )
    assert capsys.readouterr().err == RECORD_ONE
    assert script.requests == []
    assert not path.exists()


def _refused(
    args: list[str],
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
    path: Path,
) -> str:
    """Runs --record-response for Q7 and returns stderr; it must send nothing."""
    script = graders.script(1.0)
    capsys.readouterr()
    record = ["--run-id", Q7, "--record-response", str(path)]
    assert _grade([*args, *record], max_calls=1) == 2
    assert script.requests == []
    return capsys.readouterr().err


def test_record_response_never_overwrites_a_recording(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "fact_grade_response.json"
    path.write_text("old", encoding="utf-8")
    args = _batch(root, tmp_path, (Q7, "Q7"))
    assert _refused(args, graders, capsys, path) == (
        f"config error: --record-response {path} already exists; a recording is "
        "never overwritten\n"
    )
    assert path.read_text(encoding="utf-8") == "old"


def test_record_response_needs_its_folder(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "fixtures" / "fact_grade_response.json"
    args = _batch(root, tmp_path, (Q7, "Q7"))
    assert _refused(args, graders, capsys, path) == (
        f"config error: --record-response {path}: folder {path.parent} does not exist\n"
    )


@pytest.mark.parametrize("flag", ["record", "question"])
def test_record_response_refuses_a_holdout_run(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    flag: str,
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    runs, questions = score_cli._runs, score_cli._questions
    if flag == "record":
        monkeypatch.setattr(
            score_cli,
            "_runs",
            lambda d: [replace(r, holdout=True) for r in runs(d)],
        )
    else:
        monkeypatch.setattr(
            score_cli,
            "_questions",
            lambda p: {i: replace(q, holdout=True) for i, q in questions(p).items()},
        )
    path = tmp_path / "fact_grade_response.json"
    assert _refused(args, graders, capsys, path) == (
        f"config error: run {Q7} is a holdout run; --record-response never "
        "records one, since the reply can quote its key and the file is "
        "committed\n"
    )


def test_record_response_refuses_a_run_whose_grade_still_matches(
    root: Path,
    tmp_path: Path,
    graders: _Graders,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    graders.script(1.0)
    assert _grade(args) == 0
    path = tmp_path / "fact_grade_response.json"
    assert _refused(args, graders, capsys, path).endswith(
        f"config error: run {Q7} has a fact grade that still matches, so "
        "--record-response would record no call\n"
    )


LIVE_GUARD = "live Gateway in tests"


@pytest.fixture
def sockets(monkeypatch: pytest.MonkeyPatch) -> list[httpx2.Request]:
    """Every request that reaches a real httpx2 socket transport, which then
    fails, so a missing guard is seen and still sends nothing. With no Databricks
    env, a real Gateway.from_env raises ConfigError before any sign-in."""
    monkeypatch.delenv("DATABRICKS_HOST", raising=False)
    monkeypatch.delenv("DATABRICKS_CONFIG_PROFILE", raising=False)
    sent: list[httpx2.Request] = []

    def handle(_self: httpx2.HTTPTransport, request: httpx2.Request) -> NoReturn:
        sent.append(request)
        raise AssertionError("a test request reached a socket transport")

    monkeypatch.setattr(httpx2.HTTPTransport, "handle_request", handle)
    return sent


def _guard(caught: pytest.ExceptionInfo[BaseException]) -> tuple[str, str]:
    return type(caught.value).__name__, str(caught.value)


def test_an_unstubbed_grade_facts_raises_the_live_guard(
    root: Path, tmp_path: Path, sockets: list[httpx2.Request]
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    with pytest.raises(BaseException) as caught:
        score_main(["grade-facts", *args, "--max-calls", "1"])
    assert _guard(caught) == ("LiveClientInTests", LIVE_GUARD)
    assert sockets == []
    assert not (tmp_path / "fact_grades.jsonl").exists()


class _PassThroughGateway(_HttpGateway):
    """A fake gateway that hands the CLI's own transport to the real SDK as it
    is, so only the guard on CapturingTransport stops the request."""

    def sdk_client(
        self,
        auth: httpx2.Auth,
        *,
        max_retries: int,
        transport: CapturingTransport | None = None,
    ) -> object:
        gateway = Gateway(host="gateway.invalid", profile="test")
        return gateway.sdk_client(auth, max_retries=0, transport=transport)


def test_an_unstubbed_record_transport_raises_the_live_guard(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    sockets: list[httpx2.Request],
) -> None:
    args = _batch(root, tmp_path, (Q7, "Q7"))
    monkeypatch.setattr(score_cli, "Gateway", _PassThroughGateway(""))
    path = tmp_path / "fact_grade_response.json"
    record = ["--run-id", Q7, "--record-response", str(path)]
    with pytest.raises(BaseException) as caught:
        score_main(["grade-facts", *args, *record, "--max-calls", "1"])
    assert _guard(caught) == ("LiveClientInTests", LIVE_GUARD)
    assert sockets == []
    assert not path.exists()
