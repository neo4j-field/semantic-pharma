"""The holdout answer key, eval/golden/holdout_answers.json, read through typed models.

pharma-data golden --holdout writes the key. A read that fails raises
HoldoutKeyError; it never returns an empty key.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    JsonValue,
    Strict,
    StrictInt,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import ErrorDetails

HOLDOUT_ID = re.compile(r"H[1-9][0-9]*")
EVAL_ID = re.compile(r"Q[0-9]+")
DEV_ID = re.compile(r"DEV[0-9]+")


class HoldoutKeyError(ValueError):
    """Raised when the holdout key cannot be read or breaks its contract."""


class GoldenQuery(BaseModel):
    """One golden SQL statement the key builder ran for an answer."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    dialect: str = Field(min_length=1)
    catalog: str = Field(min_length=1)
    sql: str = Field(min_length=1)
    rows: StrictInt


class HoldoutEntry(BaseModel):
    """The key entry for one holdout question."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    answer: dict[str, JsonValue] = Field(min_length=1)
    check: str = Field(min_length=1)
    golden_sql: tuple[GoldenQuery, ...] = Field(min_length=1)

    @model_validator(mode="before")
    @classmethod
    def _not_empty(cls, data: Any) -> Any:
        if data == {}:
            raise ValueError("the entry is empty")
        return data


def _ids(pattern: re.Pattern[str], ids: list[str]) -> list[str]:
    return sorted(i for i in ids if pattern.fullmatch(i))


class HoldoutKey(BaseModel):
    """The holdout key: its data dates and fingerprint, its question set version
    and one entry per holdout question id."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    as_of: Annotated[date, Strict()]
    last_week_end: Annotated[date, Strict()]
    manifest_hash: str = Field(min_length=1)
    version: StrictInt = Field(gt=0)
    answers: dict[str, HoldoutEntry]

    @field_validator("answers")
    @classmethod
    def _holdout_ids(cls, answers: dict[str, HoldoutEntry]) -> dict[str, HoldoutEntry]:
        if not answers:
            raise ValueError("the key has no answers")
        ids = list(answers)
        if evals := _ids(EVAL_ID, ids):
            raise ValueError(
                f"eval question ids {evals} do not belong in the holdout key"
            )
        if dev := _ids(DEV_ID, ids):
            raise ValueError(f"dev question ids {dev} do not belong in the holdout key")
        if bad := sorted(set(ids) - set(_ids(HOLDOUT_ID, ids))):
            raise ValueError(f"ids {bad} are not H<number>")
        return answers


def _problem(error: ErrorDetails) -> str:
    where = ".".join(str(part) for part in error["loc"]) or "key"
    match error["type"]:
        case "missing":
            what = "missing"
        case "value_error":
            what = str(error.get("ctx", {}).get("error", error["msg"]))
        case _:
            what = error["msg"]
    return f"{where}: {what}"


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json object_pairs_hook: refuse a key that appears twice in one object."""
    seen: dict[str, Any] = {}
    for name, value in pairs:
        if name in seen:
            raise ValueError(f"duplicate key {name!r}")
        seen[name] = value
    return seen


def load_holdout_key(path: Path) -> HoldoutKey:
    """Read and validate the holdout key at path."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as exc:
        raise HoldoutKeyError(f"{path} does not exist") from exc
    except (OSError, UnicodeDecodeError) as exc:
        raise HoldoutKeyError(f"{path} cannot be read: {exc}") from exc
    try:
        # The first parse only finds repeated keys, which the model would drop.
        json.loads(text, object_pairs_hook=_unique_keys)
        return HoldoutKey.model_validate_json(text)
    except ValidationError as exc:
        problems = "; ".join(_problem(e) for e in exc.errors())
        raise HoldoutKeyError(f"{path} is not a valid holdout key: {problems}") from exc
    except ValueError as exc:
        raise HoldoutKeyError(f"{path} is not a valid holdout key: {exc}") from exc


def check_key_ids(key: HoldoutKey, path: Path, question_ids: Iterable[str]) -> None:
    """Raise HoldoutKeyError when the key at path has ids the question files lack."""
    extra = sorted(set(key.answers) - set(question_ids))
    if extra:
        raise HoldoutKeyError(
            f"{path} has entries {extra} that are not in the question file"
        )
