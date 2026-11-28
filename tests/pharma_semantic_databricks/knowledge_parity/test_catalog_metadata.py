"""Compare table and column documentation and tags with arm N."""

from __future__ import annotations

import json
from typing import Any

from pharma_semantic.databricks import uc_metadata
from pharma_semantic.databricks.common import ident, slug, uc_column, uc_table
from pharma_semantic.databricks.context import BuildContext

from ..conftest import Row
from .conftest import (
    COLUMN_CONCEPT,
    COLUMN_METRICS,
    COLUMN_POLICIES,
    COLUMN_POLICY_ITEM,
    TAG_KEY_FORBIDDEN,
    TAG_MAX_CHARS,
    ArmN,
    _governed,
    _list,
    _same,
    _section,
    _table_docs,
    _text,
)


def _table_pieces(n: ArmN, table: str, policy_text: dict[str, str]) -> list[str]:
    """Arm N's facts about a table, in the sentences of arm D's table doc."""
    row = n.tables[table]
    pieces = []
    if row["status"] != "ratified":
        status = f"Status: {row['status']}."
        if row["reason"]:
            status += f" {row['reason']}"
        if row["replaced_by"]:
            status += f" Use {uc_table(row['replaced_by'])} instead."
        pieces.append(status)
    else:
        pieces += [
            f"Data product: {p['name']}, id {p['id']}, owned by {p['owner']}, "
            f"status {p['status']}. {p['description']}"
            for p in n.products.values()
            if table in p["tables"]
        ]
        pieces += [
            f"Business concept: {c['name']}, id {c['id']}. {c['definition']}"
            for c in n.concepts.values()
            if any(m["table"] == table for m in c["maps_to"])
        ]
    pieces += [
        policy_text[p["policy"]]
        for p in sorted(n.policies.values(), key=lambda p: p["policy"])
        if table in p["tables"]
    ]
    return pieces


def test_every_table_doc_holds_arm_n_facts_and_nothing_else(
    ctx: BuildContext,
    n: ArmN,
    d_policies: dict[str, Row],
    d_docs: dict[tuple[str, str | None], str],
) -> None:
    policy_text = {key: d["line"][2:] for key, d in d_policies.items()}
    with_products = {
        t
        for (t, col), text in d_docs.items()
        if col is None and "Data product:" in text
    }
    assert with_products <= {uc_table(t) for t in n.tables}
    for table, row in n.tables.items():
        doc = d_docs[(uc_table(table), None)]
        base = row["description"] or ""
        assert doc.startswith(base), table
        rest = doc[len(base) :]
        for piece in _table_pieces(n, table, policy_text):
            assert piece in rest, (table, piece)
            rest = rest.replace(piece, "", 1)
        # Arm N lists reports by product, but arm D names each on the tables it
        # reads, so the reads come from the knowledge.
        ratified = row["status"] == "ratified"
        for r in (r for r in ctx.kb.reports if ratified and table in r.reads):
            line = f"Report: {r.name}, owned by {r.owner}. {r.description}"
            assert line in rest, (table, line)
            rest = rest.replace(line, "", 1)
        assert not rest.strip(), f"arm D's doc of {table} adds: {rest.strip()}"


def test_every_column_doc_matches_arm_n(
    n: ArmN, d_docs: dict[tuple[str, str | None], str], uc_names: dict[str, str]
) -> None:
    facts = n.column_facts()
    compared = set()
    for (uc, column), text in d_docs.items():
        if column is None or uc not in uc_names:
            continue
        metrics = COLUMN_METRICS.search(text)
        policies = COLUMN_POLICIES.search(text)
        d = {
            "concepts": sorted(set(COLUMN_CONCEPT.findall(text))),
            "metrics": _list(metrics and metrics[1]),
            "policies": COLUMN_POLICY_ITEM.findall(policies[1]) if policies else [],
        }
        if not any(d.values()):
            continue
        table = uc_names[uc]
        compared.add((table, column))
        n_row = {
            "concepts": n.concept_columns(table, column.lower()),
            **facts.get((table, column), {"metrics": [], "policies": []}),
        }
        _same("column", (table, column), d, n_row)
    assert compared
    # Arm N names no metric or policy on a column whose arm D doc leaves it out.
    assert set(facts) <= compared, sorted(set(facts) - compared)


