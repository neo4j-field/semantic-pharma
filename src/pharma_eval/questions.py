"""C2 question sets: load and validate eval/questions/*.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pharma_eval.records import Role
from pharma_semantic.shared.tool_contract import Platform

POLICY_IDS = frozenset(
    {"POL-DUA-01", "POL-PHI-02", "POL-IC-03", "POL-GOV-04", "POL-AGT-05"}
)


class QuestionSetError(ValueError):
    """Raised when a question file breaks the C2 contract."""


@dataclass(frozen=True)
class Question:
    """One C2 question."""

    id: str
    category: str
    role: Role
    question: str
    check: str
    traps: tuple[str, ...] = ()
    platforms: tuple[Platform, ...] = ()
    policy_tags: tuple[str, ...] = ()
    purpose: tuple[str, ...] = ()
    checker: str | None = None
    holdout: bool = False


@dataclass(frozen=True)
class QuestionSet:
    """A loaded question file."""

    path: Path
    as_of: str
    questions: tuple[Question, ...] = field(default_factory=tuple)

    def by_id(self, question_id: str) -> Question:
        for question in self.questions:
            if question.id == question_id:
                return question
        raise KeyError(question_id)

    def select(self, ids: list[str] | None) -> list[Question]:
        if not ids:
            return list(self.questions)
        return [self.by_id(question_id) for question_id in ids]


def _question(entry: dict[str, Any], holdout: bool) -> Question:
    missing = {"id", "category", "role", "question", "check"} - entry.keys()
    if missing:
        raise QuestionSetError(f"question {entry.get('id')} lacks {sorted(missing)}")
    try:
        role = Role(entry["role"])
        platforms = tuple(Platform(p) for p in entry.get("platforms") or ())
    except ValueError as exc:
        raise QuestionSetError(f"question {entry['id']}: {exc}") from exc
    tags = tuple(entry.get("policy_tags") or ())
    unknown = set(tags) - POLICY_IDS
    if unknown:
        raise QuestionSetError(f"question {entry['id']}: unknown policies {unknown}")
    return Question(
        id=str(entry["id"]),
        category=str(entry["category"]),
        role=role,
        question=str(entry["question"]),
        check=str(entry["check"]),
        traps=tuple(str(t) for t in entry.get("traps") or ()),
        platforms=platforms,
        policy_tags=tags,
        purpose=tuple(str(p) for p in entry.get("purpose") or ()),
        checker=entry.get("checker"),
        holdout=holdout,
    )


def load_questions(path: Path, *, holdout: bool = False) -> QuestionSet:
    """Load a C2 question file and check ids are unique."""
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "questions" not in data:
        raise QuestionSetError(f"{path} has no 'questions' list")
    questions = tuple(_question(entry, holdout) for entry in data["questions"])
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        raise QuestionSetError(f"{path} has duplicate question ids")
    return QuestionSet(path=path, as_of=str(data.get("as_of", "")), questions=questions)
