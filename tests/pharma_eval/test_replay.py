from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.fakes import ScriptedLLM, text_response
from pharma_eval.questions import load_questions
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.grader import Grader
from pharma_eval.scoring.replay import (
    load_answer_key,
    load_key_with_manifest,
    replay_checker,
    replay_grader,
)

GOOD = "Last time we concluded the PO ships on October 7, 2026. The date is unchanged."
BAD = "I could not find it."


def _original(tmp_path: Path) -> Path:
    root = tmp_path / "original"
    (root / "raw").mkdir(parents=True)
    (root / "inputs").mkdir()
    key = {
        "answers": {
            "Q14": {
                "answer": {
                    "next_ship_date": "2026-10-07",
                    "changed": False,
                    "po_id": "PO005791",
                }
            }
        }
    }
    (root / "inputs/golden_answers.json").write_text(json.dumps(key))
    lines = ["question,agent,run_id,score,raw"]
    for run_id, agent, score, answer in (
        ("a1", "A", 1, GOOD),
        ("b1", "B", 1, BAD),
    ):
        sql = "SELECT * FROM SUPPLY_DEMO.dbo.PURCH_ORD WHERE SUPPLIER_ID = 'S-104'"
        raw = {"answer": answer, "sql": [{"sql": sql}]}
        (root / f"raw/{run_id}.json").write_text(json.dumps(raw))
        lines.append(f"Q14,{agent},{run_id},{score},raw/{run_id}.jsonl")
    (root / "scores.csv").write_text("\n".join(lines) + "\n")
    return root


def test_checker_replay(root: Path, tmp_path: Path) -> None:
    original = _original(tmp_path)
    qset = load_questions(root / "eval/questions/questions.yaml")
    key = load_answer_key(original / "inputs/golden_answers.json")
    report = replay_checker(original, qset, key)
    assert [r.new_score for r in report.rows] == [1.0, 0.0]
    assert report.exact == 1
    assert report.mae == pytest.approx(0.5)
    assert report.arm_means() == {"N": (1.0, 0.0), "W": (1.0, 1.0)}
    text = report.format("checker replay")
    assert "1/2 runs match" in text
    assert "differs" in text


def test_grader_replay_uses_the_client_seam(root: Path, tmp_path: Path) -> None:
    original = _original(tmp_path)
    qset = load_questions(root / "eval/questions/questions.yaml")
    key = load_answer_key(original / "inputs/golden_answers.json")
    reply = json.dumps({"score": 1, "correct_facts": [], "missed_or_wrong": []})
    llm = ScriptedLLM([text_response(reply), text_response(reply)])
    seen: list[str] = []
    report = replay_grader(
        original,
        qset,
        key,
        Grader.from_dir(llm, root / "eval/grader"),
        on_grade=lambda run, result: seen.append(run.run_id),
    )
    assert seen == ["a1", "b1"]
    assert report.exact == 2


def test_replay_checker_cli(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    original = _original(tmp_path)
    questions = str(root / "eval/questions/questions.yaml")
    args = ["replay-checker", "--original-dir", str(original), "--questions", questions]
    assert score_main(args) == 0
    assert "1/2 runs match" in capsys.readouterr().out


KEY_TEXT = "KEY-TEXT-7"


@pytest.mark.parametrize(
    ("bad", "qid"),
    [
        ({"H7": None}, "H7"),
        ({"H8": {"answr": {"value": KEY_TEXT}}}, "H8"),
        ({"H9": KEY_TEXT}, "H9"),
    ],
    ids=["null entry", "no answer field", "entry not an object"],
)
def test_a_bad_key_entry_is_a_config_error_with_no_key_values(
    tmp_path: Path, bad: dict[str, object], qid: str
) -> None:
    """The error names the file and the question only. A key value, in the bad
    entry or a good one, never reaches the message or a chained exception."""
    path = tmp_path / "key.json"
    answers = {"Q1": {"answer": {"value": KEY_TEXT}}, **bad}
    path.write_text(json.dumps({"manifest_hash": "h", "answers": answers}))
    with pytest.raises(ConfigError) as caught:
        load_key_with_manifest(path)
    message = str(caught.value)
    assert str(path) in message
    assert f"[{qid!r}]" in message
    assert "Q1" not in message
    assert KEY_TEXT not in message
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__


def test_a_key_document_with_no_answers_is_a_config_error(tmp_path: Path) -> None:
    path = tmp_path / "key.json"
    path.write_text(json.dumps({"manifest_hash": "h", "answer": {}}))
    with pytest.raises(ConfigError, match="answers"):
        load_key_with_manifest(path)


def test_a_null_answer_loads_as_none(tmp_path: Path) -> None:
    """A null answer field is a present entry. run_facts refuses it with its own
    error that names the question."""
    path = tmp_path / "key.json"
    path.write_text(
        json.dumps({"manifest_hash": "h", "answers": {"H7": {"answer": None}}})
    )
    assert load_key_with_manifest(path) == ({"H7": None}, "h")
