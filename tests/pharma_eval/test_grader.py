from __future__ import annotations

import hashlib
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


# The original experiment 1 prompt, word for word. Run facts must not change it.
GRADER_PROMPT_SHA256 = (
    "4270d1a1d46d9124c2214007ee8cf2a1ddc1c5620d6abf56e5e1aa3f944fd0a0"
)


def test_grader_prompt_file_is_unchanged(root: Path) -> None:
    data = (root / "eval/grader/grader_prompt.md").read_bytes()
    assert hashlib.sha256(data).hexdigest() == GRADER_PROMPT_SHA256


def test_run_facts_go_after_the_check_rule_and_change_nothing_else(
    root: Path,
) -> None:
    grader, _ = _grader(root)
    args = ("Q?", "rule", {"x": 1}, "answer")
    plain = grader.prompt(*args)
    assert plain == grader.prompt_template.format(
        question="Q?", check="rule", key='{"x": 1}', answer="answer"
    )
    assert grader.prompt(*args, run_facts=()) == plain
    facts = ("RUN FACT: the run did query a.b.", "RUN FACT: the run did not query c.")
    with_facts = grader.prompt(*args, run_facts=facts)
    assert with_facts == plain.replace(
        "CHECK RULE: rule\n", "CHECK RULE: rule\n" + "\n".join(facts) + "\n"
    )


@pytest.mark.parametrize("method", ["prompt", "grade"])
def test_a_bare_str_of_run_facts_is_refused(root: Path, method: str) -> None:
    """A str is a Sequence[str] too, so one fact passed bare would be split into
    one line per character. It is refused instead."""
    grader, llm = _grader(root)
    with pytest.raises(TypeError, match="run_facts must be a sequence of facts"):
        getattr(grader, method)(
            "Q?", "rule", {}, "answer", run_facts="RUN FACT: the run did query a."
        )
    assert llm.requests == []
