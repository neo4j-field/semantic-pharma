"""Context and cost of one run, from its raw log ``raw/<run_id>.jsonl``.

Peak context is the largest input + cache_read + cache_write over the model events.
Tool result chars sum per tool. run_sql counts as data, every other tool as metadata.
Cost is the end event's usage times the price table of the record's model, per
million tokens. The record's own cost_usd is never read.
"""

from __future__ import annotations

import ast
import json
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ValidationError, model_validator

from pharma_eval.agent.config import ConfigError, Prices, load_harness_config

DATA_TOOLS = frozenset({"run_sql"})
PER = 1_000_000  # prices are per million tokens


class TokenUsage(BaseModel, frozen=True, extra="forbid", strict=True):
    """A usage dict as Usage.as_dict writes it, or the repr string of one."""

    input: int
    output: int
    cache_read: int
    cache_write: int

    @model_validator(mode="before")
    @classmethod
    def _from_repr(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        try:
            return ast.literal_eval(value)
        except (ValueError, TypeError, SyntaxError) as exc:
            raise ValueError("usage does not read as a dict") from exc


@dataclass(frozen=True)
class RunContext:
    run_id: str
    peak_context: int
    tool_chars: dict[str, int]
    usage: TokenUsage  # the end event's summed usage

    @property
    def data_chars(self) -> int:
        return sum(n for t, n in self.tool_chars.items() if t in DATA_TOOLS)

    @property
    def metadata_chars(self) -> int:
        return sum(self.tool_chars.values()) - self.data_chars


@dataclass(frozen=True)
class RunCost:
    """USD per token kind. input is the uncached input."""

    input: float
    cache_write: float
    cache_read: float
    output: float

    @property
    def total(self) -> float:
        return self.input + self.cache_write + self.cache_read + self.output


def _usage(value: object, run_id: str) -> TokenUsage:
    try:
        return TokenUsage.model_validate(value)
    except ValidationError:
        raise ConfigError(f"run {run_id} has a bad usage") from None


def read_context(path: Path, run_id: str) -> RunContext:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        raise ConfigError(f"run {run_id} has no raw log {path}") from None
    peak, chars, end = 0, Counter[str](), None
    for event in (json.loads(line) for line in lines if line.strip()):
        match event.get("type"):
            case "model":
                u = _usage(event.get("usage"), run_id)
                peak = max(peak, u.input + u.cache_read + u.cache_write)
            case "tool":
                chars[event["tool"]] += event["result_chars"]
            case "end":
                end = _usage(event.get("usage"), run_id)
    if end is None:
        raise ConfigError(f"run {run_id} has no end event in {path}")
    return RunContext(run_id, peak, dict(chars), end)


def price_tables(config_dir: Path) -> dict[str, Prices]:
    """The prices of each harness.yaml in config_dir and its subfolders, by model."""
    paths = [config_dir / "harness.yaml", *sorted(config_dir.glob("*/harness.yaml"))]
    return {(h := load_harness_config(p)).model: h.prices for p in paths}


def run_cost(usage: TokenUsage, model: str, prices: Mapping[str, Prices]) -> RunCost:
    if (p := prices.get(model)) is None:
        raise ConfigError(f"model {model} has no price table")
    return RunCost(
        usage.input * p.input / PER,
        usage.cache_write * p.cache_write / PER,
        usage.cache_read * p.cache_read / PER,
        usage.output * p.output / PER,
    )
