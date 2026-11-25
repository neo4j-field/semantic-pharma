"""The facts of a run that check marks deferred: every grader fact of its
question that is not an either fact, plus every either fact the checker failed.

Step 3 of Stage 2 deletes this module with the checker. Only check still uses it.
"""

from __future__ import annotations

from collections.abc import Sequence

from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import GraderFact, Question
from pharma_eval.scoring.checker import Fact, FactOwner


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
