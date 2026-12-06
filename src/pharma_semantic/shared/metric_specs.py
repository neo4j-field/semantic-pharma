"""The shared metric specs in ``metric_specs.yaml``, for both layers (contract P3).

Arm D compiles its metric views from them and arm N builds plain SQL from them,
so both compute a metric from the same source, measure and dimensions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from pathlib import Path

from .knowledge import _read_yaml
from .knowledge_input import Input, Strs, parse
from .knowledge_schema import DEFAULT_KNOWLEDGE_DIR

SPEC_FILE = "metric_specs.yaml"
AS_OF = "${AS_OF}"
"""The placeholder for the run's as-of date in a source, usage or note."""


class MetricFormat(StrEnum):
    """How a metric's values are shown."""

    PERCENT = "percent"
    COUNT = "count"
    DAYS = "days"


@dataclass(frozen=True)
class SharedDimension:
    """A name a metric can be grouped or filtered by, over a source expression."""

    name: str
    expr: str
    display_name: str
    synonyms: tuple[str, ...] = ()
    comment: str = ""


@dataclass(frozen=True)
class SharedMetricSpec:
    """How one metric is computed over the warehouse."""

    name: str
    source: str
    """A query over the warehouse tables, with the run's as-of date filled in."""
    dimensions: tuple[SharedDimension, ...]
    display_name: str
    synonyms: tuple[str, ...]
    format: MetricFormat
    measure: str | None = None
    """An authored expression. ``None`` means the knowledge metric's expression."""
    filter: str | None = None
    usage: str = ""
    """Guidance for callers."""
    notes: tuple[str, ...] = ()
    """Why the measure or source differs from the knowledge expression."""

    @property
    def filter_columns(self) -> tuple[str, ...]:
        """The columns a caller may filter on: the declared dimensions."""
        return tuple(d.name for d in self.dimensions)


class _DimensionIn(Input):
    name: str
    expr: str
    display_name: str
    synonyms: Strs = ()
    comment: str = ""

    def build(self) -> SharedDimension:
        return SharedDimension(**self.model_dump())


class _MetricSpecIn(Input):
    display_name: str
    synonyms: Strs
    format: MetricFormat
    source: str
    measure: str | None = None
    filter: str | None = None
    dimensions: tuple[_DimensionIn, ...]
    usage: str = ""
    notes: Strs = ()

    def build(self, name: str, as_of: str) -> SharedMetricSpec:
        return SharedMetricSpec(
            name=name,
            source=self.source.replace(AS_OF, as_of),
            dimensions=tuple(d.build() for d in self.dimensions),
            display_name=self.display_name,
            synonyms=self.synonyms,
            format=self.format,
            measure=self.measure,
            filter=self.filter,
            usage=self.usage.replace(AS_OF, as_of),
            notes=tuple(n.replace(AS_OF, as_of) for n in self.notes),
        )


class _MetricSpecsFile(Input):
    metrics: dict[str, _MetricSpecIn]


def load_metric_specs(
    as_of: str, root: Path = DEFAULT_KNOWLEDGE_DIR
) -> dict[str, SharedMetricSpec]:
    """Every metric's spec by metric name, for a run as of an ISO date."""
    date.fromisoformat(as_of)
    data = parse(_MetricSpecsFile, _read_yaml(root / SPEC_FILE), SPEC_FILE)
    return {name: s.build(name, as_of) for name, s in data.metrics.items()}
