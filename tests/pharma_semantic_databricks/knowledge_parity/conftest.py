"""Extract comparable knowledge from arm N and arm D."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

import pytest

from pharma_semantic.databricks import uc_metadata
from pharma_semantic.databricks.common import uc_column, uc_table
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.knowledge import Policy

from ..conftest import Row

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
            scoped: Row = {"tables": [], "columns": []}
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
