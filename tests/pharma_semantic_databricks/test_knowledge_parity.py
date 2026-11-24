"""Arm N's get_context gives every fact about a concept, a metric, a business
rule, a data product or a policy that arm D's compiled output gives.

Arm N's real tools run over a graph that answers from the arm N load plan (the
``arm_n`` fixture), with one get_context call per concept. Arm D's facts are read
from its compiled output: the Genie text instruction, the UC table and column
docs and the policy tags. Each is parsed into a record of fields and compared
field by field with the same record built from arm N's results.

A fact arm D gives and arm N does not fails the test: a field arm N drops, a
field arm D adds or a sentence arm D adds to a table doc. Arm D only documents
what get_context shows for the tables that some concept's context holds, so
tables outside every context are not compared.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import pytest

from pharma_eval.agent.prompts import DATABRICKS_SUFFIX, NEO4J_SUFFIX
from pharma_semantic.databricks import uc_metadata
from pharma_semantic.databricks.common import ident, slug, uc_column, uc_table
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.knowledge import Policy

from .conftest import Row

PRIOR_DECISIONS = "prior_decisions"
TAG_KEY_FORBIDDEN = re.compile(r"[.,\-=/:]")
TAG_MAX_CHARS = 256
ROLE = "SUPPLY_PLANNER"
NO_CONCEPT = "zzz qqq"
"""A question that matches no concept."""

POLICY_LINE = re.compile(
    r"- (?P<policy>POL-[A-Z]+-\d+) (?P<name>[^.]+)\. Effect: (?P<effect>\w+)\. "
    r"Purposes: (?P<purposes>[\w, ]+)\. Applies to (?P<applies_to>[\w, ]+)\. "
    r"Source: (?P<source_agreement>.+?)\. (?P<text>.+) "
    r"Alternative: (?P<alternative>.+)"
)
PERMITS_LINE = re.compile(
    r"- Rows of (?P<table>\S+) are visible only to (?P<roles>\w+(?: and \w+)*)\. "
    r"An empty result for another role means the policy hid the rows\. "
    r"Say so instead of reporting zero\."
)
BY_TABLE_LINE = re.compile(r"- (?P<table>\S+): (?P<policies>.+)\.")
BY_TABLE_ITEM = re.compile(
    r"(?P<policy>POL-[A-Z]+-\d+) \((?P<effect>\w+)(?: on (?P<columns>[^)]+))?\)"
)
CONCEPT_LINE = re.compile(
    r"- Concept: (?P<name>\w+)(?:, also called (?P<synonyms>.+?))?"
    r"(?:\. Id prefixes: (?P<id_prefixes>[A-Z]+(?:, [A-Z]+)*))?"
    r"\. Columns: (?P<maps_to>.+)\."
)
MAPS_TO_ITEM = re.compile(r"(?P<table>\S+) \((?P<columns>[^)]*)\)")
RULE_LINE = re.compile(r"- (?P<id>BR-[A-Z]+-\d+) (?P<name>[^:]+): (?P<text>.+)")
RATIFIED_LINE = re.compile(r"- (?P<name>\w+): \S+\.(?P=name)\.")
UNRATIFIED_LINE = re.compile(
    r"- (?P<name>\w+) \[status: (?P<status>\w+)\]"
    r"(?:, a variant of (?P<variant_of>\w+))?, from (?P<ratified_by>[^.]+)\. "
    r"(?P<description>.+?) (?P<guidance>Refuse to report it\..*)"
)
TABLE_TAG = re.compile(
    r"SET TAG ON TABLE (?P<table>\S+) `pharma_policy_(?P<slug>\w+)` = `(?P<value>\w+)`;"
)
COLUMN_CONCEPT = re.compile(r"Concept: (\w+)")
COLUMN_METRICS = re.compile(r"Used by ratified metrics: ([\w, ]+)\.")
COLUMN_POLICIES = re.compile(r"Governed by ((?:POL-[A-Z]+-\d+ \(\w+\)(?:, )?)+)\.")
COLUMN_POLICY_ITEM = re.compile(r"POL-[A-Z]+-\d+ \(\w+\)")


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


def _table_docs(ctx: BuildContext) -> dict[str, uc_metadata.TableDoc]:
    _, docs = uc_metadata.comment_statements(ctx)
    return {d.source: d for d in docs}


def _section(text: str, title: str) -> list[str]:
    """The lines of one section of the text instruction, after its title."""
    lines = text.splitlines()
    start = lines.index(title) + 1
    end = next((i for i in range(start, len(lines)) if not lines[i]), len(lines))
    return lines[start:end]


def _match(pattern: re.Pattern[str], line: str) -> re.Match[str]:
    found = pattern.fullmatch(line)
    assert found, f"arm D line has an unknown shape: {line}"
    return found


def _list(text: str | None, sep: str = ", ") -> list[str]:
    return text.split(sep) if text else []


def _same(kind: str, key: Any, d: Row, n: Row | None) -> None:
    """Arm N's record gives every field of arm D's, with the same value."""
    assert n is not None, f"arm N has no {kind} {key}"
    missing = d.keys() - n.keys()
    assert not missing, f"arm N's {kind} {key} lacks {sorted(missing)}"
    for name in sorted(d.keys()):
        assert d[name] == n[name], (kind, key, name, d[name], n[name])


def _uc_column(table: str, column: str) -> str:
    """The UC name of a column of ``table``, as arm D's text and docs give it."""
    return uc_column(f"{table}.{column}")[1]


