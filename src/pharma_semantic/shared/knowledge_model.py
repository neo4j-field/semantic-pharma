"""Input models for the shared semantic model, join paths and metric links."""

from __future__ import annotations

from pydantic import Field, StrictBool, StrictInt, field_validator

from .knowledge_input import Input, Strs
from .knowledge_schema import (
    Dataset,
    JoinPath,
    Metric,
    MetricLink,
    Relationship,
    SemanticModel,
)

ANSI_SQL = "ANSI_SQL"


class _Dialect(Input):
    dialect: str
    expression: str


class _Expression(Input):
    dialects: tuple[_Dialect, ...]

    @field_validator("dialects")
    @classmethod
    def _one_ansi(cls, dialects: tuple[_Dialect, ...]) -> tuple[_Dialect, ...]:
        if sum(d.dialect == ANSI_SQL for d in dialects) != 1:
            msg = "expected exactly one ANSI_SQL dialect"
            raise ValueError(msg)
        return dialects

    @property
    def ansi(self) -> str:
        return next(d.expression for d in self.dialects if d.dialect == ANSI_SQL)


class _Dimension(Input):
    is_time: StrictBool


class _Field(Input):
    name: str
    expression: _Expression
    dimension: _Dimension | None = None
    description: str = ""


class _DatasetIn(Input):
    name: str
    source: str
    fields: tuple[_Field, ...]
    primary_key: Strs = ()
    description: str = ""

    def build(self) -> Dataset:
        return Dataset(
            name=self.name,
            source=self.source,
            fields=tuple(f.expression.ansi for f in self.fields),
            primary_key=self.primary_key,
            description=self.description,
        )


class _RelationshipIn(Input):
    name: str
    from_dataset: str = Field(alias="from")
    to_dataset: str = Field(alias="to")
    from_columns: Strs
    to_columns: Strs

    def build(self) -> Relationship:
        return Relationship(
            self.name,
            self.from_dataset,
            self.to_dataset,
            self.from_columns,
            self.to_columns,
        )


class _MetricIn(Input):
    name: str
    expression: _Expression
    description: str = ""

    def build(self) -> Metric:
        return Metric(self.name, self.description, self.expression.ansi)


class _AiContext(Input):
    instructions: str = ""


class SemanticModelIn(Input):
    name: str
    description: str
    datasets: tuple[_DatasetIn, ...]
    metrics: tuple[_MetricIn, ...]
    ai_context: _AiContext = _AiContext()
    relationships: tuple[_RelationshipIn, ...] | None = None

    def build(self) -> SemanticModel:
        return SemanticModel(
            name=self.name,
            description=self.description,
            instructions=self.ai_context.instructions,
            datasets=tuple(d.build() for d in self.datasets),
            relationships=tuple(r.build() for r in self.relationships or ()),
            metrics=tuple(m.build() for m in self.metrics),
        )


class SemanticModelFile(Input):
    """``semantic_model.yaml``."""

    version: str | None = None
    semantic_model: tuple[SemanticModelIn, ...] = ()


class JoinPathIn(Input):
    name: str
    from_concept: str
    to_concept: str
    platforms: Strs
    description: str
    steps: Strs
    transform: str | None = None
    max_depth: StrictInt | None = None

    def build(self) -> JoinPath:
        return JoinPath(**self.model_dump())


class JoinPathsFile(Input):
    """``join_paths.yaml``."""

    join_paths: tuple[JoinPathIn, ...] = ()


class MetricLinkIn(Input):
    measures: str
    ratified_by: str
    status: str
    computed_from: Strs
    variant_of: str | None = None

    def build(self, name: str) -> MetricLink:
        return MetricLink(name=name, **self.model_dump())


class MetricLinksFile(Input):
    """``metric_links.yaml``. Each metric name maps to its link."""

    metrics: dict[str, MetricLinkIn] | None = None

    def build(self) -> tuple[MetricLink, ...]:
        return tuple(link.build(name) for name, link in (self.metrics or {}).items())
