"""Parse the shared semantic model, join paths and metric links."""

from __future__ import annotations

from typing import Any

from .knowledge_schema import (
    Dataset,
    JoinPath,
    KnowledgeError,
    Metric,
    MetricLink,
    Relationship,
    SemanticModel,
    _check_keys,
    _list,
    _strs,
)


def _expression(raw: Any, where: str) -> str:
    body = _check_keys(raw, where, ["dialects"])
    dialects = _list(body["dialects"], f"{where}.dialects")
    ansi = [
        d for d in dialects if isinstance(d, dict) and d.get("dialect") == "ANSI_SQL"
    ]
    if len(ansi) != 1:
        raise KnowledgeError(f"{where}: expected exactly one ANSI_SQL dialect")
    entry = _check_keys(ansi[0], where, ["dialect", "expression"])
    return str(entry["expression"])


def _dataset(raw: Any, where: str) -> Dataset:
    body = _check_keys(
        raw, where, ["name", "source", "fields"], ["primary_key", "description"]
    )
    fields = []
    for i, f in enumerate(_list(body["fields"], f"{where}.fields")):
        fw = f"{where}.fields[{i}]"
        entry = _check_keys(f, fw, ["name", "expression"], ["dimension", "description"])
        fields.append(_expression(entry["expression"], fw))
    return Dataset(
        name=body["name"],
        source=body["source"],
        fields=tuple(fields),
        primary_key=_strs(body.get("primary_key"), f"{where}.primary_key"),
        description=body.get("description", ""),
    )


def _semantic_model(raw: Any, where: str) -> SemanticModel:
    body = _check_keys(
        raw,
        where,
        ["name", "description", "datasets", "metrics"],
        ["ai_context", "relationships"],
    )
    ai = _check_keys(
        body.get("ai_context", {}), f"{where}.ai_context", [], ["instructions"]
    )
    rels = []
    for i, r in enumerate(body.get("relationships") or []):
        rw = f"{where}.relationships[{i}]"
        rb = _check_keys(r, rw, ["name", "from", "to", "from_columns", "to_columns"])
        rels.append(
            Relationship(
                rb["name"],
                rb["from"],
                rb["to"],
                _strs(rb["from_columns"], rw),
                _strs(rb["to_columns"], rw),
            )
        )
    metrics = []
    for i, m in enumerate(_list(body["metrics"], f"{where}.metrics")):
        mw = f"{where}.metrics[{i}]"
        mb = _check_keys(m, mw, ["name", "expression"], ["description"])
        metrics.append(
            Metric(
                mb["name"], mb.get("description", ""), _expression(mb["expression"], mw)
            )
        )
    return SemanticModel(
        name=body["name"],
        description=body["description"],
        instructions=ai.get("instructions", ""),
        datasets=tuple(
            _dataset(d, f"{where}.datasets[{i}]")
            for i, d in enumerate(_list(body["datasets"], f"{where}.datasets"))
        ),
        relationships=tuple(rels),
        metrics=tuple(metrics),
    )


def _join_path(raw: Any, where: str) -> JoinPath:
    b = _check_keys(
        raw,
        where,
        ["name", "from_concept", "to_concept", "platforms", "description", "steps"],
        ["transform", "max_depth"],
    )
    return JoinPath(
        name=b["name"],
        from_concept=b["from_concept"],
        to_concept=b["to_concept"],
        platforms=_strs(b["platforms"], where),
        description=b["description"],
        steps=_strs(b["steps"], where),
        transform=b.get("transform"),
        max_depth=b.get("max_depth"),
    )


def _metric_link(name: str, raw: Any, where: str) -> MetricLink:
    b = _check_keys(
        raw,
        where,
        ["measures", "ratified_by", "status", "computed_from"],
        ["variant_of"],
    )
    return MetricLink(
        name=name,
        measures=b["measures"],
        ratified_by=b["ratified_by"],
        status=b["status"],
        computed_from=_strs(b["computed_from"], where),
        variant_of=b.get("variant_of"),
    )