# ---------------------------------------------------------------- coverage


def test_each_compared_field_holds_a_value_somewhere(
    n: ArmN,
    d_policy_on_table: dict[tuple[str, str], Row],
    d_docs: dict[tuple[str, str | None], str],
) -> None:
    # Without a value somewhere, a comparison above would pass on empty lists.
    assert any(c["synonyms"] for c in n.concepts.values())
    assert any(c["id_prefixes"] for c in n.concepts.values())
    assert any(r["columns"] for r in d_policy_on_table.values())
    assert any(r["permits"] for r in d_policy_on_table.values())
    columns = [text for (_, col), text in d_docs.items() if col is not None]
    assert any(COLUMN_METRICS.search(text) for text in columns)
    assert any(COLUMN_POLICIES.search(text) for text in columns)
    facts = n.column_facts().values()
    assert any(f["metrics"] for f in facts)
    assert any(f["policies"] for f in facts)


# ---------------------------------------------------------------- arm D only
# These cover every table, sandbox tables too, and the column tags and docs.


def test_each_table_doc_carries_the_text_of_its_policies(ctx: BuildContext) -> None:
    docs = _table_docs(ctx)
    rows = {(r[0], r[1]): r[2] for r in uc_metadata.doc_rows(ctx)}
    for table, policy in _governed(ctx):
        doc = docs[table]
        assert policy.text in doc.comment, (table, policy.id)
        assert policy.alternative in doc.comment, (table, policy.id)
        # A foreign table has no UC comment, so uc_describe reads this row.
        assert rows[(doc.uc_name, None)] == doc.comment


def test_policy_tags_on_tables_and_columns(ctx: BuildContext, all_sql: str) -> None:
    for table, policy in _governed(ctx):
        key = f"pharma_policy_{slug(policy.id)}"
        stmt = (
            f"SET TAG ON TABLE {uc_table(table)} {ident(key)} = {ident(policy.effect)}"
        )
        assert stmt in all_sql, stmt
    columns = [(ref, p) for p in ctx.kb.policies for ref in p.columns]
    assert columns
    for ref, policy in columns:
        table, column = uc_column(ref)
        key = f"pharma_policy_{slug(policy.id)}"
        stmt = (
            f"SET TAG ON COLUMN {table}.{ident(column)} {ident(key)} = "
            f"{ident(policy.effect)}"
        )
        assert stmt in all_sql, stmt


def test_concept_synonyms_and_id_prefixes_reach_genie_and_the_columns(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    text = _text(space)
    docs = _table_docs(ctx)
    concepts = [c for c in ctx.kb.concepts if c.synonyms or c.id_prefixes]
    assert any(c.id_prefixes for c in concepts)
    for concept in concepts:
        line = next(
            x
            for x in _section(text, "Concepts")
            if x.startswith(f"- Concept: {concept.name}")
        )
        for word in (*concept.synonyms, *concept.id_prefixes):
            assert word in line, (concept.name, word)
        prefixes = f"Id prefixes: {', '.join(concept.id_prefixes)}."
        for mapping in concept.maps_to:
            columns = docs[mapping.table].columns
            for column in mapping.columns:
                comment = columns[column]
                for word in concept.synonyms:
                    assert word in comment, (mapping.table, column, word)
                # Id prefixes are on the id columns only, such as MATERIAL_ID.
                if concept.id_prefixes:
                    is_id = column.lower().endswith("_id")
                    assert (prefixes in comment) is is_id, (mapping.table, column)


def test_no_implementation_note_reaches_a_doc_or_the_genie_text(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    notes = [p.implementation_note for p in ctx.kb.policies if p.implementation_note]
    assert notes
    rows = json.dumps(uc_metadata.doc_rows(ctx))
    for note in notes:
        assert note not in rows
        assert note not in _text(space)


def test_policy_tags_follow_the_uc_tag_rules(ctx: BuildContext) -> None:
    # https://docs.databricks.com/aws/en/database-objects/tags
    tags = uc_metadata.policy_tags(ctx)
    assert tags
    for name, values in tags.items():
        assert len(values) <= 50, name
        for key, value in values.items():
            assert not TAG_KEY_FORBIDDEN.search(key), key
            assert len(key) <= TAG_MAX_CHARS
            assert len(value) <= TAG_MAX_CHARS
            assert key == key.strip() and value == value.strip()
