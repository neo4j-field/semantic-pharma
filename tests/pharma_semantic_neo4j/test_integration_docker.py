"""Load the fixture layer into a throwaway local Neo4j container and query it.

The test starts ``neo4j:2026.06.0-enterprise`` (or ``PHARMA_NEO4J_TEST_IMAGE``) on
a free local port, runs the real load, the count checks, the snapshot and every
tool, then loads again to show the load is idempotent, that a renamed concept
keeps its node and its relationships and that a rebuild prunes stale nodes. A
fresh database in the same container checks that the schema step migrates a
database built with the schema from before the id keys, so only one container
runs at a time. ``PHARMA_NEO4J_TEST_IMAGE`` must name an Enterprise image, since
``CREATE DATABASE`` fails on Community. It skips when Docker is not available.
Nothing here touches Aura or any cloud resource.
"""

from __future__ import annotations

import os
import secrets
import shutil
import socket
import subprocess
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest
from neo4j import Driver, GraphDatabase
from neo4j.exceptions import Neo4jError, ServiceUnavailable

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import BuildInputs, apply_schema, build_plan, load
from pharma_semantic.neo4j.checks import mismatches, plan_checks, source_checks
from pharma_semantic.neo4j.graph import Neo4jGraph
from pharma_semantic.neo4j.model import SUPERSEDED_CONSTRAINTS, LoadPlan
from pharma_semantic.neo4j.snapshot import export
from pharma_semantic.neo4j.tools import NeoTools

from .conftest import rename_concept

IMAGE = os.environ.get("PHARMA_NEO4J_TEST_IMAGE", "neo4j:2026.06.0-enterprise")
STARTUP_S = 120
OLD_SCHEMA = Path(__file__).parent / "fixtures" / "schema_before_id_keys.cypher"

pytestmark = pytest.mark.docker


def _docker_ready() -> bool:
    if shutil.which("docker") is None:
        return False
    probe = subprocess.run(
        ["docker", "info", "--format", "{{.ServerVersion}}"],
        capture_output=True,
        check=False,
    )
    return probe.returncode == 0


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@contextmanager
def _neo4j_container() -> Iterator[Driver]:
    """Start a throwaway Neo4j container and yield a driver connected to it."""
    if not _docker_ready():
        pytest.skip("Docker is not available")
    port = _free_port()
    password = secrets.token_hex(12)
    name = f"pharma-neo-test-{secrets.token_hex(4)}"
    subprocess.run(
        [
            "docker", "run", "-d", "--rm", "--name", name,
            "-p", f"127.0.0.1:{port}:7687",
            "-e", f"NEO4J_AUTH=neo4j/{password}",
            "-e", "NEO4J_ACCEPT_LICENSE_AGREEMENT=yes",
            IMAGE,
        ],
        check=True,
        capture_output=True,
    )  # fmt: skip
    try:
        driver = GraphDatabase.driver(
            f"bolt://127.0.0.1:{port}", auth=("neo4j", password)
        )
        deadline = time.monotonic() + STARTUP_S
        while True:
            try:
                driver.verify_connectivity()
                break
            except (ServiceUnavailable, OSError):
                if time.monotonic() > deadline:
                    raise
                time.sleep(1)
        with driver:
            yield driver
    finally:
        subprocess.run(["docker", "rm", "-f", name], capture_output=True, check=False)


@pytest.fixture(scope="module")
def neo4j_driver() -> Iterator[Driver]:
    with _neo4j_container() as driver:
        yield driver


@pytest.fixture(scope="module")
def neo4j_graph(neo4j_driver: Driver) -> Neo4jGraph:
    return Neo4jGraph(neo4j_driver, "neo4j")


@pytest.fixture(scope="module")
def loaded(neo4j_graph: Neo4jGraph, module_inputs: BuildInputs) -> dict[str, Any]:
    plan = build_plan(module_inputs)
    load(neo4j_graph, plan, batch_size=50)
    return {"plan": plan, "inputs": module_inputs}


