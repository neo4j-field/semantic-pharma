"""The committed Cypher files: rendered files are current and every statement is
parameterized."""

from __future__ import annotations

import re

import pytest

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import load
from pharma_semantic.neo4j.model import NODE_SPECS, LoadPlan

from .conftest import FakeGraph

STATEMENTS = cypher.all_statements()


def test_rendered_files_are_current() -> None:
    assert (
        cypher.CYPHER_DIR / cypher.SCHEMA_FILE
    ).read_text() == cypher.render_schema()
    assert (cypher.CYPHER_DIR / cypher.LOAD_FILE).read_text() == cypher.render_load()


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
    assert "node_Material" in names
    assert "rel_COMPONENT_OF_Material_Material" in names
    assert cypher.CONCEPT_REL_STATEMENT in names
    assert all(len(p.get("rows", [])) <= 10 for _, p in graph.calls)
    # The schema comes first, then nodes before any relationship.
    first_rel = next(i for i, (n, _) in enumerate(graph.calls) if n.startswith("rel_"))
    assert all(not n.startswith("rel_") for n, _ in graph.calls[:first_rel])
    assert graph.calls[0][0].startswith("constraint_")


def test_load_prunes_each_label_last_with_the_plan_keys(plan: LoadPlan) -> None:
    graph = FakeGraph()
    load(graph, plan, batch_size=10)
    prunes = [(n, p) for n, p in graph.calls if n.startswith("prune_")]
    assert [n for n, _ in prunes] == [
        cypher.prune_statement_name(s) for s in NODE_SPECS
    ]
    assert graph.calls[-len(prunes) :] == prunes
    keys = dict(prunes)["prune_Supplier"]["keys"]
    assert keys == [row["key"] for row in plan.node_rows("Supplier")]
    assert "S-104" in keys


def test_parse_named_rejects_duplicates_and_empty() -> None:
    with pytest.raises(cypher.CypherFileError, match="duplicate"):
        cypher.parse_named("// name: a\nCYPHER 25\nRETURN 1\n// name: a\nX", "t")
    with pytest.raises(cypher.CypherFileError, match="empty"):
        cypher.parse_named("// name: a\n// only a comment\n", "t")
    parsed = cypher.parse_named(
        "// header\n// name: a\n// doc\nCYPHER 25\nRETURN 1\n", "t"
    )
    assert parsed == {"a": "CYPHER 25\nRETURN 1"}
