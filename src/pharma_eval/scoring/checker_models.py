"""Inputs and facts shared by deterministic scoring rules."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from pharma_settings.resources import DEFAULT_NAMES, ResourceNames


class CheckerError(KeyError):
    """No rule exists for a checker name, or the key lacks a needed field."""


@dataclass(frozen=True)
class CheckInput:
    """What a rule sees: the final answer, the key, and the SQL the agent ran.

    executed_sql leaves out the harness's describe_table samples, which the agent
    did not write. A Genie statement counts: the agent asked for it.
    """

    answer: str
    key: dict[str, Any]
    executed_sql: Sequence[str] = ()
    resources: ResourceNames = DEFAULT_NAMES


@dataclass(frozen=True)
class Fact:
    name: str
    ok: bool
    main: bool = True
    detail: str = ""


@dataclass(frozen=True)
class CheckResult:
    score: float
    verdict: str
    facts: list[Fact] = field(default_factory=list)

    def failed(self) -> list[str]:
        return [f.name for f in self.facts if not f.ok]


def result_from_facts(facts: list[Fact]) -> CheckResult:
    if all(f.ok for f in facts):
        return CheckResult(1.0, "correct", facts)
    if all(f.ok for f in facts if f.main):
        return CheckResult(0.5, "partial", facts)
    return CheckResult(0.0, "incorrect", facts)


def _key(key: dict[str, Any], name: str) -> Any:
    try:
        return key[name]
    except KeyError as exc:
        raise CheckerError(f"answer key has no field {name!r}") from exc
