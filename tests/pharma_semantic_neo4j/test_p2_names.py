"""neo-layer-5 rule 1, steps.md "P2 names usable": every ``object`` and
``references`` name N's P2 gives for an FK in the load plan is accepted by N's
describe_object and join_path, and by run_sql, which reads every such table."""

from __future__ import annotations

import functools
from typing import Any

import pytest

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import _registries
from pharma_eval.agent.config import Principal, load_arms_config
from pharma_eval.agent.fakes import FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.registry import ToolContext
from pharma_eval.records import Arm, Role
from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import BuildInputs, build_plan
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.knowledge_policy import split_column
from pharma_semantic.shared.tags_constraints import tags_and_constraints
from pharma_semantic.shared.tool_contract import Platform

from ..pharma_semantic_databricks.conftest import PlanGraph
from .conftest import REPO
from .tools.conftest import ok

FK = tuple[str, str]


@pytest.fixture(scope="module")
def graph(module_inputs: BuildInputs) -> PlanGraph:
    return PlanGraph(build_plan(module_inputs))


@pytest.fixture(scope="module")
def tools(module_inputs: BuildInputs, graph: PlanGraph) -> NeoTools:
    shared = functools.partial(tags_and_constraints, module_inputs.kb)
    return NeoTools(graph, tags_of=shared)


@pytest.fixture(scope="module")
def fks(tools: NeoTools, graph: PlanGraph) -> list[FK]:
    """Each FK P2 gives for a plan table, as its (object, references)."""
    p2s = [ok(tools.describe_object({"object": t})) for t in graph.nodes("Table")]
    out = [
        (p["object"], c["references"])
        for p in p2s
        for c in p["constraints"]
        if c["type"] == "FOREIGN KEY"
    ]
    assert out, "the plan holds no FK, so the walk checks nothing"
    return out


def _names(fks: list[FK]) -> list[str]:
    return sorted({n for fk in fks for n in fk})


def _reads(path: dict[str, Any]) -> set[str]:
    return {split_column(step)[0] for step in path["steps"]}


def test_describe_object_finds_every_p2_name(tools: NeoTools, fks: list[FK]) -> None:
    for name in _names(fks):
        p2 = ok(tools.describe_object({"object": name}))
        assert (p2["found"], p2["type"], p2["object"]) == (True, "TABLE", name)


def test_join_path_finds_the_paths_that_read_each_p2_name(
    tools: NeoTools, graph: PlanGraph, fks: list[FK]
) -> None:
    """A name finds each path that reads it, and an FK finds directly each path
    that reads both of its tables."""
    paths = graph.read(cypher.query(cypher.TOOLS_FILE, "join_paths"))
    asks = [
        (n, p["to_concept"], {p["name"]})
        for n in _names(fks)
        for p in paths
        if n in _reads(p)
    ]
    assert asks
    asks += [(a, b, {p["name"] for p in paths if {a, b} <= _reads(p)}) for a, b in fks]
    for start, end, want in (ask for ask in asks if ask[2]):
        out = ok(tools.join_path({"from": start, "to": end}))
        assert not out["chained"] and want <= {p["name"] for p in out["paths"]}, start


def test_run_sql_reads_every_p2_name(fks: list[FK]) -> None:
    arms = load_arms_config(REPO / "eval/config/arms.yaml")
    backend = FakeSqlBackend(Platform.DATABRICKS)
    base = BaseTools(dry_run_catalog(), backend)
    registry = _registries(arms, [Arm.NEO4J], base, None)[Arm.NEO4J]
    principal = Principal(role=Role.SUPPLY_PLANNER, name="sp-test-supply-planner")
    ctx = ToolContext("t_N_Q1_r1", "Q1", Role.SUPPLY_PLANNER, principal)
    semantic = {"sql": "SELECT * FROM pharma_semantic.x"}
    assert registry.dispatch("run_sql", semantic, ctx).error, "N's run_sql is fenced"
    # The names come from the knowledge, and the fake backend runs nothing.
    sqls = [f"SELECT * FROM {name}" for name in _names(fks)]  # noqa: S608
    for sql in sqls:
        assert registry.dispatch("run_sql", {"sql": sql}, ctx).error is None, sql
    assert backend.calls == [(principal.name, sql) for sql in sqls]
