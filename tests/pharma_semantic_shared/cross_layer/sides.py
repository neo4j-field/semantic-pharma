"""The seam between the cross-layer tests and the two layers' tools.

The tests in this folder hold docs/b3/tool-contract.md's "equal when" rules. They
reach each layer only through a Side, so they could be written before lanes B and C
built their tools. Each Side method stands in for one tool, run offline: D through
its compiled layer, N through its load plan. Lane E wires D_SIDE and N_SIDE to the
entry points lanes B and C give in their reports. Until then every method raises
NotImplementedError and the tests are expected to fail.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

WAITS = "waits for lanes B and C"


@dataclass(frozen=True)
class MetricFilter:
    column: str
    op: str
    value: str


@dataclass(frozen=True)
class MetricQuery:
    """What a side compiles a P3 call to, before any SQL runs: the shared spec's
    source table and expression, and the call's dimensions and filters."""

    source_table: str
    expression: str
    dimensions: tuple[str, ...]
    filters: tuple[MetricFilter, ...]


@dataclass(frozen=True)
class SharedMetric:
    """A ratified metric spec from the shared knowledge, as lane A declares it."""

    name: str
    source_table: str
    expression: str
    dimensions: tuple[str, ...]
    filter_columns: tuple[str, ...]


@dataclass(frozen=True)
class JoinAnswer:
    """A P4 answer: the chosen approved paths in order, each with its steps and
    transform, or the error."""

    paths: tuple[str, ...]
    steps: tuple[tuple[str, ...], ...]
    transforms: tuple[str | None, ...]
    error: str | None = None


class Side(Protocol):
    def context_keys(
        self, question: str, role: str, focus: Sequence[str]
    ) -> frozenset[str]:
        """P1: the knowledge item keys the side's context tool returns."""
        ...

    def describe_object(self, name: str) -> Mapping[str, Any]:
        """P2: the side's describe tool output for a table, metric or query."""
        ...

    def metric_query(
        self,
        metric: str,
        dimensions: Sequence[str],
        filters: Sequence[MetricFilter],
    ) -> MetricQuery | str:
        """P3: what the side compiles the call to, or its error text."""
        ...

    def join_path(
        self, paths: Sequence[Mapping[str, Any]], start: str, end: str
    ) -> JoinAnswer:
        """P4: the side's answer over a layer built from these join_paths.yaml
        entries."""
        ...

    def certified_sql(self, name: str) -> str:
        """P5 and P6: D's function body or N's certified query node text."""
        ...

    def reference(self, set_name: str, key: str | None) -> Mapping[str, Any]:
        """P7: the side's reference tool envelope, as ToolResult.to_dict() gives it
        less meta."""
        ...


class Pending:
    """A side whose tools are not built yet."""

    def context_keys(
        self, question: str, role: str, focus: Sequence[str]
    ) -> frozenset[str]:
        raise NotImplementedError(WAITS)

    def describe_object(self, name: str) -> Mapping[str, Any]:
        raise NotImplementedError(WAITS)

    def metric_query(
        self,
        metric: str,
        dimensions: Sequence[str],
        filters: Sequence[MetricFilter],
    ) -> MetricQuery | str:
        raise NotImplementedError(WAITS)

    def join_path(
        self, paths: Sequence[Mapping[str, Any]], start: str, end: str
    ) -> JoinAnswer:
        raise NotImplementedError(WAITS)

    def certified_sql(self, name: str) -> str:
        raise NotImplementedError(WAITS)

    def reference(self, set_name: str, key: str | None) -> Mapping[str, Any]:
        raise NotImplementedError(WAITS)


def shared_metrics() -> list[SharedMetric]:
    """The ratified metric specs lane A adds to the shared knowledge."""
    raise NotImplementedError(WAITS)


D_SIDE: Side = Pending()
N_SIDE: Side = Pending()