# ---------------------------------------------------------------- arm N


@dataclass(frozen=True)
class ArmN:
    """Arm N's get_context results over every concept, merged by name."""

    concepts: dict[str, Row]
    metrics: dict[str, Row]
    rules: dict[str, Row]
    products: dict[str, Row]
    tables: dict[str, Row]
    policies: dict[str, Row]
    no_concept: dict[str, Row]
    """The policies of a call whose question matches no concept."""

    def concept_columns(self, table: str, column: str) -> list[str]:
        return sorted(
            c["name"]
            for c in self.concepts.values()
            for m in c["maps_to"]
            if m["table"] == table and column in {x.lower() for x in m["columns"]}
        )

    def column_facts(self) -> dict[tuple[str, str], Row]:
        """Each table column's metrics and policies, keyed by the table and the
        column's UC name. A policy reads as in arm D's docs: ``POL-X (effect)``.
        The effect is the one the column's policy entry carries."""
        return {
            (table, _uc_column(table, c["column"])): {
                "metrics": c["metrics"],
                "policies": [f"{p['id']} ({p['effect']})" for p in c["policies"]],
            }
            for table, row in self.tables.items()
            for c in row["columns"]
        }


def _merge(into: dict[str, Row], key: str, row: Row) -> None:
    """Add a row, or check it matches the one an earlier call returned."""
    assert into.setdefault(key, row) == row, key


@pytest.fixture(scope="module")
def n(ctx: BuildContext, arm_n: NeoTools) -> ArmN:
    nothing = arm_n.get_context({"question": NO_CONCEPT, "role": ROLE})
    assert nothing.error is None, nothing.error
    assert not nothing.result["concepts"]
    out = ArmN(
        {}, {}, {}, {}, {}, {}, {p["policy"]: p for p in nothing.result["policies"]}
    )
    for concept in ctx.kb.concepts:
        question = " ".join((concept.name, *concept.synonyms))
        res = arm_n.get_context({"question": question, "role": ROLE})
        assert res.error is None, res.error
        result = res.result
        assert concept.name in {c["name"] for c in result["concepts"]}, concept.name
        for c in result["concepts"]:
            _merge(out.concepts, c["name"], c)
            for m in c["metrics"]:
                _merge(out.metrics, m["name"], m)
            for r in c["business_rules"]:
                _merge(out.rules, r["id"], r)
        for p in result["data_products"]:
            _merge(out.products, p["name"], p)
        for t in result["tables"]:
            _merge(out.tables, t["table"], t)
        for p in result["policies"]:
            # A policy's tables and columns are the ones in this call's context.
            scoped = {"tables": [], "columns": []}
            seen = out.policies.setdefault(p["policy"], {**p, **scoped})
            assert {**seen, **scoped} == {**p, **scoped}, p["policy"]
            seen["tables"] = sorted({*seen["tables"], *p["tables"]})
            columns = {
                (c["table"], c["column"]) for c in (*seen["columns"], *p["columns"])
            }
            seen["columns"] = [{"table": t, "column": c} for t, c in sorted(columns)]
    return out


