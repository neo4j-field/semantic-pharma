"""Arm D's artifacts hold every knowledge item that arm N's get_context exposes.

Arm N returns, for a question, the policies on each table, the status of every
metric, the concept synonyms and id prefixes and similar prior decisions. Each
test here starts from the shared knowledge and checks that the same item reaches
arm D: in a UC comment or table doc, a UC tag, the Genie text instruction or the
arm D prompt.
"""

from __future__ import annotations

import json
import re
from typing import Any

from pharma_eval.agent.prompts import DATABRICKS_SUFFIX, NEO4J_SUFFIX
from pharma_semantic.databricks import uc_metadata
from pharma_semantic.databricks.common import ident, slug, uc_column, uc_table
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.shared.knowledge import Policy

PRIOR_DECISIONS = "prior_decisions"
TAG_KEY_FORBIDDEN = re.compile(r"[.,\-=/:]")
TAG_MAX_CHARS = 256


def _text(space: dict[str, Any]) -> str:
    return "".join(space["instructions"]["text_instructions"][0]["content"])


def _governs(ctx: BuildContext, policy: Policy, table: str) -> bool:
    """Arm N's rule: a policy restricts a table it names, a table one of its
    columns is in, or a table whose status it lists."""
    return (
        table in policy.tables
        or any(ref.rpartition(".")[0] == table for ref in policy.columns)
        or ctx.status(table) in policy.table_status
    )


def _governed(ctx: BuildContext) -> list[tuple[str, Policy]]:
    pairs = [
        (t.fq_name, p)
        for t in ctx.tables()
        for p in ctx.kb.policies
        if _governs(ctx, p, t.fq_name)
    ]
    assert pairs
    return pairs


def _docs(ctx: BuildContext) -> dict[str, uc_metadata.TableDoc]:
    _, docs = uc_metadata.comment_statements(ctx)
    return {d.source: d for d in docs}


def _section(text: str, title: str) -> list[str]:
    """The lines of one section of the text instruction, after its title."""
    lines = text.splitlines()
    start = lines.index(title) + 1
    end = next((i for i in range(start, len(lines)) if not lines[i]), len(lines))
    return lines[start:end]


# ---------------------------------------------------------------- policies


def test_each_table_doc_carries_the_text_of_its_policies(ctx: BuildContext) -> None:
    docs = _docs(ctx)
    rows = {(r[0], r[1]): r[2] for r in uc_metadata.doc_rows(ctx)}
    for table, policy in _governed(ctx):
        doc = docs[table]
        assert policy.text in doc.comment, (table, policy.id)
        assert policy.alternative in doc.comment, (table, policy.id)
        # A foreign table has no UC comment, so uc_describe reads this row.
        assert rows[(doc.uc_name, None)] == doc.comment


def test_no_implementation_note_reaches_a_doc_or_the_genie_text(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    notes = [p.implementation_note for p in ctx.kb.policies if p.implementation_note]
    assert notes
    rows = json.dumps(uc_metadata.doc_rows(ctx))
    for note in notes:
        assert note not in rows
        assert note not in _text(space)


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


def test_genie_lists_every_policy_and_the_tables_it_restricts(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    text = _text(space)
    for policy in ctx.kb.policies:
        assert uc_metadata.policy_text(policy) in text, policy.id
    by_table = _section(text, "Policies by table")
    for table, policy in _governed(ctx):
        line = next(x for x in by_table if x.startswith(f"- {uc_table(table)}: "))
        assert f"{policy.id} ({policy.effect}" in line, line


# ---------------------------------------------------------------- metrics


def test_genie_lists_each_unratified_metric_with_its_status(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    text = _text(space)
    refused = _section(text, "Metrics you must not report")
    usable = _section(text, "Metrics")
    unratified = [m for m in ctx.kb.metric_links if m.status != "ratified"]
    assert unratified
    for link in unratified:
        line = next(x for x in refused if x.startswith(f"- {link.name} "))
        assert f"[status: {link.status}]" in line
        assert link.ratified_by in line
        if link.variant_of:
            assert f"Use {link.variant_of} instead." in line
        assert not any(link.name in x for x in usable)


def test_no_unratified_metric_is_a_usable_measure(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    # Outside the text instruction the space has no word of an unratified metric:
    # it is not a metric view, a benchmark, an example or a snippet.
    rest = dict(space)
    rest["instructions"] = {
        k: v for k, v in space["instructions"].items() if k != "text_instructions"
    }
    dumped = json.dumps(rest)
    for link in ctx.kb.metric_links:
        if link.status != "ratified":
            assert link.name not in dumped, link.name


# ---------------------------------------------------------------- concepts


def test_concept_synonyms_and_id_prefixes_reach_genie_and_the_columns(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    text = _text(space)
    docs = _docs(ctx)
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


# ---------------------------------------------------------------- prior decisions


def test_genie_says_how_to_read_the_prior_decisions(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    spec = next(s for s in ctx.kb.imported_sets if s.name == PRIOR_DECISIONS)
    section = " ".join(_section(_text(space), "Prior decisions"))
    assert f"pharma_semantic.tools.get_reference('{PRIOR_DECISIONS}', NULL)" in section
    assert "uc_get_reference" in section
    for name in spec.fields:
        assert name in section


def test_both_prompts_point_to_similar_past_answers() -> None:
    for suffix in (NEO4J_SUFFIX, DATABRICKS_SUFFIX):
        assert "if a similar past answer matches, start from it" in suffix.lower()
    assert f"uc_get_reference with set_name {PRIOR_DECISIONS}" in DATABRICKS_SUFFIX
    assert "get_context" not in DATABRICKS_SUFFIX
