"""The typed answer schema of a B2 question file.

A question file lists its facts under ``answer_schema``. Each fact has a name, a
type, a tolerance, a weight, a key source, a neutral prompt for the extractor and
a key, plus the ``sql`` file or the ``policy_cite`` the key rests on. The file's
``forbidden_tables`` names the tables a run must not read. Other fields of the
question file are not read here.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from pharma_eval.agent.config import ConfigError

KeyValue = bool | int | float | str | list[str | int | float]


class Abs(BaseModel):
    """A numeric value holds within this absolute distance of its key."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    abs: float = Field(ge=0)


class Rel(BaseModel):
    """A numeric value holds within this share of its key's size."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rel: float = Field(ge=0)


class Fact(BaseModel):
    """One fact of the answer schema, with its key."""

    model_config = ConfigDict(frozen=True)

    name: str
    type: Literal["value", "set", "ranked_list", "boolean"]
    tolerance: Literal["exact"] | Abs | Rel
    weight: Literal["main", "supporting"]
    key_source: Literal["sql", "spec", "policy"]
    prompt: str
    key: KeyValue
    sql: str | None = None
    policy_cite: str | None = None


class AnswerSchema(BaseModel):
    """A question's facts and the tables a run must not read."""

    model_config = ConfigDict(frozen=True)

    answer_schema: tuple[Fact, ...]
    forbidden_tables: tuple[str, ...]

    # Not min_length, which also reports a short list when one fact is bad.
    @field_validator("answer_schema")
    @classmethod
    def _has_facts(cls, facts: tuple[Fact, ...]) -> tuple[Fact, ...]:
        if not facts:
            raise ValueError("a question needs at least one fact")
        return facts


def load_answer_schema(path: Path) -> AnswerSchema:
    """The answer schema of one question file.

    A bad entry raises a ConfigError that names each bad fact and field. The
    message is built from the error locations only, so it never quotes a key.
    """
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    try:
        return AnswerSchema.model_validate(data)
    except ValidationError as exc:
        places = set()
        for error in exc.errors():
            match error["loc"]:
                case ("answer_schema", int(index), str(field), *_):
                    name = data["answer_schema"][index].get("name", index + 1)
                    places.add(f"fact {name} field {field}")
                case loc:
                    places.add(f"field {'.'.join(map(str, loc))}")
        raise ConfigError(f"{path}: {'; '.join(sorted(places))} not valid") from None
