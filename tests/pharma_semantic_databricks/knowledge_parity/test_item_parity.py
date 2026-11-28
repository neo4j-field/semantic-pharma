"""Every knowledge item reaches an arm D and an arm N tool output."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import fields
from pathlib import Path
from typing import Any, Literal

import pytest
import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from pharma_semantic.databricks import uc_metadata
from pharma_semantic.databricks.common import CompileError, uc_table
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.catalog import ManifestCatalogReader, compile_catalog
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.reference import compile_reference
from pharma_semantic.neo4j.semantic import compile_semantics
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.knowledge import REPO_KNOWLEDGE_DIR, load_knowledge

from ..conftest import REPO, PlanGraph, Row
from .conftest import NO_CONCEPT, ROLE

MAIN_TEXT = {
    "platforms": "description",
    "semantic_models": "instructions",
    "join_paths": "description",
    "metric_links": "ratified_by",
    "business_rules": "text",
    "policies": "text",
    "standards": "uri",
    "concepts": "definition",
    "concept_relationships": "type",
    "data_products": "description",
    "reports": "description",
    "teams": "description",
    "roles": "description",
    "table_status": "reason",
    "imported_sets": "source",
    "warehouse_sets": "from_table",
    "table_descriptions": "description",
    "warehouse_metadata": "comment",
    "metrics": "description",
}
"""The main text field of each kind of knowledge item."""
KEYS = ("id", "name", "table")
RELATIONSHIP_KEY = ("source", "type", "target")
"""A concept relationship has no id, name or table: its three fields are its key."""
NOT_EXPRESSIBLE = REPO / "semantic" / "shared" / "parity" / "not_expressible.yaml"


class Gap(BaseModel):
    """A knowledge item that one platform has no place for."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    item: str
    platform: Literal["databricks", "neo4j"]
    reason: str = Field(pattern=r"^[^\n]+$")


def _items() -> dict[str, tuple[str, ...]]:
    """Each item by ``<field>:<key>``, with the key and main text it must carry."""
    kb = load_knowledge(REPO_KNOWLEDGE_DIR)
    groups = {f.name: getattr(kb, f.name) for f in fields(kb) if f.name != "root"}
    groups["metrics"] = tuple(kb.metrics().values())
    assert groups.keys() == MAIN_TEXT.keys()
    out = {}
    for kind, items in groups.items():
        for item in items:
            names = [a for a in KEYS if hasattr(item, a)][:1] or RELATIONSHIP_KEY
            key = [getattr(item, a) for a in names]
            text = getattr(item, MAIN_TEXT[kind])
            out[f"{kind}:{' '.join(key)}"] = tuple(v for v in (*key, text) if v)
    return out


ITEMS = _items()
GAPS = TypeAdapter(list[Gap]).validate_python(
    yaml.safe_load(NOT_EXPRESSIBLE.read_text(encoding="utf-8"))
)


def _leaves(value: object) -> Iterator[str]:
    if isinstance(value, dict):
        for v in value.values():
            yield from _leaves(v)
    elif isinstance(value, list):
        for v in value:
            yield from _leaves(v)
    elif value is not None:
        yield str(value)


def _hay(texts: Iterable[str]) -> str:
    return " | ".join(" ".join(t.split()) for t in texts)


class ReferenceGraph(PlanGraph):
    """Also answers get_reference's reads, modelled on ``tools.cypher``."""

    def __init__(self, plan: LoadPlan) -> None:
        super().__init__(plan)
        self._answers["reference_sets"] = self._sets
        self._answers["reference_imported"] = self._rows

    def _sets(self, _: Row) -> list[Row]:
        sets = self.nodes("ReferenceSet")
        return [{"name": k, "columns": None, "join": None, **sets[k]} for k in sets]

    def _rows(self, params: Row) -> list[Row]:
        rows = self.nodes("ReferenceRow")
        found = [rows[k] for k in self.ends("HAS_ROW", params["setName"])]
        key = params["key"] and params["key"].lower()
        found = [
            r
            for r in found
            if key is None or key in [v.lower() for v in r["keyValues"]]
        ]
        return sorted(found, key=lambda r: r["ordinal"])[: params["limit"]]


@pytest.fixture(scope="module")
def d_hay(ctx: BuildContext, space: dict[str, Any], compiled: Path) -> str:
    """Genie, the UC docs, the metric views, the functions and reference sets."""
    files = [*(compiled / "metric_views").glob("*.yaml")]
    files += [
        *(compiled / "sql").glob("50_*.sql"),
        *(compiled / "sql").glob("60_*.sql"),
    ]
    rows = [v for r in uc_metadata.doc_rows(ctx) for v in r if v]
    return _hay([*_leaves(space), *rows, *(p.read_text() for p in files)])


@pytest.fixture(scope="module")
def n_hay(ctx: BuildContext, arm_n: NeoTools) -> str:
    """Every get_context result and every get_reference set."""
    questions = [
        NO_CONCEPT,
        *(" ".join((c.name, *c.synonyms)) for c in ctx.kb.concepts),
    ]
    plan = LoadPlan()
    compile_catalog(plan, ManifestCatalogReader(ctx.manifest), ctx.kb)
    compile_semantics(plan, ctx.kb)
    compile_reference(plan, ctx.kb, ctx.reference)
    tools = NeoTools(ReferenceGraph(plan))
    calls = [arm_n.get_context({"question": q, "role": ROLE}) for q in questions]
    sets = [*ctx.kb.imported_sets, *ctx.kb.warehouse_sets]
    calls += [tools.get_reference({"set_name": s.name}) for s in sets]
    assert all(c.error is None for c in calls)
    # An unknown set's error names every set.
    unknown = tools.get_reference({"set_name": "zzz"})
    return _hay([*(v for c in calls for v in _leaves(c.result)), str(unknown.error)])


def _uc(value: str) -> str:
    try:
        return uc_table(value)
    except CompileError:
        return value


@pytest.mark.parametrize("item", sorted(ITEMS.keys() | {g.item for g in GAPS}))
def test_every_item_reaches_both_arms_or_is_listed(
    item: str, d_hay: str, n_hay: str
) -> None:
    assert item in ITEMS, f"not_expressible.yaml lists an unknown item {item}"
    needles = [" ".join(v.split()) for v in ITEMS[item]]
    lost = {
        "databricks": [v for v in needles if v not in d_hay and _uc(v) not in d_hay],
        "neo4j": [v for v in needles if v not in n_hay],
    }
    missing = {p for p, values in lost.items() if values}
    listed = {g.platform for g in GAPS if g.item == item}
    assert missing == listed, f"listed {sorted(listed)}, lost {lost}"
