"""Assemble the load plan from every source, then load it in batches.

The plan is built in a fixed order: catalog, semantics, supply network and
reference data. Later steps look up nodes the earlier steps created, for example
to link a prior decision to the tables it used.

The load applies ``schema.cypher`` first, then every node statement, then every
relationship statement. Each statement runs as ``UNWIND $rows`` over batches.
All statements MERGE on keys, so running the load twice changes nothing.

Last, the load prunes: for each label the plan manages, it deletes the nodes the
plan does not hold, with their relationships. A rebuild therefore drops data that
left the sources. Nodes with labels the plan does not manage are left alone.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.catalog import CatalogReader, compile_catalog
from pharma_semantic.neo4j.graph import Graph
from pharma_semantic.neo4j.model import NODE_SPECS, REL_SPECS, LoadPlan, chunks
from pharma_semantic.neo4j.reference import compile_reference
from pharma_semantic.neo4j.semantic import compile_semantics
from pharma_semantic.neo4j.sources import TableSource
from pharma_semantic.neo4j.supply import compile_supply
from pharma_semantic.shared.knowledge import KnowledgeBase
from pharma_semantic.shared.manifest import Manifest

LAYER_NAME = "pharma-knowledge"
BATCH_SIZE = 1000


@dataclass(frozen=True)
class BuildInputs:
    manifest: Manifest
    kb: KnowledgeBase
    catalog: CatalogReader
    source: TableSource
    imported: Mapping[str, list[dict[str, Any]]]


def build_plan(inputs: BuildInputs) -> LoadPlan:
    plan = LoadPlan()
    as_of = date.fromisoformat(inputs.manifest.as_of)
    plan.node(
        "Layer",
        LAYER_NAME,
        {
            "asOf": as_of,
            "manifestHash": inputs.manifest.manifest_hash,
            "seed": inputs.manifest.seed,
        },
    )
    compile_catalog(plan, inputs.catalog, inputs.kb)
    compile_semantics(plan, inputs.kb)
    compile_supply(plan, inputs.source, as_of)
    compile_reference(plan, inputs.kb, inputs.imported)
    return plan


def apply_schema(graph: Graph) -> int:
    statements = cypher.load_file(cypher.SCHEMA_FILE)
    for text in statements.values():
        graph.write(text)
    return len(statements)


def load(graph: Graph, plan: LoadPlan, batch_size: int = BATCH_SIZE) -> int:
    """Apply the schema, load every batch, then prune nodes the plan does not hold.

    Returns the number of statements run.
    """
    runs = apply_schema(graph)
    for spec in NODE_SPECS:
        text = cypher.query(cypher.LOAD_FILE, cypher.node_statement_name(spec))
        for batch in chunks(plan.node_rows(spec.label), batch_size):
            graph.write(text, {"rows": batch})
            runs += 1
    for rel in REL_SPECS:
        text = cypher.query(cypher.LOAD_FILE, cypher.rel_statement_name(rel))
        for batch in chunks(plan.rel_rows(rel.name), batch_size):
            graph.write(text, {"rows": batch})
            runs += 1
    text = cypher.query(cypher.LOAD_FILE, cypher.CONCEPT_REL_STATEMENT)
    for batch in chunks(plan.concept_rel_rows(), batch_size):
        graph.write(text, {"rows": batch})
        runs += 1
    return runs + prune(graph, plan)


def prune(graph: Graph, plan: LoadPlan) -> int:
    """Delete each managed label's nodes that the plan does not hold.

    ``DETACH DELETE`` removes their relationships too. Returns the number of
    statements run, one per managed label.
    """
    for spec in NODE_SPECS:
        keys = [row["key"] for row in plan.node_rows(spec.label)]
        text = cypher.query(cypher.LOAD_FILE, cypher.prune_statement_name(spec))
        graph.write(text, {"keys": keys})
    return len(NODE_SPECS)
