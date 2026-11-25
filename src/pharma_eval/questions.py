"""C2 question sets: load and validate eval/questions/*.yaml."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictStr,
    StringConstraints,
    ValidationError,
)

from pharma_data.question_header import QuestionHeaderError, read_header
from pharma_eval.records import Role
from pharma_semantic.shared.question_file import QuestionFileError, read_question_file
from pharma_semantic.shared.tool_contract import Platform

POLICY_IDS = frozenset(
    {"POL-DUA-01", "POL-PHI-02", "POL-IC-03", "POL-GOV-04", "POL-AGT-05"}
)


class QuestionSetError(ValueError):
    """Raised when a question file breaks the C2 contract."""


# Step 3 of Stage 2 deletes GraderFact and grader_facts with the checker.
@dataclass(frozen=True)
class GraderFact:
    """One fact the fact grader judges for a question.

    rule is one sentence the grader can judge. either marks a fact the checker
    passes when it reads it for certain and defers to the grader otherwise.
    key_fields names the golden answer fields the grader gets for the fact.
    """

    name: str
    main: bool
    rule: str
    either: bool
    key_fields: tuple[str, ...]


_Text = Annotated[StrictStr, StringConstraints(strip_whitespace=True, min_length=1)]


class _GraderFactEntry(BaseModel):
    """A grader_facts entry as the YAML file writes it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: _Text
    main: StrictBool
    rule: _Text
    either: StrictBool
    key_fields: tuple[_Text, ...] = Field(min_length=1)


class _GraderFacts(BaseModel):
    """The grader_facts list of one question."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    grader_facts: tuple[_GraderFactEntry, ...] = ()


def _grader_facts(entry: dict[str, Any]) -> tuple[GraderFact, ...]:
    """Validate a question's grader_facts. A question without the key has none."""
    raw = {"grader_facts": entry["grader_facts"]} if "grader_facts" in entry else {}
    try:
        parsed = _GraderFacts.model_validate(raw)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in exc.errors()
        )
        raise QuestionSetError(f"question {entry['id']}: {problems}") from exc
    facts = tuple(
        GraderFact(
            name=fact.name,
            main=fact.main,
            rule=fact.rule,
            either=fact.either,
            key_fields=fact.key_fields,
        )
        for fact in parsed.grader_facts
    )
    names = [fact.name for fact in facts]
    if dupes := sorted({name for name in names if names.count(name) > 1}):
        raise QuestionSetError(
            f"question {entry['id']}: duplicate grader fact {', '.join(dupes)}"
        )
    return facts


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
    grader_facts: tuple[GraderFact, ...] = ()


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
        grader_facts=_grader_facts(entry),
    )


def load_questions(path: Path, *, holdout: bool | None = None) -> QuestionSet:
    """Load a C2 question file and check ids are unique.

    The file's top-level `holdout: true` marks its questions as holdout. holdout
    says which kind of file the caller expects: True needs the flag, False refuses
    it, and None takes the file as it is.
    """
    try:
        read = read_question_file(path, "questions")
    except QuestionFileError as exc:
        raise QuestionSetError(str(exc)) from exc
    top = dict(read.top)
    try:
        header = read_header(top)
    except QuestionHeaderError as exc:
        raise QuestionSetError(f"{path}: {exc}") from exc
    is_holdout = header.holdout
    if holdout is True and not is_holdout:
        raise QuestionSetError(
            f"{path} is not a holdout file; it has no top-level holdout: true"
        )
    if holdout is False and is_holdout:
        raise QuestionSetError(
            f"{path} is a holdout file; pass it as the holdout questions"
        )
    questions = tuple(
        _question(dict(entry.fields), is_holdout) for entry in read.entries
    )
    ids = [q.id for q in questions]
    if len(ids) != len(set(ids)):
        raise QuestionSetError(f"{path} has duplicate question ids")
    return QuestionSet(
        path=path,
        as_of=str(top.get("as_of", "")),
        questions=questions,
        holdout=is_holdout,
        version=header.version,
    )
