from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_eval.agent.fakes import ScriptedLLM, text_response
from pharma_eval.scoring.grader import Grader, GraderError, Scrubber, clamp_score


def _grader(root: Path, *replies: str) -> tuple[Grader, ScriptedLLM]:
    llm = ScriptedLLM([text_response(r) for r in replies])
    return Grader.from_dir(llm, root / "eval/grader"), llm


def test_scrubber_hides_arm_identity(root: Path) -> None:
    scrubber = Scrubber.load(root / "eval/grader/scrub.yaml")
    text = scrubber.scrub("I used genie_ask and the Neo4j knowledge layer via run_sql.")
    assert "genie_ask" not in text
    assert "neo4j" not in text.lower()
    assert "[tool]" in text
    assert "[source]" in text
    assert "run_sql" in text


def test_grade_parses_and_clamps(root: Path) -> None:
    reply = json.dumps(
        {
            "score": 0.6,
            "correct_facts": ["a"],
            "missed_or_wrong": [],
            "rationale": "close",
        }
    )
    grader, llm = _grader(root, reply)
    result = grader.grade("Q?", "rule", {"x": 1}, "Answer via genie_ask.")
    assert result.score == 0.5
    assert result.verdict == "partial"
    sent = llm.requests[0]["messages"][0]["content"]
    assert "genie_ask" not in sent
    assert "Q?" in sent


def test_bad_reply_raises(root: Path) -> None:
    grader, _ = _grader(root, "not json")
    with pytest.raises(GraderError):
        grader.grade("Q?", "rule", {}, "answer")


@pytest.mark.parametrize(("raw", "snapped"), [(0.2, 0.0), (0.74, 0.5), (0.9, 1.0)])
def test_clamp(raw: float, snapped: float) -> None:
    assert clamp_score(raw) == snapped