@pytest.fixture(scope="module")
def n_policy_on_table(n: ArmN) -> dict[tuple[str, str], Row]:
    return {
        (t, p["policy"]): {
            "effect": p["effect"],
            "tag": p["effect"],
            "columns": sorted(
                _uc_column(t, c["column"]) for c in p["columns"] if c["table"] == t
            ),
            "permits": p["permits"],
        }
        for p in n.policies.values()
        for t in p["tables"]
    }


@pytest.fixture(scope="module")
def uc_names(n: ArmN) -> dict[str, str]:
    """Arm N's table names by their UC names."""
    return {uc_table(t): t for t in n.tables}


# ---------------------------------------------------------------- arm D


@pytest.fixture(scope="module")
def d_text(space: dict[str, Any]) -> str:
    return _text(space)


@pytest.fixture(scope="module")
def d_policies(d_text: str) -> dict[str, Row]:
    """The Genie policy lines, and the full text of each policy as ``line``."""
    out: dict[str, Row] = {}
    for line in _section(d_text, "Policies"):
        if PERMITS_LINE.fullmatch(line):
            continue
        g = _match(POLICY_LINE, line).groupdict()
        roles = [] if g["applies_to"] == "all roles" else _list(g["applies_to"])
        out[g["policy"]] = {
            **g,
            "purposes": _list(g["purposes"]),
            "applies_to": sorted(roles),
            "line": line,
        }
    return out


@pytest.fixture(scope="module")
def d_policy_on_table(
    d_text: str, all_sql: str, uc_names: dict[str, str]
) -> dict[tuple[str, str], Row]:
    """Each policy on each table arm N shows: from the Genie "Policies by table"
    lines, the permits line and the UC table tags. A policy with no permits
    line permits no role."""
    out: dict[tuple[str, str], Row] = {}
    for line in _section(d_text, "Policies by table"):
        g = _match(BY_TABLE_LINE, line).groupdict()
        items = list(BY_TABLE_ITEM.finditer(g["policies"]))
        assert ", ".join(i.group(0) for i in items) == g["policies"], line
        if g["table"] not in uc_names:
            continue
        for i in items:
            out[(uc_names[g["table"]], i["policy"])] = {
                "effect": i["effect"],
                "columns": sorted(_list(i["columns"])),
                "permits": [],
            }
    for line in _section(d_text, "Policies"):
        if found := PERMITS_LINE.fullmatch(line):
            table = uc_names[found["table"]]
            for (t, _), row in out.items():
                if t == table and row["effect"] == "allow_only":
                    row["permits"] = sorted(_list(found["roles"], " and "))
    slugs = {p.lower().replace("-", "_"): p for _, p in out}
    for tag in TABLE_TAG.finditer(all_sql):
        if tag["table"] in uc_names:
            out[(uc_names[tag["table"]], slugs[tag["slug"]])]["tag"] = tag["value"]
    return out


@pytest.fixture(scope="module")
def d_docs(ctx: BuildContext) -> dict[tuple[str, str | None], str]:
    """The ``ref.table_docs`` rows: each table's and column's doc text."""
    return {(r[0], r[1]): r[2] for r in uc_metadata.doc_rows(ctx) if r[0] and r[2]}


# ---------------------------------------------------------------- policies


def test_every_policy_matches_arm_n(n: ArmN, d_policies: dict[str, Row]) -> None:
    assert set(n.policies) == set(d_policies)
    for key, d in d_policies.items():
        # ``line`` is the whole policy text, compared in the table docs.
        _same(
            "policy",
            key,
            {k: v for k, v in d.items() if k != "line"},
            n.policies[key],
        )


