"""Compare knowledge exposed in Genie instructions with arm N."""

from __future__ import annotations

import json
from typing import Any

from pharma_eval.agent.prompts import DATABRICKS_SUFFIX, NEO4J_SUFFIX
from pharma_semantic.databricks.common import uc_table
from pharma_semantic.databricks.context import BuildContext

from ..conftest import Row
from .conftest import (
    CONCEPT_LINE,
    MAPS_TO_ITEM,
    PRIOR_DECISIONS,
    RATIFIED_LINE,
    RULE_LINE,
    UNRATIFIED_LINE,
    ArmN,
    _list,
    _match,
    _same,
    _section,
    _text,
)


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
    assert set(n.no_concept) == unscoped | {
        p.id for p in ctx.kb.policies if p.table_status
    }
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
