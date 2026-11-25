"""The Pydantic base, string-list type and error wording for the knowledge files.

Each knowledge file is checked by a Pydantic input model, then converted to the
frozen dataclasses in ``knowledge_schema``. A failed check raises
``KnowledgeError`` with one line per problem, each naming the file and the
failing field, such as ``policies.yaml:policies[0].owner: expected a string``.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, BeforeValidator, ConfigDict, ValidationError
from pydantic_core import ErrorDetails

from .knowledge_schema import KnowledgeError


class Input(BaseModel):
    """One mapping in a knowledge file. An unknown key is an error."""

    model_config = ConfigDict(extra="forbid", frozen=True)


def _one_or_many(raw: object) -> object:
    match raw:
        case None:
            return ()
        case str():
            return (raw,)
    return raw


class AtKeyError(ValueError):
    """A failed check on a mapping, reported at one of its keys."""

    def __init__(self, key: str, problem: str) -> None:
        super().__init__(problem)
        self.key = key


Strs = Annotated[tuple[str, ...], BeforeValidator(_one_or_many)]
"""A list of strings. A lone string is a list of one, and null is empty."""

_WORDING = {
    "string_type": "expected a string",
    "tuple_type": "expected a list",
    "list_type": "expected a list",
    "dict_type": "expected a mapping, got {kind}",
    "model_type": "expected a mapping, got {kind}",
    "int_type": "expected an integer",
    "bool_type": "expected true or false",
}
_KEY_ERRORS = {"missing": "missing keys", "extra_forbidden": "unknown keys"}


def _where(file: str, loc: tuple[int | str, ...]) -> str:
    """``file:key[0].field`` for a Pydantic error location."""
    path = "".join(f"[{p}]" if isinstance(p, int) else f".{p}" for p in loc)
    return f"{file}:{path.removeprefix('.')}" if path else file


def _line(file: str, error: ErrorDetails) -> str:
    loc = tuple(error["loc"])
    if error["type"] == "value_error":
        cause = error.get("ctx", {}).get("error", error["msg"])
        if isinstance(cause, AtKeyError):
            loc = (*loc, cause.key)
        problem = str(cause)
    else:
        wording = _WORDING.get(error["type"], error["msg"])
        problem = wording.format(kind=type(error["input"]).__name__)
    return f"{_where(file, loc)}: {problem}"


def describe(file: str, errors: list[ErrorDetails]) -> str:
    """One line per problem. Missing and unknown keys are listed per mapping."""
    keys: dict[tuple[str, str], list[str]] = {}
    lines = []
    for error in errors:
        if label := _KEY_ERRORS.get(error["type"]):
            *parent, key = error["loc"]
            keys.setdefault((_where(file, tuple(parent)), label), []).append(str(key))
        else:
            lines.append(_line(file, error))
    grouped = [
        f"{where}: {label} {sorted(names)}" for (where, label), names in keys.items()
    ]
    return "\n".join(grouped + lines)


def parse[M: BaseModel](model: type[M], data: object, file: str) -> M:
    """Check ``data`` read from ``file`` against ``model``."""
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise KnowledgeError(describe(file, exc.errors())) from exc