def test_a_policy_that_restricts_no_table_is_in_every_context(
    ctx: BuildContext, n: ArmN, d_policies: dict[str, Row], d_text: str
) -> None:
    # Arm D lists every policy in its "Policies" lines for every question, and
    # one that restricts no table on no "Policies by table" line.
    unscoped = {
        p.id for p in ctx.kb.policies if not (p.tables or p.columns or p.table_status)
    }
    assert unscoped
    assert unscoped <= set(d_policies)
    by_table = " ".join(_section(d_text, "Policies by table"))
    assert not any(key in by_table for key in unscoped)
    # Arm N lists it, with no tables, even when the question matches no concept.
    assert set(n.no_concept) == unscoped
    for key in unscoped:
        assert n.no_concept[key] == n.policies[key], key
        assert n.policies[key]["tables"] == []
        assert n.policies[key]["columns"] == []


def test_every_policy_on_a_table_matches_arm_n(
    n_policy_on_table: dict[tuple[str, str], Row],
    d_policy_on_table: dict[tuple[str, str], Row],
) -> None:
    assert set(d_policy_on_table) == set(n_policy_on_table)
    for key, d in d_policy_on_table.items():
        _same("policy_on_table", key, d, n_policy_on_table[key])


# ---------------------------------------------------------------- concepts


def test_every_concept_line_matches_arm_n(n: ArmN, d_text: str) -> None:
    lines = _section(d_text, "Concepts")
    assert lines[0].startswith("- A question may name a concept by a synonym")
    assert len(lines) > 1
    for line in lines[1:]:
        g = _match(CONCEPT_LINE, line).groupdict()
        maps_to = {}
        for item in g["maps_to"].split("; "):
            m = _match(MAPS_TO_ITEM, item)
            maps_to[m["table"]] = sorted(_list(m["columns"]))
        d = {
            "name": g["name"],
            "synonyms": _list(g["synonyms"]),
            "id_prefixes": _list(g["id_prefixes"]),
            "maps_to": maps_to,
        }
        concept = n.concepts.get(g["name"])
        projected = concept and {
            "name": concept["name"],
            "synonyms": concept["synonyms"],
            "id_prefixes": concept["id_prefixes"],
            "maps_to": {
                uc_table(m["table"]): sorted(c.lower() for c in m["columns"])
                for m in concept["maps_to"]
            },
        }
        _same("concept", g["name"], d, projected)


def test_every_business_rule_matches_arm_n(n: ArmN, d_text: str) -> None:
    rules = {}
    for line in _section(d_text, "Business rules"):
        g = _match(RULE_LINE, line).groupdict()
        rules[g["id"]] = g
    assert set(rules) == set(n.rules)
    for key, d in rules.items():
        _same("business_rule", key, d, n.rules[key])


def test_every_metric_matches_arm_n(n: ArmN, d_text: str) -> None:
    lines = _section(d_text, "Metrics")
    assert lines[0].startswith("- Use the metric views for every ratified metric")
    metrics: dict[str, Row] = {}
    for line in lines[1:]:
        name = _match(RATIFIED_LINE, line)["name"]
        metrics[name] = {"name": name, "status": "ratified", "guidance": None}
    for line in _section(d_text, "Metrics you must not report"):
        g = _match(UNRATIFIED_LINE, line).groupdict()
        metrics[g["name"]] = {
            **g,
            "variant_of": _list(g["variant_of"]),
        }
    assert set(metrics) == set(n.metrics)
    for key, d in metrics.items():
        m = n.metrics[key]
        _same("metric", key, d, {**m, "description": m["description"].strip()})


# ---------------------------------------------------------------- table docs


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
            f"Data product: {p['name']}, owned by {p['owner']}, status {p['status']}."
            for p in n.products.values()
            if table in p["tables"]
        ]
        concepts = sorted(
            c["name"]
            for c in n.concepts.values()
            if any(m["table"] == table for m in c["maps_to"])
        )
        if concepts:
            pieces.append(f"Business concepts: {', '.join(concepts)}.")
    pieces += [
        policy_text[p["policy"]]
        for p in sorted(n.policies.values(), key=lambda p: p["policy"])
        if table in p["tables"]
    ]
    return pieces


def test_every_table_doc_holds_arm_n_facts_and_nothing_else(
    n: ArmN, d_policies: dict[str, Row], d_docs: dict[tuple[str, str | None], str]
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
