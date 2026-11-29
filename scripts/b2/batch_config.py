"""One benchmark batch's config, read from eval/config/batches/<name>.yaml.

load() reads the file into a frozen BatchConfig. Folder paths are absolute,
with ~ expanded. state, records, persona, approval and plan are relative to
tree. results defaults to <scratch>/results and is never inside tree.

Every bad value raises BatchConfigError, one line that names the field.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Annotated

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)


class BatchConfigError(Exception):
    """A batch config that does not load, as one line."""


def _absolute(path: Path) -> Path:
    path = path.expanduser()
    if not path.is_absolute():
        raise ValueError("needs an absolute path")
    return path


def _module(name: str) -> str:
    try:
        found = importlib.util.find_spec(name)
    except ModuleNotFoundError as exc:
        raise ValueError(f"no module {name}") from exc
    if found is None:
        raise ValueError(f"no module {name}")
    return name


AbsolutePath = Annotated[Path, AfterValidator(_absolute)]
Module = Annotated[str, AfterValidator(_module)]


class BatchConfig(BaseModel):
    """Where a batch lives and which benchmark modules it turns on."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    branch: str
    tree: AbsolutePath
    worktrees: AbsolutePath
    scratch: AbsolutePath
    sealed: AbsolutePath
    lead_tmux: str
    watcher_tmux: str
    state: Path
    records: Path
    persona: Path
    approval: Path
    plan: Path
    modules: tuple[Module, ...]
    results: AbsolutePath

    @model_validator(mode="before")
    @classmethod
    def _default_results(cls, data: object) -> object:
        if isinstance(data, dict) and "results" not in data and "scratch" in data:
            return {**data, "results": f"{data['scratch']}/results"}
        return data

    @field_validator("watcher_tmux")
    @classmethod
    def _own_tmux(cls, value: str, info: ValidationInfo) -> str:
        if value == info.data.get("lead_tmux"):
            raise ValueError("equals lead_tmux")
        return value

    @field_validator("persona", "approval", "plan")
    @classmethod
    def _file_in_tree(cls, value: Path, info: ValidationInfo) -> Path:
        if value.is_absolute():
            raise ValueError("needs a path relative to tree")
        tree = info.data.get("tree")
        if tree is not None and not (tree / value).is_file():
            raise ValueError(f"no file at {tree / value}")
        return value

    @field_validator("results")
    @classmethod
    def _outside_tree(cls, value: Path, info: ValidationInfo) -> Path:
        tree = info.data.get("tree")
        if tree is not None and value.is_relative_to(tree):
            raise ValueError(f"inside tree {tree}")
        return value


def load(path: Path) -> BatchConfig:
    """The batch config in path, or BatchConfigError."""
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise BatchConfigError(f"{path}: does not load: {exc}") from exc
    try:
        return BatchConfig.model_validate(data)
    except ValidationError as exc:
        fields = "; ".join(
            f"{'.'.join(map(str, error['loc'])) or 'config'}: {error['msg']}"
            for error in exc.errors()
        )
        raise BatchConfigError(f"{path}: {fields}") from exc
