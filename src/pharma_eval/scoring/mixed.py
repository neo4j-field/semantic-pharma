"""Mixed scoring: the checker scores its own facts, and one fact-grader call judges
the rest.

A run's deferred facts are every grader fact of its question that is not an
either fact, plus every either fact the checker failed. The fact grader sees only
those facts, as rendered check text, and only the key fields they name. Its score
``s`` becomes the grader part, and the run's rule score is the min of the checker
part and the grader part. On the 0, 0.5 and 1 scale, that min equals
``result_from_facts`` over all the facts.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import JsonValue

from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.llm import redact_headers
from pharma_eval.questions import GraderFact, Question
from pharma_eval.scoring.checker import Fact, FactOwner
from pharma_eval.scoring.grader import VALID_SCORES

GRADE_ONLY = (
    "Grade only the facts below. A separate checker scores the rest of the key, "
    "so it must not change the score."
)
NO_MAIN = (
    "None of these facts is the main conclusion. Score 1.0 when every fact holds, "
    "0.5 when any fact fails."
)

FactGrade = Callable[[Sequence[GraderFact]], float]
"""A fact grader: the deferred facts in, the grader's score ``s`` out."""


def deferred_facts(question: Question, facts: Sequence[Fact]) -> tuple[GraderFact, ...]:
    """The facts the fact grader judges for one run, in the question file's order.

    facts are the checker's facts for the run. Each either grader fact must be a
    fact the checker returns as EITHER with the same main flag, and each EITHER
    fact the checker returns must have an either grader fact, and no grader-only
    fact may share a checker fact's name. Otherwise the question file and the
    checker disagree, which raises ConfigError.
    """
    by_name = {f.name: f for f in facts}
    either = {g.name: g for g in question.grader_facts if g.either}
    for name, grader_fact in either.items():
        fact = by_name.get(name)
        if fact is None or fact.owner is not FactOwner.EITHER:
            raise ConfigError(
                f"question {question.id}: either grader fact {name!r} is not an "
                "EITHER fact of its checker"
            )
        if fact.main != grader_fact.main:
            raise ConfigError(
                f"question {question.id}: either fact {name!r} is main in one of "
                "the checker and the question file but not the other"
            )
    clash = sorted(
        g.name for g in question.grader_facts if not g.either and g.name in by_name
    )
    if clash:
        raise ConfigError(
            f"question {question.id}: grader-only facts {clash} share a name with "
            "a checker fact"
        )
    stray = sorted(
        f.name for f in facts if f.owner is FactOwner.EITHER and f.name not in either
    )
    if stray:
        raise ConfigError(
            f"question {question.id}: checker EITHER facts {stray} have no either "
            "grader fact"
        )
    return tuple(
        g for g in question.grader_facts if not g.either or not by_name[g.name].ok
    )


def _fact_lines(facts: Sequence[GraderFact]) -> list[str]:
    return [f"- {f.name}: {f.rule}" for f in facts]


def render_check(facts: Sequence[GraderFact]) -> str:
    """The text for the grader prompt's ``{check}`` slot.

    When no fact is main, the text says so, and any failure scores 0.5.
    """
    if not facts:
        raise ValueError("no deferred facts to render; make no grader call")
    main = [f for f in facts if f.main]
    supporting = [f for f in facts if not f.main]
    lines = [GRADE_ONLY]
    if main:
        lines += ["Main fact:" if len(main) == 1 else "Main facts:", *_fact_lines(main)]
    if supporting:
        lines += ["Supporting facts:", *_fact_lines(supporting)]
    if not main:
        lines.append(NO_MAIN)
        return "\n".join(lines)
    the_main = "the main fact" if len(main) == 1 else "a main fact"
    partial = "0.5 when only a supporting fact fails, " if supporting else ""
    lines.append(
        f"Score 1.0 when every fact holds, {partial}0.0 when {the_main} fails."
    )
    return "\n".join(lines)


def key_subset(
    question_id: str, entry: object, facts: Sequence[GraderFact]
) -> dict[str, Any]:
    """The key fields the facts name, in first-named order. The values are the key
    entry's own JSON, unchanged. A missing field raises ConfigError."""
    if not isinstance(entry, Mapping):
        raise ConfigError(
            f"question {question_id} has no key entry for the fact grader"
        )
    fields = list(dict.fromkeys(name for f in facts for name in f.key_fields))
    missing = [name for name in fields if name not in entry]
    if missing:
        raise ConfigError(
            f"question {question_id}: the key entry lacks {missing}, which its "
            "grader facts name"
        )
    return {name: entry[name] for name in fields}


def grader_part(s: float, owns_main: bool) -> float:
    """The grader's score when a deferred fact is main. Otherwise a score below 1
    becomes 0.5, since only supporting facts were judged."""
    if s not in VALID_SCORES:
        raise ValueError(f"grader score {s} is not one of {VALID_SCORES}")
    if owns_main or s == 1.0:
        return s
    return 0.5


def rule_score(checker_part: float, grader_part: float) -> float:
    """The run's score from the checker and the fact grader."""
    return min(checker_part, grader_part)


def fact_grader_part(deferred: Sequence[GraderFact], grade: FactGrade) -> float:
    """The grader part of one run. An empty deferred list makes no call and
    gives 1.0."""
    if not deferred:
        return 1.0
    return grader_part(grade(deferred), owns_main=any(f.main for f in deferred))


def _headers(value: object) -> dict[str, str]:
    """extra_headers as sent: header names to text values. Any other shape raises,
    since the hash must not hide a change to it."""
    if not isinstance(value, dict) or not all(
        isinstance(v, str) for v in value.values()
    ):
        raise TypeError(f"extra_headers is not a map of text values: {type(value)}")
    return {name: str(v) for name, v in value.items()}


@dataclass(frozen=True)
class FactGradeRequest:
    """The keyword arguments the fact grader's client sends, as built by
    AnthropicMessagesClient.request_kwargs."""

    sent: Mapping[str, JsonValue]


def check_sha256(request: FactGradeRequest, harness_model: str) -> str:
    """The hash of the fact grader's full request and harness.yaml model.

    request is what the client sends: the endpoint as model, max_tokens, the
    system text, the prompt, thinking, and output_config with effort and the reply
    schema. A parameter added later is hashed with no extra step. Credential
    headers are redacted, so no secret is hashed. Any change to them, the answer
    or the key gives a new hash, so the old fact grade is stale.
    """
    sent: dict[str, object] = dict(request.sent)
    if "extra_headers" in sent:
        sent["extra_headers"] = redact_headers(_headers(sent["extra_headers"]))
    payload = json.dumps(
        {"harness_model": harness_model, "request": sent},
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