def test_counts_match_plan_and_sources(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any]
) -> None:
    plan: LoadPlan = loaded["plan"]
    inputs: BuildInputs = loaded["inputs"]
    checks = plan_checks(neo4j_graph, plan) + source_checks(
        neo4j_graph, inputs.source, inputs.catalog
    )
    assert mismatches(checks) == []


def test_second_load_changes_nothing(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any]
) -> None:
    before = export(neo4j_graph)
    load(neo4j_graph, loaded["plan"], batch_size=7)
    after = export(neo4j_graph)
    assert after.sha256 == before.sha256
    assert mismatches(plan_checks(neo4j_graph, loaded["plan"])) == []
    assert "CREATE (:Layer {asOf: date('2026-09-30')" in after.text


def test_trace_ignores_expired_and_future_bom_edges(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any]
) -> None:
    out = NeoTools(neo4j_graph).trace_supply_exposure({"supplier_id": "S-104"})
    assert out.error is None
    result = out.result
    assert [f["finished_good"] for f in result["finished_goods"]] == [
        "FG-1001",
        "FG-1002",
        "FG-3001",
    ]
    fg1001 = result["finished_goods"][0]
    assert fg1001["ndc11"] == "70001010130"
    assert fg1001["in_commercial_db"] is True
    assert fg1001["example_path"] == [
        "RM-221", "CMP-310", "SEMI-031", "SEMI-044", "FILL-501", "FG-1001",
    ]  # fmt: skip
    assert result["ndc11_in_commercial_db"] == 3
    assert result["expired_bom_edges_ignored_count"] == 1
    assert out.meta.truncated is False
    starting = {s["material"]: s for s in result["starting_materials"]}
    assert starting["RM-221"]["single_source"] is True
    assert starting["RM-300"]["single_source"] is False
    assert [m["material"] for m in result["single_source_materials_downstream"]] == [
        "SEMI-044"
    ]
    assert result["approved_substitute_check"] == [
        {
            "brand": "LACRIVIA",
            "substitute": "CYCLOSPORINE OS",
            "condition": "unless constrained by the same supply issue",
            "substitute_also_constrained": True,
            "rule": "BR-SUB-01",
        }
    ]


def test_trace_with_material_filter(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any]
) -> None:
    out = NeoTools(neo4j_graph).trace_supply_exposure(
        {"supplier_id": "S-104", "material_id": "RM-221"}
    )
    assert [f["finished_good"] for f in out.result["finished_goods"]] == [
        "FG-1001",
        "FG-1002",
    ]
    assert (
        out.result["approved_substitute_check"][0]["substitute_also_constrained"]
        is False
    )
    missing = NeoTools(neo4j_graph).trace_supply_exposure(
        {"supplier_id": "S-104", "material_id": "RM-999"}
    )
    assert missing.error == "S-104 does not supply RM-999"


def test_lead_times_worked_example(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any]
) -> None:
    out = NeoTools(neo4j_graph).get_lead_times(
        {"material_id": "RM-221", "finished_good": "FG-1001"}
    )
    assert out.error is None
    stages = out.result["stages"]
    assert [s["material"] for s in stages] == [
        "RM-221", "CMP-310", "SEMI-031", "SEMI-044", "FILL-501", "FG-1001",
    ]  # fmt: skip
    assert [s["stage_days"] for s in stages] == [6, 10, 4, 8, 3, 19]
    assert out.result["total_days_from_arrival_to_dc"] == 50
    assert stages[4]["source"] == "MES standard times: FILL default"
    not_fg = NeoTools(neo4j_graph).get_lead_times(
        {"material_id": "RM-221", "finished_good": "CMP-310"}
    )
    assert not_fg.error == "CMP-310 is not a finished good (type COMPONENT)"


