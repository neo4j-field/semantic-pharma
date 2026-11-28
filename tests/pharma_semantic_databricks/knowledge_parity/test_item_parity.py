"""Every knowledge item reaches an arm D and an arm N tool output."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import fields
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

# The main text field of each kind of knowledge item.
MAIN_TEXT = {"platforms": "description", "semantic_models": "instructions",
    "join_paths": "description", "metric_links": "ratified_by",
    "business_rules": "text", "policies": "text", "standards": "uri",
    "concepts": "definition", "concept_relationships": "type",
    "data_products": "description", "reports": "description",
    "teams": "description", "roles": "description", "table_status": "reason",
    "imported_sets": "source", "warehouse_sets": "from_table",
    "table_descriptions": "description", "warehouse_metadata": "comment",
    "metrics": "description"}  # fmt: skip
KEYS = ("id", "name", "table")
# A concept relationship has no id, name or table: its three fields are its key.
RELATIONSHIP_KEY = ("source", "type", "target")
NOT_EXPRESSIBLE = REPO / "semantic" / "shared" / "parity" / "not_expressible.yaml"
# Items a layer does not carry yet but could, as (fnmatch pattern, platform).
ARMS = ("databricks", "neo4j")
BOTH = ("concept_relationships", "join_paths", "platforms", "roles", "standards",
        "teams")  # fmt: skip
CORE = ("account", "call_act", "call_plan", "territory")
OPEN_GAPS = (
    *((f"{kind}:*", p) for kind in BOTH for p in ARMS),
    *((f"warehouse_metadata:pharma_demo.core.{t}", p) for t in CORE for p in ARMS),
    ("concepts:*", "databricks"), ("data_products:*", "databricks"),
    ("reports:*", "databricks"), ("semantic_models:*", "neo4j"),
    ("table_status:pharma_demo.sandbox.*", "neo4j"),
)  # fmt: skip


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
            needles = (" ".join(v.split()) for v in (*key, text) if v)
            out[f"{kind}:{' '.join(key)}"] = tuple(needles)
    return out


ITEMS = _items()
GAPS = TypeAdapter(list[Gap]).validate_python(
    yaml.safe_load(NOT_EXPRESSIBLE.read_text(encoding="utf-8"))
)
CASES = sorted(ITEMS.keys() | {g.item for g in GAPS} | {p for p, _ in OPEN_GAPS})


def _leaves(value: object) -> Iterator[str]:
    if isinstance(value, dict | list):
        for v in value.values() if isinstance(value, dict) else value:
            yield from _leaves(v)
    elif value is not None:
        yield str(value)


def _lines(texts: Iterable[str]) -> tuple[str, ...]:
    """Each line of an arm's outputs, with its whitespace collapsed."""
    return tuple(" ".join(line.split()) for t in texts for line in t.splitlines())


@pytest.fixture(scope="module")
def d_hay(ctx: BuildContext, space: dict[str, Any], compiled: Path) -> tuple[str, ...]:
    """Genie, the UC docs, the metric views, the functions and reference sets."""
    sql = compiled / "sql"
    files = [*(compiled / "metric_views").glob("*.yaml"), *sql.glob("[56]0_*.sql")]
    rows = [v for r in uc_metadata.doc_rows(ctx) for v in r if v]
    return _lines([*_leaves(space), *rows, *(p.read_text() for p in files)])


@pytest.fixture(scope="module")
def n_hay(ctx: BuildContext, arm_n: NeoTools) -> tuple[str, ...]:
    """Every get_context result, and the reference sets and rows the load writes,
    which get_reference serves."""
    names = [NO_CONCEPT, *(" ".join((c.name, *c.synonyms)) for c in ctx.kb.concepts)]
    calls = [arm_n.get_context({"question": q, "role": ROLE}) for q in names]
    assert all(c.error is None for c in calls)
    catalog = ManifestCatalogReader(ctx.manifest)
    plan = build_plan(BuildInputs(ctx.manifest, ctx.kb, catalog, ctx.reference))
    rows = [*plan.node_rows("ReferenceSet"), *plan.node_rows("ReferenceRow")]
    return _lines([*(v for c in calls for v in _leaves(c.result)), *_leaves(rows)])


def _uc(value: str) -> str:
    try:
        return uc_table(value)
    except CompileError:
        return value


@pytest.fixture(scope="module")
def lost(d_hay: tuple[str, ...], n_hay: tuple[str, ...]) -> dict[str, set[str]]:
    """The platforms each item does not reach. A relationship needs one line."""
    hays = {"databricks": (d_hay, " ".join(d_hay)), "neo4j": (n_hay, " ".join(n_hay))}
    out: dict[str, set[str]] = {}
    for item, needles in ITEMS.items():
        out[item] = set()
        for arm, (lines, text) in hays.items():
            want = [_uc(v) for v in needles] if arm == "databricks" else needles
            if item.startswith("concept_relationships:"):
                ok = any(all(v in line for v in want) for line in lines)
            else:
                ok = all(v in text for v in want)
            out[item] |= set() if ok else {arm}
    return out


@pytest.mark.parametrize("case", CASES)
def test_every_item_reaches_both_arms_or_is_listed(
    case: str, lost: dict[str, set[str]]
) -> None:
    for pattern, arm in OPEN_GAPS:
        if pattern == case:
            hit = [i for i, m in lost.items() if fnmatchcase(i, pattern) and arm in m]
            assert hit, f"OPEN_GAPS pair ({pattern}, {arm}) matches no missing item"
    if "*" in case:
        return
    assert case in ITEMS, f"not_expressible.yaml lists an unknown item {case}"
    listed = {g.platform for g in GAPS if g.item == case}
    listed |= {arm for pattern, arm in OPEN_GAPS if fnmatchcase(case, pattern)}
    assert lost[case] == listed, f"misses {lost[case]}, listed {listed}"
