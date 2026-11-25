"""The top-level holdout flag and version of a C2 question file.

pharma_eval.questions loads question files and pharma_data.golden.holdout reads
the holdout version for the key, so both read the header through this one model.
It lives in pharma_data because pharma_eval already imports pharma_data and
pharma_data never imports pharma_eval. It imports nothing heavy, so the question
loader does not pull in DuckDB.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationError,
    model_validator,
)


class QuestionHeaderError(ValueError):
    """Raised when a question file's holdout flag or version is not valid."""


class QuestionFileHeader(BaseModel):
    """A question file's holdout flag and version. Other top-level keys are left
    to the readers. A holdout file must have a version. A file without the
    version key has no version, but `version: null` is an error."""

    model_config = ConfigDict(frozen=True)

    holdout: StrictBool = False
    version: Annotated[StrictInt, Field(gt=0)] | None = None

    @model_validator(mode="after")
    def _holdout_has_version(self) -> QuestionFileHeader:
        if "version" in self.model_fields_set and self.version is None:
            raise ValueError("version must be a positive integer, not None")
        if self.holdout and self.version is None:
            raise ValueError("it is a holdout file but has no version")
        return self


def read_header(data: object) -> QuestionFileHeader:
    """Validate the header of a loaded question file.

    Raises QuestionHeaderError with one plain message per problem.
    """
    try:
        return QuestionFileHeader.model_validate(data)
    except ValidationError as exc:
        problems = []
        for error in exc.errors():
            value = error.get("input")
            match error["loc"]:
                case ("holdout", *_):
                    problems.append(f"holdout must be true or false, not {value!r}")
                case ("version", *_):
                    problems.append(
                        f"version must be a positive integer, not {value!r}"
                    )
                case _:
                    problems.append(
                        str(error.get("ctx", {}).get("error", error["msg"]))
                    )
        raise QuestionHeaderError("; ".join(dict.fromkeys(problems))) from exc
