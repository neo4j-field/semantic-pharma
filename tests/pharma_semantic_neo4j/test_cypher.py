"""The committed Cypher files: load statements bind the keys their names give and
every statement is parameterized."""

from __future__ import annotations

import re

import pytest

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import apply_schema, load, with_labels
from pharma_semantic.neo4j.cypher import SUPERSEDED_CONSTRAINTS
from pharma_semantic.neo4j.model import NODE_KEYS, LoadPlan, PlanError

from .conftest import FakeGraph

STATEMENTS = cypher.all_statements()


def test_each_load_statement_binds_the_keys_its_name_gives() -> None:
    for name, text in cypher.load_file(cypher.LOAD_FILE).items():
        match name.split("_"):
            case ["rel", "concept", "to", "concept"]:
                want = ["(a:Concept {id: row.start})", "MERGE (a)-[:$(row.type)]->(b)"]
            case ["node", key]:
                want = [f"MERGE (n:$($label) {{{key}: row.key}})"]
            case ["prune", key]:
                want = ["MATCH (n:$($label))", f"n.{key} IS NULL OR NOT n.{key} IN"]
            case ["rel", start, end, *by]:
                merge = f" {{{by[1]}: row.merge}}" if by else ""
                want = [
                    f"(a:$($start) {{{start}: row.start}})",
                    f"(b:$($end) {{{end}: row.end}})",
                    f"MERGE (a)-[r:$($type){merge}]->(b)",
                ]
            case _:
                pytest.fail(f"unexpected load statement {name}")
        assert all(part in text for part in want), (name, want)
        # Only the concept statement names a label in its text.
        assert name.endswith("concept") or not re.search(r"[(\[]\w+:\w", text), name


@pytest.mark.parametrize("key", sorted(STATEMENTS), ids=lambda k: f"{k[0]}:{k[1]}")
def test_statement_is_parameterized(key: tuple[str, str]) -> None:
    text = STATEMENTS[key]
    assert text.startswith("CYPHER 25\n")
    assert text.count("CYPHER 25") == 1
    # No literal values: strings, numbers in predicates or Python format fields.
    assert not re.search(r"'[^']*'|\"[^\"]*\"", text), "string literal in statement"
    assert not re.search(r"[=<>]\s*-?\d", text), "numeric literal in a predicate"
    assert "{}" not in text and "%s" not in text
    assert "--" not in text, "SQL comment in Cypher"


def test_load_statements_merge_on_keys() -> None:
    for (file, name), text in STATEMENTS.items():
        if file != cypher.LOAD_FILE:
            continue
        assert "CREATE" not in text, name
        if name.startswith("prune_"):
            assert "$keys" in text and "DETACH DELETE n" in text, name
        else:
            assert "UNWIND $rows AS row" in text, name


def test_load_uses_only_committed_statements(plan: LoadPlan) -> None:
    graph = FakeGraph()
    runs = load(graph, plan, batch_size=10)
    assert runs == len(graph.calls)
    names = {name for name, _ in graph.calls}
    assert set(cypher.load_file(cypher.LOAD_FILE)) <= names
    assert "MedicinalProduct" in {p["label"] for p in graph.called("node_name")}
    assert "APPROVED_SUBSTITUTE" in {p["type"] for p in graph.called("rel_name_name")}
    assert all(len(p.get("rows", [])) <= 10 for _, p in graph.calls)
    # The schema comes first, then nodes before any relationship.
    first_rel = next(i for i, (n, _) in enumerate(graph.calls) if n.startswith("rel_"))
    assert all(not n.startswith("rel_") for n, _ in graph.calls[:first_rel])
    assert graph.calls[0][0].startswith("drop_constraint_")


def test_load_writes_only_declared_labels_into_the_text() -> None:
    text = cypher.query(cypher.LOAD_FILE, "rel_id_name")
    filled = with_labels(text, {"start": "Concept", "end": "Metric"})
    assert "(a:Concept {id: row.start})" in filled
    assert "(b:Metric {name: row.end})" in filled and "$($type)" in filled
    with pytest.raises(PlanError, match="undeclared"):
        with_labels(text, {"start": "Concept", "end": "Metric) DETACH DELETE (x"})


def test_schema_drops_superseded_constraints_before_creating_any() -> None:
    graph = FakeGraph()
    runs = apply_schema(graph)
    names = [name for name, _ in graph.calls]
    assert runs == len(names)
    drops = len(SUPERSEDED_CONSTRAINTS)
    assert names[:drops] == [f"drop_constraint_{n}" for n in SUPERSEDED_CONSTRAINTS]
    assert all(not n.startswith("drop_") for n in names[drops:])
    schema = cypher.load_file(cypher.SCHEMA_FILE)
    for name in SUPERSEDED_CONSTRAINTS:
        assert schema[f"drop_constraint_{name}"].endswith(
            f"DROP CONSTRAINT {name} IF EXISTS"
        )


def test_superseded_constraint_names_are_not_reused() -> None:
    assert set(SUPERSEDED_CONSTRAINTS).isdisjoint(cypher.constraint_names())


def test_load_prunes_each_label_last_with_the_plan_keys(plan: LoadPlan) -> None:
    graph = FakeGraph()
    load(graph, plan, batch_size=10)
    prunes = [(n, p) for n, p in graph.calls if n.startswith("prune_")]
    assert [(n, p["label"]) for n, p in prunes] == [
        (f"prune_{key}", label) for label, key in NODE_KEYS.items()
    ]
    assert graph.calls[-len(prunes) :] == prunes
    [keys] = [p["keys"] for _, p in prunes if p["label"] == "Policy"]
    assert keys == [row["key"] for row in plan.node_rows("Policy")]
    assert "POL-DUA-01" in keys


def test_parse_named_rejects_duplicates_and_empty() -> None:
    with pytest.raises(cypher.CypherFileError, match="duplicate"):
        cypher.parse_named("// name: a\nCYPHER 25\nRETURN 1\n// name: a\nX", "t")
    with pytest.raises(cypher.CypherFileError, match="empty"):
        cypher.parse_named("// name: a\n// only a comment\n", "t")
    parsed = cypher.parse_named(
        "// header\n// name: a\n// doc\nCYPHER 25\nRETURN 1\n", "t"
    )
    assert parsed == {"a": "CYPHER 25\nRETURN 1"}