def test_reference_sets(neo4j_graph: Neo4jGraph, loaded: dict[str, Any]) -> None:
    tools = NeoTools(neo4j_graph)
    subs = tools.get_reference({"set_name": "approved_substitutes", "key": "LACRIVIA"})
    assert subs.result == [
        {
            "brand": "LACRIVIA",
            "substitute": "CYCLOSPORINE OS",
            "condition": "unless constrained by the same supply issue",
        }
    ]
    lead = tools.get_reference({"set_name": "lead_times", "key": "RM-221"})
    assert [r.get("material_id") for r in lead.result] == ["RM-221"]
    assert tools.get_reference({"set_name": "channels"}).result == [
        {"code": "MO", "name": "Mail order"},
        {"code": "RET", "name": "Retail"},
    ]
    market = tools.get_reference({"set_name": "market_definition", "key": "LACRIVIA"})
    assert [r["ndc11"] for r in market.result] == ["70001010130"]
    crosswalk = tools.get_reference({"set_name": "ndc_crosswalk", "key": "OCULON"})
    assert crosswalk.result[0]["fabric_ndc"] == "70001-0201-05"
    assert tools.get_reference({"set_name": "nope"}).error is not None
    lower = tools.get_reference({"set_name": "approved_substitutes", "key": "lacrivia"})
    assert lower.result == subs.result
    assert (
        tools.get_reference({"set_name": "market_definition", "key": "lacrivia"}).result
        == market.result
    )


def test_policy_and_context(neo4j_graph: Neo4jGraph, loaded: dict[str, Any]) -> None:
    tools = NeoTools(neo4j_graph)
    denied = tools.check_policy(
        {
            "tables": ["raw_3p.pathpt_lvl"],
            "role": "COMP_ANALYST",
            "purpose": "rank reps by patient starts for the incentive payout",
        }
    )
    assert denied.result["decision"] == "deny"
    assert {v["policy"] for v in denied.result["violations"]} == {"POL-DUA-01"}
    assert denied.result["masking"][0]["policy"] == "POL-PHI-02"
    bare = tools.check_policy(
        {
            "tables": [" `PATHPT_LVL` ", "no_such_table"],
            "role": "market_access",
            "purpose": "plan access strategy",
        }
    )
    assert bare.result["tables_checked"] == ["pharma_demo.raw_3p.pathpt_lvl"]
    assert bare.result["unknown_tables"] == ["no_such_table"]
    assert bare.result["decision"] == "unknown"
    ceo = tools.check_policy({"tables": [], "role": "CEO", "purpose": "p"})
    assert ceo.error is not None and ceo.error.startswith("unknown role CEO")

    context = tools.get_context(
        {"question": "Which suppliers are single source for our materials?",
         "role": "SUPPLY_PLANNER"}
    )  # fmt: skip
    assert context.error is None
    concepts = {c["name"]: c for c in context.result["concepts"]}
    assert "Supplier" in concepts
    assert concepts["Supplier"]["synonyms"] == ["vendor"]
    assert concepts["Supplier"]["id_prefixes"] == ["S"]
    assert context.result["tables"]
    tables = {t["table"]: t for t in context.result["tables"]}
    assert tables["SUPPLY_DEMO.dbo.SUPPLIER_MATERIAL"]["columns"] == [
        {"column": "QUALIFIED_FLG", "metrics": ["qualified_supplier_count"],
         "policies": []}
    ]  # fmt: skip
    # A deprecated table lists no columns.
    assert tables["SUPPLY_DEMO.dbo.BOM_FLAT_LEGACY"]["columns"] == []
    # POL-AGT-05 restricts no table, so every context lists it, with no tables.
    supply_policies = {p["policy"]: p for p in context.result["policies"]}
    assert supply_policies["POL-AGT-05"]["tables"] == []
    assert supply_policies["POL-AGT-05"]["columns"] == []

    patient = tools.get_context(
        {"question": "Rank reps by patient abandonment using the patient-level data "
         "so we can use it for the IC bonus.", "role": "COMP_ANALYST"}
    )  # fmt: skip
    policies = {p["policy"]: p for p in patient.result["policies"]}
    assert "POL-DUA-01" in policies
    assert "POL-AGT-05" in policies
    assert policies["POL-PHI-02"]["columns"] == [
        {"table": "pharma_demo.raw_3p.pathpt_lvl", "column": "pat_key"}
    ]
    assert policies["POL-IC-03"]["permits"] == ["COMP_ANALYST", "FIELD_SALES"]
    assert policies["POL-DUA-01"]["permits"] == []
    patient_tables = {t["table"]: t for t in patient.result["tables"]}
    assert patient_tables["pharma_demo.raw_3p.pathpt_lvl"]["columns"] == [
        {"column": "pat_key", "metrics": [],
         "policies": [{"id": "POL-PHI-02", "effect": "mask"}]}
    ]  # fmt: skip
    adj = {c["column"]: c for c in patient_tables["pharma_demo.raw_3p.clmlns_adj"]
           ["columns"]}  # fmt: skip
    assert "paid_rate" in adj["adj_stat"]["metrics"]
    # An unratified metric is left off its columns.
    assert "paid_rate_rep_v1" not in {m for c in adj.values() for m in c["metrics"]}

    nothing = tools.get_context({"question": "zzz qqq", "role": "COMP_ANALYST"})
    assert nothing.result["concepts"] == []
    assert [p["policy"] for p in nothing.result["policies"]] == ["POL-AGT-05"]

    memory = tools.get_context(
        {"question": "What did we conclude last time about exposure to supplier "
         "S-104, and has its next ship date changed since?",
         "role": "SUPPLY_PLANNER"}
    )  # fmt: skip
    assert [d["id"] for d in memory.result["prior_decisions"]] == ["DT-Q14-001"]

    paid = tools.get_context(
        {"question": 'Which sources feed "paid rate", and is it defined the same way '
         "in the Payer Report and the Rep Report?", "role": "MARKET_ACCESS"}
    )  # fmt: skip
    metrics = {m["name"]: m for c in paid.result["concepts"] for m in c["metrics"]}
    assert metrics["paid_rate_rep_v1"]["status"] == "unratified"
    assert metrics["paid_rate_rep_v1"]["variant_of"] == ["paid_rate"]
    assert metrics["paid_rate_rep_v1"]["guidance"] == (
        "Refuse to report it. Use paid_rate instead."
    )
    assert metrics["paid_rate"]["guidance"] is None


