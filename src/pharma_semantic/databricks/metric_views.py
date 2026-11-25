"""Metric views compiled from the shared semantic model metrics.

Each knowledge metric becomes one metric view in ``pharma_semantic.metrics``.
The source of every view is a SQL query that flattens the joins the metric
needs, so the measure can use the knowledge expression with its dataset
prefixes removed. Five metrics need an authored measure, because their
knowledge expression uses a ``:parameter`` or aggregates across sources. The
compile report lists each one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import yaml

from pharma_semantic.databricks.common import (
    METRICS_SCHEMA,
    CompileError,
    Statement,
)
from pharma_semantic.databricks.context import BuildContext

from .metric_specs import (
    COUNT,
    DAYS,
    PERCENT,
    Dim,
    MetricSpec,
    _specs,
)

MV_VERSION = "1.1"


_COMMENT = re.compile(r"--(.*)$", re.MULTILINE)
_WHERE = re.compile(r"^\s*WHERE\s+(.+?)\s*$", re.IGNORECASE)


def translate(expression: str, datasets: set[str]) -> tuple[str, str | None]:
    """Strip dataset prefixes from a knowledge expression.

    Returns the measure and, when the trailing comment is a plain ``WHERE``
    condition, that condition as a view filter.
    """
    comments = [m.group(1).strip() for m in _COMMENT.finditer(expression)]
    measure = " ".join(_COMMENT.sub("", expression).split())
    prefix = re.compile(r"\b(?:" + "|".join(sorted(datasets)) + r")\.")
    measure = prefix.sub("", measure)
    condition = None
    for text in comments:
        if (m := _WHERE.match(text)) and "<" not in text:
            condition = prefix.sub("", m.group(1))
    return measure, condition


@dataclass(frozen=True)
class MetricView:
    name: str
    fq_name: str
    ratified: bool
    yaml_text: str
    definition: dict[str, Any]
    translated: bool
    notes: tuple[str, ...]

    def create_sql(self) -> str:
        return (
            f"CREATE OR REPLACE VIEW {self.fq_name}\n"
            f"WITH METRICS\nLANGUAGE YAML\nAS $$\n{self.yaml_text}$$"
        )


class _Dumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper: yaml.SafeDumper, data: str) -> yaml.ScalarNode:
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str_presenter)


def dump_yaml(data: dict[str, Any]) -> str:
    return yaml.dump(
        data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000
    )


def compile_metric_views(ctx: BuildContext) -> list[MetricView]:
    """One metric view per knowledge metric, in knowledge order.

    Raises ``CompileError`` when a metric has no spec, or when its translated
    expression still holds a parameter and no authored measure replaces it.
    """
    specs = _specs(ctx.as_of)
    links = {link.name: link for link in ctx.kb.metric_links}
    views = []
    for model in ctx.kb.semantic_models:
        datasets = {d.name for d in model.datasets}
        for metric in model.metrics:
            spec = specs.get(metric.name)
            if spec is None:
                raise CompileError(f"metric {metric.name} has no Databricks spec")
            measure, condition = translate(metric.expression, datasets)
            translated = spec.measure is None
            if not translated:
                measure = spec.measure or measure
                condition = spec.filter
            elif ":" in measure:
                raise CompileError(f"metric {metric.name} needs an authored measure")
            link = links.get(metric.name)
            ratified = link is not None and link.status == "ratified"
            comment_parts = [metric.description.strip()]
            if link is not None:
                status = "Ratified" if ratified else "Unratified"
                comment_parts.append(f"{status} by {link.ratified_by}.")
                if link.variant_of:
                    comment_parts.append(f"Variant of {link.variant_of}.")
            if spec.usage:
                comment_parts.append(spec.usage)
            definition: dict[str, Any] = {
                "version": MV_VERSION,
                "comment": " ".join(p for p in comment_parts if p),
                "source": spec.source,
            }
            if condition:
                definition["filter"] = condition
            definition["fields"] = [
                {
                    "name": d.name,
                    "expr": d.expr,
                    **({"comment": d.comment} if d.comment else {}),
                    "display_name": d.display_name,
                    **({"synonyms": list(d.synonyms)} if d.synonyms else {}),
                }
                for d in spec.dims
            ]
            measure_def: dict[str, Any] = {
                "name": metric.name,
                "expr": measure,
                "comment": metric.description.strip(),
                "display_name": spec.display_name,
                "format": spec.fmt,
            }
            if spec.synonyms:
                measure_def["synonyms"] = list(spec.synonyms)
            definition["measures"] = [measure_def]
            _check_limits(metric.name, definition)
            views.append(
                MetricView(
                    metric.name,
                    f"{METRICS_SCHEMA}.{metric.name}",
                    ratified,
                    dump_yaml(definition),
                    definition,
                    translated,
                    spec.notes,
                )
            )
    return views


def _check_limits(name: str, definition: dict[str, Any]) -> None:
    for item in [*definition["fields"], *definition["measures"]]:
        if len(item.get("synonyms", [])) > 10:
            raise CompileError(f"{name}.{item['name']}: more than 10 synonyms")
        if len(item.get("display_name", "")) > 255:
            raise CompileError(f"{name}.{item['name']}: display_name over 255")


def metric_view_statements(views: list[MetricView]) -> list[Statement]:
    return [Statement("metric_views", v.create_sql()) for v in views]


__all__ = [
    "COUNT",
    "DAYS",
    "MV_VERSION",
    "PERCENT",
    "Dim",
    "MetricSpec",
    "MetricView",
    "compile_metric_views",
    "dump_yaml",
    "metric_view_statements",
    "translate",
]
