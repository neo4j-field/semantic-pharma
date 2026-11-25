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
    holdout: bool = False
    version: int | None = None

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


def _file_holdout(path: Path, data: dict[str, Any]) -> bool:
    value = data.get("holdout", False)
    if not isinstance(value, bool):
        raise QuestionSetError(f"{path}: holdout must be true or false, not {value!r}")
    return value


def _version(path: Path, data: dict[str, Any], holdout: bool) -> int | None:
    """The file's version. A holdout file must have one."""
    if "version" not in data:
        if holdout:
            raise QuestionSetError(f"{path} is a holdout file but has no version")
        return None
    value = data["version"]
    # bool is a subclass of int, so `version: true` must be refused by name.
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise QuestionSetError(
            f"{path}: version must be a positive integer, not {value!r}"
        )
    return value


def load_questions(path: Path, *, holdout: bool | None = None) -> QuestionSet:
    """Load a C2 question file and check ids are unique.

    The file's top-level `holdout: true` marks its questions as holdout. holdout
    says which kind of file the caller expects: True needs the flag, False refuses
    it, and None takes the file as it is.
    """
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "questions" not in data:
        raise QuestionSetError(f"{path} has no 'questions' list")
    is_holdout = _file_holdout(path, data)
    if holdout is True and not is_holdout:
        raise QuestionSetError(
            f"{path} is not a holdout file; it has no top-level holdout: true"
        )
    if holdout is False and is_holdout:
        raise QuestionSetError(
            f"{path} is a holdout file; pass it as the holdout questions"
        )
    version = _version(path, data, is_holdout)
    questions = tuple(_question(entry, is_holdout) for entry in data["questions"])
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        raise QuestionSetError(f"{path} has duplicate question ids")
    return QuestionSet(
        path=path,
        as_of=str(data.get("as_of", "")),
        questions=questions,
        holdout=is_holdout,
        version=version,
    )