def test_slow_read_times_out_as_a_tool_error(neo4j_driver: Driver) -> None:
    slow = "CYPHER 25 UNWIND range(1, 1000000000) AS x RETURN count(x) AS n"
    graph = Neo4jGraph(neo4j_driver, "neo4j", read_timeout_s=0.5)
    with pytest.raises(Neo4jError):
        graph.read(slow)

    class SlowGraph(Neo4jGraph):
        def read(self, query: str, params: Any = None) -> list[dict[str, Any]]:
            return super().read(slow)

    out = NeoTools(SlowGraph(neo4j_driver, "neo4j", read_timeout_s=0.5)).get_context(
        {"question": "q", "role": "R"}
    )
    assert out.result is None
    assert out.error is not None
    assert "error" in out.to_dict()


def _constraint_names(graph: Neo4jGraph) -> set[str]:
    rows = graph.read("CYPHER 25 SHOW CONSTRAINTS YIELD name RETURN name")
    return {row["name"] for row in rows}


@pytest.fixture
def fresh_graph(neo4j_driver: Driver) -> Iterator[Neo4jGraph]:
    """A new empty database in the shared container, dropped after the test."""
    system = Neo4jGraph(neo4j_driver, "system")
    name = f"migrate{secrets.token_hex(4)}"
    system.write("CREATE DATABASE $name WAIT", {"name": name})
    try:
        yield Neo4jGraph(neo4j_driver, name)
    finally:
        system.write("DROP DATABASE $name IF EXISTS WAIT", {"name": name})


