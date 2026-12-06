"""The shared metric specs hold what D's metric_specs.py holds (contract P3)."""

from __future__ import annotations

from dataclasses import astuple, fields
from pathlib import Path

import pytest

from pharma_semantic.databricks.metric_specs import (
    COUNT,
    DAYS,
    PERCENT,
    Dim,
    MetricSpec,
    _specs,
)
from pharma_semantic.shared.knowledge import (
    DEFAULT_KNOWLEDGE_DIR,
    KnowledgeError,
    load_knowledge,
)
from pharma_semantic.shared.metric_specs import (
    MetricFormat,
    SharedMetricSpec,
    load_metric_specs,
)

FORMATS = {MetricFormat.PERCENT: PERCENT, MetricFormat.COUNT: COUNT}
FORMATS |= {MetricFormat.DAYS: DAYS}
SPEC_FILE = "metric_specs.yaml"


def _as_today(spec: SharedMetricSpec) -> MetricSpec:
    """The shared spec in the shape of D's MetricSpec."""
    return MetricSpec(
        source=spec.source,
        dims=tuple(Dim(*astuple(d)) for d in spec.dimensions),
        display_name=spec.display_name,
        synonyms=spec.synonyms,
        fmt=FORMATS[spec.format],
        measure=spec.measure,
        filter=spec.filter,
        usage=spec.usage,
        notes=spec.notes,
    )


@pytest.mark.parametrize("as_of", ["2026-09-30", "2025-12-31"])
def test_each_shared_spec_matches_today_s_metric_spec(as_of: str) -> None:
    shared, today = load_metric_specs(as_of), _specs(as_of)
    assert sorted(shared) == sorted(today)
    for name, spec in today.items():
        assert shared[name].name == name
        rebuilt = _as_today(shared[name])
        for f in fields(MetricSpec):
            assert getattr(rebuilt, f.name) == getattr(spec, f.name), (name, f.name)


def test_every_ratified_metric_has_one_spec() -> None:
    links = load_knowledge().metric_links
    specs = load_metric_specs("2026-09-30")
    assert {m.name for m in links if m.status == "ratified"} <= set(specs)
    assert set(specs) <= {m.name for m in links}


def test_the_declared_filter_columns_are_the_dimensions() -> None:
    for spec in load_metric_specs("2026-09-30").values():
        names = tuple(d.name for d in spec.dimensions)
        assert spec.filter_columns == names
        assert len(set(names)) == len(names), spec.name


def test_a_bad_spec_file_raises(tmp_path: Path) -> None:
    with pytest.raises(KnowledgeError, match="missing knowledge file"):
        load_metric_specs("2026-09-30", tmp_path)
    text = (DEFAULT_KNOWLEDGE_DIR / SPEC_FILE).read_text()
    (tmp_path / SPEC_FILE).write_text(text.replace("display_name:", "label:", 1))
    with pytest.raises(KnowledgeError, match=SPEC_FILE):
        load_metric_specs("2026-09-30", tmp_path)
