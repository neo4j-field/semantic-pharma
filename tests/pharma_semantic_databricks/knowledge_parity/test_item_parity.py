"""Every knowledge item reaches an arm D and an arm N tool output."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass, fields
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any, Literal

import pytest
import yaml
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter

from pharma_semantic.databricks import uc_metadata
from pharma_semantic.databricks.common import CompileError, uc_table
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.build import BuildInputs, build_plan
from pharma_semantic.neo4j.catalog import ManifestCatalogReader
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.knowledge import REPO_KNOWLEDGE_DIR, load_knowledge

from ..conftest import REPO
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
ARMS = ("databricks", "neo4j")
BOTH = "concept_relationships join_paths platforms roles standards teams".split()
CORE = "account call_act call_plan territory".split()
OPEN_GAPS: tuple[tuple[str, str], ...] = (
    *((f"{kind}:*", p) for kind in BOTH for p in ARMS),
    *((f"warehouse_metadata:pharma_demo.core.{t}", p) for t in CORE for p in ARMS),
    ("concepts:*", "databricks"),
    ("data_products:*", "databricks"),
    ("reports:*", "databricks"),
    ("semantic_models:*", "neo4j"),
    ("table_status:pharma_demo.sandbox.*", "neo4j"),
)
"""Items a layer does not carry yet but could, as (fnmatch pattern, platform)."""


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


@dataclass(frozen=True)
class Hay:
    """One arm's outputs: each line with its whitespace collapsed, and all of it."""

    text: str
    lines: tuple[str, ...]

    def holds(self, needles: Iterable[str], one_line: bool) -> bool:
        if one_line:
            return any(all(v in line for v in needles) for line in self.lines)
        return all(v in self.text for v in needles)


def _hay(texts: Iterable[str]) -> Hay:
    lines = tuple(" ".join(line.split()) for t in texts for line in t.splitlines())
    return Hay(" ".join(lines), lines)


@pytest.fixture(scope="module")
def d_hay(ctx: BuildContext, space: dict[str, Any], compiled: Path) -> Hay:
    """Genie, the UC docs, the metric views, the functions and reference sets."""
    files = [*(compiled / "metric_views").glob("*.yaml")]
    files += [
        *(compiled / "sql").glob("50_*.sql"),
        *(compiled / "sql").glob("60_*.sql"),
    ]
    rows = [v for r in uc_metadata.doc_rows(ctx) for v in r if v]
    return _hay([*_leaves(space), *rows, *(p.read_text() for p in files)])


@pytest.fixture(scope="module")
def n_hay(ctx: BuildContext, arm_n: NeoTools) -> Hay:
    """Every get_context result, and the reference sets and rows the load writes,
    which get_reference serves."""
    questions = [
        NO_CONCEPT,
        *(" ".join((c.name, *c.synonyms)) for c in ctx.kb.concepts),
    ]
    calls = [arm_n.get_context({"question": q, "role": ROLE}) for q in questions]
    assert all(c.error is None for c in calls)
    catalog = ManifestCatalogReader(ctx.manifest)
    plan = build_plan(BuildInputs(ctx.manifest, ctx.kb, catalog, ctx.reference))
    rows = [*plan.node_rows("ReferenceSet"), *plan.node_rows("ReferenceRow")]
    return _hay([*(v for c in calls for v in _leaves(c.result)), *_leaves(rows)])


def _uc(value: str) -> str:
    try:
        return uc_table(value)
    except CompileError:
        return value


@pytest.fixture(scope="module")
def lost(d_hay: Hay, n_hay: Hay) -> dict[str, set[str]]:
    """The platforms each item does not reach."""
    out = {}
    for item, needles in ITEMS.items():
        one_line = item.startswith("concept_relationships:")
        d = [_uc(v) for v in needles]
        hays = {"databricks": (d_hay, d), "neo4j": (n_hay, needles)}
        out[item] = {p for p, (h, n) in hays.items() if not h.holds(n, one_line)}
    return out


@pytest.mark.parametrize(
    "case", sorted(ITEMS.keys() | {g.item for g in GAPS} | {p for p, _ in OPEN_GAPS})
)
def test_every_item_reaches_both_arms_or_is_listed(
    case: str, lost: dict[str, set[str]]
) -> None:
    for pattern, platform in OPEN_GAPS:
        if pattern == case:
            assert any(
                fnmatchcase(i, pattern) and platform in m for i, m in lost.items()
            ), f"OPEN_GAPS pair ({pattern}, {platform}) matches no missing item"
    if case not in ITEMS and case in {p for p, _ in OPEN_GAPS}:
        return
    assert case in ITEMS, f"not_expressible.yaml lists an unknown item {case}"
    expected = {g.platform for g in GAPS if g.item == case}
    expected |= {p for pattern, p in OPEN_GAPS if fnmatchcase(case, pattern)}
    assert lost[case] == expected, f"misses {lost[case]}, listed {expected}"
