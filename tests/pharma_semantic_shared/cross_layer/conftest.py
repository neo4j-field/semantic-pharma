"""The two sides the cross-layer pairs run on, built from one build context: D's
compiled layer, its store in DuckDB and its UC information schema, and arm N's
load plan with the metric specs and reference sets."""

from __future__ import annotations

from pathlib import Path

import duckdb
import pytest

from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.catalog import ManifestCatalogReader, compile_catalog
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.reference import compile_reference
from pharma_semantic.neo4j.semantic import compile_metric_specs, compile_semantics

from ...pharma_semantic_databricks.conftest import compiled, ctx  # noqa: F401
from ...pharma_semantic_databricks.test_get_context import store  # noqa: F401
from ...pharma_semantic_databricks.test_tools import UcExecutor, uc  # noqa: F401
from .sides import DSide, NSide, PairGraph, SharedMetric, shared_metrics


@pytest.fixture(scope="module")
def d_side(
    store: duckdb.DuckDBPyConnection,  # noqa: F811
    uc: UcExecutor,  # noqa: F811
    compiled: Path,  # noqa: F811
    ctx: BuildContext,  # noqa: F811
) -> DSide:
    imported = frozenset(s.name for s in ctx.kb.imported_sets)
    return DSide(store, uc, compiled, imported)


@pytest.fixture(scope="module")
def n_side(
    ctx: BuildContext,  # noqa: F811
    store: duckdb.DuckDBPyConnection,  # noqa: F811
) -> NSide:
    plan = LoadPlan()
    compile_catalog(plan, ManifestCatalogReader(ctx.manifest), ctx.kb)
    compile_semantics(plan, ctx.kb)
    compile_metric_specs(plan, ctx.kb, ctx.manifest.as_of)
    compile_reference(plan, ctx.kb, ctx.reference)
    return NSide(PairGraph(plan), store)


@pytest.fixture(scope="module")
def metrics(ctx: BuildContext) -> list[SharedMetric]:  # noqa: F811
    return shared_metrics(ctx.manifest.as_of)