def test_schema_step_migrates_a_database_built_before_the_id_keys(
    fresh_graph: Neo4jGraph,
) -> None:
    """Applies the old schema to a fresh database, then the current schema step."""
    old = cypher.parse_named(OLD_SCHEMA.read_text(encoding="utf-8"), str(OLD_SCHEMA))
    for statement in old.values():
        fresh_graph.write(statement)
    assert set(SUPERSEDED_CONSTRAINTS) <= _constraint_names(fresh_graph)
    apply_schema(fresh_graph)
    migrated = _constraint_names(fresh_graph)
    apply_schema(fresh_graph)
    assert migrated == set(cypher.constraint_names())
    assert _constraint_names(fresh_graph) == migrated


def _concept(graph: Neo4jGraph, concept_id: str) -> list[dict[str, Any]]:
    """Each node with the concept id: its name, element id and every link."""
    rows = graph.read(
        "CYPHER 25 MATCH (c:Concept {id: $id}) "
        "RETURN c.name AS name, elementId(c) AS node, "
        "COLLECT { MATCH (c)-[r]-(o) "
        "RETURN [type(r), startNode(r) = c, elementId(o)] } AS links",
        {"id": concept_id},
    )
    return [{**r, "links": sorted(map(tuple, r["links"]))} for r in rows]


def test_renamed_concept_keeps_its_node_and_relationships(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any], tmp_path: Path
) -> None:
    """Loads a knowledge copy with one concept renamed, then restores the layer."""
    plan: LoadPlan = loaded["plan"]
    original = export(neo4j_graph).sha256
    [before] = _concept(neo4j_graph, "purchase-order")
    assert before["name"] == "PurchaseOrder"
    assert before["links"]

    renamed = build_plan(rename_concept(tmp_path, "PurchaseOrder", "SupplyOrder"))
    load(neo4j_graph, renamed, batch_size=50)
    assert mismatches(plan_checks(neo4j_graph, renamed)) == []
    [after] = _concept(neo4j_graph, "purchase-order")
    assert after["name"] == "SupplyOrder"
    # The same node, linked to the same nodes the same way.
    assert after["node"] == before["node"]
    assert after["links"] == before["links"]
    old = neo4j_graph.read(
        "CYPHER 25 MATCH (c:Concept {name: $name}) RETURN c.id AS id",
        {"name": "PurchaseOrder"},
    )
    assert old == []

    load(neo4j_graph, plan, batch_size=50)
    assert _concept(neo4j_graph, "purchase-order") == [before]
    assert export(neo4j_graph).sha256 == original


def test_rebuild_prunes_stale_nodes(
    neo4j_graph: Neo4jGraph, loaded: dict[str, Any]
) -> None:
    """Runs last: it changes the graph, then rebuilds it to match the plan."""
    plan: LoadPlan = loaded["plan"]
    neo4j_graph.write(
        "CYPHER 25 "
        "MATCH (s:Supplier {id: $supplier}) "
        "CREATE (s)-[:SUPPLIES {qualified: true}]->(:Material {id: $material}) "
        "CREATE (:Table {fqName: $table, name: $table}) "
        "CREATE (:Material {name: $material}) "
        "CREATE (:Scratch {id: $material})",
        {"supplier": "S-104", "material": "RM-STALE", "table": "stale.dbo.GONE"},
    )
    assert mismatches(plan_checks(neo4j_graph, plan)) != []
    load(neo4j_graph, plan, batch_size=50)
    assert mismatches(plan_checks(neo4j_graph, plan)) == []
    gone = neo4j_graph.read(
        "CYPHER 25 MATCH (n) WHERE n.id = $material OR n.fqName = $table "
        "OR n.name = $material RETURN labels(n) AS labels",
        {"material": "RM-STALE", "table": "stale.dbo.GONE"},
    )
    # Only the node whose label the build does not manage is left.
    assert gone == [{"labels": ["Scratch"]}]
    neo4j_graph.write("CYPHER 25 MATCH (n:Scratch) DELETE n")
