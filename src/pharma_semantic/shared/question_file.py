"""The one structural reader for C2 question files, eval/questions/*.yaml.

pharma_eval.questions builds its typed questions on top of this read, and the
Genie compile reads the dev set through it. It checks only the file's shape: a
mapping with a non-empty questions list, and a text id and question on every
entry. Each caller adds its own checks. It lives in pharma_semantic, the lowest
layer, because pharma_semantic imports neither pharma_data nor pharma_eval.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import yaml


class QuestionFileError(ValueError):
    """Raised when a question file cannot be read or has the wrong shape."""


@dataclass(frozen=True)
class QuestionEntry:
    """One entry of the questions list.

    fields holds the whole entry, id and question included, for callers that
    read more of it.
    """

    id: str
    question: str
    fields: Mapping[str, object]


@dataclass(frozen=True)
class QuestionFile:
    """A question file's top-level keys, without the questions, and its entries."""

    path: Path
    top: Mapping[str, object]
    entries: tuple[QuestionEntry, ...]


def question_key(text: str) -> str:
    """Fold a question's text for comparison.

    The text is NFKC normalized and casefolded. Each run of characters that
    are not letters or digits becomes one space.
    """
    text = unicodedata.normalize("NFKC", text)
    return re.sub(r"[\W_]+", " ", text.casefold()).strip()


def read_question_file(
    path: Path, kind: str, keys: frozenset[str] | None = None
) -> QuestionFile:
    """Read and shape-check the question file at path.

    kind names the file in a read error, such as "dev questions". When keys is
    given, the file may hold no other top-level key. Every failure raises
    QuestionFileError.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise QuestionFileError(f"cannot read the {kind} at {path}: {exc}") from exc
    except yaml.YAMLError as exc:
        raise QuestionFileError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise QuestionFileError(f"{path} is not a mapping with a 'questions' list")
    if keys is not None and (extra := sorted(set(data) - keys)):
        raise QuestionFileError(f"{path} has unknown keys {extra}")
    questions = data.get("questions")
    if not isinstance(questions, list):
        raise QuestionFileError(f"{path}: 'questions' is not a list")
    if not questions:
        raise QuestionFileError(f"{path} has no questions")
    entries = []
    for n, entry in enumerate(questions, 1):
        if not isinstance(entry, dict):
            raise QuestionFileError(f"{path}: question {n} is not a mapping")
        qid, text = entry.get("id"), entry.get("question")
        if not isinstance(qid, str) or not isinstance(text, str):
            raise QuestionFileError(
                f"{path}: question {n} needs a text id and question"
            )
        if not question_key(text):
            raise QuestionFileError(f"{path}: question {qid} has no question text")
        entries.append(QuestionEntry(qid, text, MappingProxyType(dict(entry))))
    top = {name: value for name, value in data.items() if name != "questions"}
    return QuestionFile(path, MappingProxyType(top), tuple(entries))


__all__ = [
    "QuestionEntry",
    "QuestionFile",
    "QuestionFileError",
    "question_key",
    "read_question_file",
]
