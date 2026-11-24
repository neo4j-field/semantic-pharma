"""The compile covers the shared knowledge and is deterministic."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from pharma_semantic.databricks import deploy, genie
from pharma_semantic.databricks.common import (
    CERTIFIED,
    DEPRECATED,
    CompileError,
    uc_table,
)
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext
from pharma_settings.resources import ResourceNames

REPO = Path(__file__).resolve().parents[2]
DEV_QUESTIONS = REPO / "eval" / "questions" / "dev.yaml"
COMMITTED = REPO / "semantic" / "databricks"
RFC_1034_LABEL = re.compile(r"[a-z]([a-z0-9-]{0,61}[a-z0-9])?")


def _files(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in sorted(root.rglob("*"))
        if p.is_file() and p.name != "README.md"
    }


def test_compile_is_deterministic(
    ctx: BuildContext, compiled: Path, tmp_path: Path
) -> None:
    compile_all(ctx, tmp_path, DEV_QUESTIONS)
    assert _files(tmp_path) == _files(compiled)


def test_committed_artifacts_match_a_fresh_compile(compiled: Path) -> None:
    assert _files(COMMITTED) == _files(compiled)


def test_compile_targets_configured_resources(
    ctx: BuildContext, tmp_path: Path
) -> None:
    names = ResourceNames.from_env(
        {
            "PHARMA_DBX_DATA_CATALOG": "z_benchmark_data",
            "PHARMA_DBX_SEMANTIC_CATALOG": "benchmark_layer",
            "PHARMA_DBX_FOREIGN_CATALOG": "a_benchmark_foreign",
            "FABRIC_LAKEHOUSE_NAME": "BENCHMARK_SUPPLY",
            "PHARMA_GENIE_SPACE_TITLE": "Benchmark Genie",
            "PHARMA_DBX_FIELD_SALES_GROUP": "benchmark-sales",
        }
    )
    compile_all(ctx, tmp_path, DEV_QUESTIONS, resources=names)

    plan = json.loads((tmp_path / "deploy_plan.json").read_text())
    assert plan["catalog_prerequisite"] == names.semantic_catalog
    assert plan["resource_names"] == names.compiled_settings()
    sql = (tmp_path / "sql" / "40_governance.sql").read_text()
    assert names.data_catalog in sql
    assert names.semantic_catalog in sql
    assert "is_account_group_member('benchmark-sales')" in sql

    request = json.loads((tmp_path / "genie" / "space.json").read_text())
    assert request["title"] == names.genie_title
    space = json.loads((tmp_path / "genie" / "serialized_space.json").read_text())
    assert json.loads(request["serialized_space"]) == space
    tables = [t["identifier"] for t in space["data_sources"]["tables"]]
    assert tables == sorted(tables)
    assert {t.split(".")[0] for t in tables} == {
        names.data_catalog,
        names.foreign_catalog,
        names.semantic_catalog,
    }
    assert next(s["body"] for s in plan["steps"] if s["section"] == "genie") == request


def test_renamed_metadata_identities_and_references(
    ctx: BuildContext, compiled: Path, tmp_path: Path
) -> None:
    default_domains = json.loads((compiled / "knowledge/domains.json").read_text())
    default_pages = {
        page["display_name"]: page
        for page in json.loads((compiled / "knowledge/pages.json").read_text())
    }
    default_plan = json.loads((compiled / "deploy_plan.json").read_text())
    seen = {
        "domains": {domain["name"] for domain in default_domains},
        "pages": {page["name"] for page in default_pages.values()},
        "tags": {
            step["body"]["tag_key"]
            for step in default_plan["steps"]
            if step.get("path") == "/api/2.1/tag-policies"
        },
    }

    for suffix in ("east", "west"):
        names = ResourceNames.from_env(
            {
                "PHARMA_DBX_DATA_CATALOG": "benchmark_data",
                "PHARMA_DBX_SEMANTIC_CATALOG": f"_{'long_catalog_' * 5}{suffix}",
                "PHARMA_DBX_FOREIGN_CATALOG": "benchmark_foreign",
            }
        )
        out = tmp_path / suffix
        compile_all(ctx, out, DEV_QUESTIONS, resources=names)
        domains = json.loads((out / "knowledge/domains.json").read_text())
        pages = json.loads((out / "knowledge/pages.json").read_text())
        plan = deploy.load_plan(out / "deploy_plan.json")
        assert plan["metadata_scope"] == names.semantic_catalog
        steps = plan["steps"]
        tag_steps = {
            step["body"]["tag_key"]: step
            for step in steps
            if step.get("path") == "/api/2.1/tag-policies"
        }
        identities = {
            "domains": [domain["name"] for domain in domains],
            "pages": [page["name"] for page in pages],
            "tags": list(tag_steps),
        }
        for kind, ids in identities.items():
            assert len(ids) == len(set(ids))
            assert seen[kind].isdisjoint(ids), (suffix, kind)
            seen[kind].update(ids)
        assert all(
            RFC_1034_LABEL.fullmatch(name)
            for name in identities["domains"] + identities["pages"]
        )
        assert all(re.fullmatch(r"[a-z0-9_]{1,255}", key) for key in tag_steps)

        domain_calls = {
            step["body"]["domain_id"]: step
            for step in steps
            if step["section"] == "domains"
        }
        domain_sql = {step["sql"] for step in steps if step["section"] == "domain_tags"}
        assert set(domain_calls) == set(identities["domains"])
        assert domain_sql == {
            f"SET TAG ON TABLE {table} `{domain['tag_key']}`"
            for domain in domains
            for table in domain["tables"] + domain["metric_views"]
        }
        domain_sql_file = (out / "sql/80_domain_tags.sql").read_text()
        assert set(re.findall(r"^SET TAG ON TABLE .+;$", domain_sql_file, re.M)) == {
            f"{sql};" for sql in domain_sql
        }
        metadata = json.loads((out / "uc_metadata.json").read_text())["domains"]
        assert metadata == [
            {key: domain[key] for key in ("name", "tag_key", "tables", "metric_views")}
            for domain in domains
        ]
        for domain in domains:
            call = domain_calls[domain["name"]]
            assert call["update_path"] == f"/api/2.0/domains/{domain['name']}"
            assert call["body"]["tag_key"] == domain["tag_key"]
            assert tag_steps[domain["tag_key"]]["section"] == "tag_policies"
        for key, step in tag_steps.items():
            assert step["update_path"] == f"/api/2.1/tag-policies/{key}"

        by_title = {domain["display_name"]: domain["name"] for domain in domains}
        assert set(by_title) == {domain["display_name"] for domain in default_domains}
        expected_domains = {
            domain["name"]: by_title[domain["display_name"]]
            for domain in default_domains
        }
        page_steps = [step for step in steps if step["section"] == "pages"]
        assert len(page_steps) == 2 * len(pages)
        assert {p["display_name"] for p in pages} == set(default_pages)
        for page, create, publish in zip(
            pages, page_steps[::2], page_steps[1::2], strict=True
        ):
            domain = default_pages[page["display_name"]]["domain"]
            assert page["domain"] == (expected_domains[domain] if domain else None)
            path = f"/api/2.0/knowledge/{page['name']}"
            assert create["method"] == "POST"
            assert create["body"] == page
            assert create["update_path"] == path
            assert publish["method"] == "PATCH"
            assert publish["path"] == path
            assert publish["body"] == {"state": "PUBLISHED"}

        [abac_key] = [
            key
            for key, step in tag_steps.items()
            if step["section"] == "governance_abac"
        ]
        abac_sql = "\n".join(
            step["sql"]
            for step in steps
            if step["section"] == "governance_abac" and step["kind"] == "sql"
        )
        assert set(re.findall(r"^SET TAG ON \w+ \S+ `(\w+)`", abac_sql, re.M)) == {
            abac_key
        }
        assert set(re.findall(r"has_tag_value\('([^']+)'", abac_sql)) == {abac_key}
        assert f"`{abac_key}`" in (out / "sql/41_governance_abac.sql").read_text()

        first_compile = _files(out)
        compile_all(ctx, out, DEV_QUESTIONS, resources=names)
        assert _files(out) == first_compile


def test_unscoped_renamed_plan_requires_recompile(
    plan: dict[str, Any], tmp_path: Path
) -> None:
    path = tmp_path / "deploy_plan.json"
    path.write_text(json.dumps({**plan, "catalog_prerequisite": "benchmark_layer"}))
    with pytest.raises(
        CompileError, match="recompile to scope metadata to benchmark_layer"
    ):
        deploy.load_plan(path)


def test_every_metric_link_has_a_metric_view(ctx: BuildContext, compiled: Path) -> None:
    for link in ctx.kb.metric_links:
        path = compiled / "metric_views" / f"{link.name}.yaml"
        assert path.exists(), link.name
        definition = yaml.safe_load(path.read_text())
        assert definition["version"] == "1.1"
        assert definition["measures"][0]["name"] == link.name


def test_only_ratified_metric_views_are_in_the_space(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    in_space = {m["identifier"] for m in space["data_sources"]["metric_views"]}
    for link in ctx.kb.metric_links:
        fq = f"pharma_semantic.metrics.{link.name}"
        assert (fq in in_space) == (link.status == "ratified"), link.name


def test_every_policy_is_loaded_and_instructed(
    ctx: BuildContext, all_sql: str, space: dict[str, Any]
) -> None:
    text = "".join(space["instructions"]["text_instructions"][0]["content"])
    for policy in ctx.kb.policies:
        assert f"'{policy.id}'" in all_sql, policy.id
        assert policy.id in text, policy.id


def test_policy_implementation_notes_reach_no_arm(
    ctx: BuildContext, compiled: Path, space: dict[str, Any]
) -> None:
    notes = [p.implementation_note for p in ctx.kb.policies if p.implementation_note]
    assert notes
    files = {name: data.decode() for name, data in _files(compiled).items()}
    for note in notes:
        for name, data in files.items():
            assert note not in data, name
    # Every line of policy text the arm reads names no semantic-layer object.
    text = "".join(space["instructions"]["text_instructions"][0]["content"])
    policy_lines = [
        line
        for line in text.splitlines()
        if any(line.startswith(f"- {p.id} ") for p in ctx.kb.policies)
    ]
    assert len(policy_lines) == len(ctx.kb.policies)
    for line in policy_lines:
        assert "pharma_semantic" not in line, line
    rows = [
        line
        for line in (compiled / "sql" / "50_reference_load.sql")
        .read_text()
        .splitlines()
        if line.startswith("  ('POL-")
    ]
    assert len(rows) == len(ctx.kb.policies)
    for row in rows:
        assert "pharma_semantic" not in row, row


def test_every_business_rule_is_in_the_instruction(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    text = "".join(space["instructions"]["text_instructions"][0]["content"])
    for rule in ctx.kb.business_rules:
        assert rule.id in text, rule.id


def test_every_join_path_is_on_a_page(ctx: BuildContext, compiled: Path) -> None:
    pages = json.loads((compiled / "knowledge" / "pages.json").read_text())
    bodies = "\n".join(p["body"] for p in pages)
    for path in ctx.kb.join_paths:
        assert path.name in bodies, path.name


def test_every_concept_has_a_page(ctx: BuildContext, compiled: Path) -> None:
    pages = json.loads((compiled / "knowledge" / "pages.json").read_text())
    assert {p["display_name"] for p in pages} == {c.name for c in ctx.kb.concepts}


def test_domain_ids_and_page_names_are_rfc_1034_labels(
    ctx: BuildContext, compiled: Path
) -> None:
    plan = json.loads((compiled / "deploy_plan.json").read_text())
    steps = plan["steps"]
    domain_ids = [s["body"]["domain_id"] for s in steps if s["section"] == "domains"]
    page_names = [
        s["body"]["name"]
        for s in steps
        if s["section"] == "pages" and s["method"] == "POST"
    ]
    assert sorted(domain_ids) == sorted(p.id for p in ctx.kb.data_products)
    assert sorted(page_names) == sorted(c.id for c in ctx.kb.concepts)
    for name in domain_ids + page_names:
        assert RFC_1034_LABEL.fullmatch(name), name


def test_every_reference_set_is_loaded_or_served(
    ctx: BuildContext, all_sql: str
) -> None:
    for spec in ctx.kb.imported_sets:
        assert f".{spec.name} (" in all_sql, spec.name
        assert f"'{spec.name}'" in all_sql, spec.name
    for ws in ctx.kb.warehouse_sets:
        assert f"'{ws.name}'" in all_sql, ws.name


def test_table_status_drives_certification(ctx: BuildContext, compiled: Path) -> None:
    uc = json.loads((compiled / "uc_metadata.json").read_text())
    cert = uc["certification"]
    for status in ctx.kb.table_status:
        assert cert[uc_table(status.table)] == DEPRECATED, status.table
    assert CERTIFIED in cert.values()


def test_deprecated_tables_stay_out_of_the_space(
    ctx: BuildContext, space: dict[str, Any]
) -> None:
    in_space = {t["identifier"] for t in space["data_sources"]["tables"]}
    for status in ctx.kb.table_status:
        assert uc_table(status.table) not in in_space, status.table


def test_genie_limits_hold(report: dict[str, Any]) -> None:
    g = report["genie"]
    for key, limit in g["limits"].items():
        assert g["counts"][key] <= limit, key


def test_example_sql_comes_only_from_the_dev_set(space: dict[str, Any]) -> None:
    dev = yaml.safe_load(DEV_QUESTIONS.read_text())["questions"]
    dev_questions = {q["question"] for q in dev}
    examples = space["instructions"]["example_question_sqls"]
    assert examples
    for example in examples:
        assert example["question"][0] in dev_questions


def test_dev08_has_no_example(report: dict[str, Any]) -> None:
    assert report["genie"]["dev_questions_without_example"] == ["DEV08"]


def test_space_lists_are_sorted_by_id(space: dict[str, Any]) -> None:
    instructions = space["instructions"]
    for key in ("example_question_sqls", "sql_functions", "join_specs"):
        ids = [item["id"] for item in instructions[key]]
        assert ids == sorted(ids), key
    tables = [t["identifier"] for t in space["data_sources"]["tables"]]
    assert tables == sorted(tables)


def test_the_permitted_rows_line_follows_the_allow_only_permits(
    ctx: BuildContext,
) -> None:
    allow_only = [p for p in ctx.kb.policies if p.effect == "allow_only"]
    assert allow_only
    permits = ("SUPPLY_PLANNER", "MARKET_ACCESS")
    policies = tuple(
        replace(p, permits_roles=permits) if p in allow_only else p
        for p in ctx.kb.policies
    )
    lines = genie._permitted_rows(replace(ctx, kb=replace(ctx.kb, policies=policies)))
    tables = [uc_table(t) for p in allow_only for t in p.tables]
    assert lines == [
        f"- Rows of {t} are visible only to SUPPLY_PLANNER and MARKET_ACCESS. An "
        "empty result for another role means the policy hid the rows. Say so "
        "instead of reporting zero."
        for t in tables
    ]


def test_unknown_dev_example_is_an_error(ctx: BuildContext) -> None:
    with pytest.raises(CompileError):
        genie.build_space(ctx, [], [], [], [], [{"id": "DEV01", "question": "q"}])


def test_too_many_snippets_fail_the_compile_and_name_the_biggest(
    ctx: BuildContext,
    report: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    count = report["genie"]["counts"]["knowledge_snippets"]
    monkeypatch.setattr(genie, "MAX_SNIPPETS", count - 1)
    with pytest.raises(CompileError) as raised:
        compile_all(ctx, tmp_path, DEV_QUESTIONS)
    message = str(raised.value)
    assert f"{count} knowledge store snippets" in message
    assert f"the limit of {count - 1}" in message
    assert "biggest contributors: data sources (" in message
    assert "column configs of " in message
    assert not (tmp_path / "genie" / "serialized_space.json").exists()


V1_FIELDS = frozenset({"get_example_values", "build_value_dictionary"})
"""Column config fields that a version 2 export rejects."""

TEXT_LISTS = frozenset(
    {
        "comment",
        "content",
        "description",
        "instruction",
        "question",
        "sql",
        "synonyms",
        "usage_guidance",
    }
)
"""Fields that hold a list of strings."""

_COLUMN_CONFIG = {
    "column_name": str,
    "description": list,
    "synonyms": list,
    "enable_format_assistance": bool,
    "enable_entity_matching": bool,
    "exclude": bool,
}
_DATA_SOURCE = {"identifier": str, "description": list, "column_configs": list}
_SNIPPET = {
    "id": str,
    "alias": str,
    "sql": list,
    "display_name": str,
    "synonyms": list,
    "instruction": list,
}
V2_FIELDS: dict[str, dict[str, type]] = {
    "": {
        "version": int,
        "config": dict,
        "data_sources": dict,
        "instructions": dict,
        "benchmarks": dict,
    },
    "config": {"sample_questions": list},
    "config.sample_questions[]": {"id": str, "question": list},
    "data_sources": {"tables": list, "metric_views": list},
    "data_sources.tables[]": _DATA_SOURCE,
    "data_sources.metric_views[]": _DATA_SOURCE,
    "data_sources.tables[].column_configs[]": _COLUMN_CONFIG,
    "data_sources.metric_views[].column_configs[]": _COLUMN_CONFIG,
    "instructions": {
        "text_instructions": list,
        "example_question_sqls": list,
        "sql_functions": list,
        "join_specs": list,
        "sql_snippets": dict,
    },
    "instructions.text_instructions[]": {"id": str, "content": list},
    "instructions.example_question_sqls[]": {
        "id": str,
        "question": list,
        "sql": list,
        "usage_guidance": list,
    },
    "instructions.sql_functions[]": {"id": str, "identifier": str},
    "instructions.join_specs[]": {
        "id": str,
        "left": dict,
        "right": dict,
        "sql": list,
        "comment": list,
        "instruction": list,
    },
    "instructions.join_specs[].left": {"identifier": str, "alias": str},
    "instructions.join_specs[].right": {"identifier": str, "alias": str},
    "instructions.sql_snippets": {
        "filters": list,
        "expressions": list,
        "measures": list,
    },
    "instructions.sql_snippets.filters[]": _SNIPPET,
    "instructions.sql_snippets.expressions[]": _SNIPPET,
    "instructions.sql_snippets.measures[]": _SNIPPET,
    "benchmarks": {"questions": list},
    "benchmarks.questions[]": {"id": str, "question": list, "answer": list},
    "benchmarks.questions[].answer[]": {"format": str, "content": list},
}
"""Every object in a version 2 serialized_space, its fields and their JSON types.

From "Understanding the serialized_space field" and "Validation rules for
serialized_space" at https://docs.databricks.com/aws/en/genie-agents/conversation-api.
"""


def _objects(node: Any, path: str = "") -> list[tuple[str, dict[str, Any]]]:
    """Every JSON object in ``node`` with its path, lists marked with ``[]``."""
    out: list[tuple[str, dict[str, Any]]] = []
    if isinstance(node, dict):
        out.append((path, node))
        for key, value in node.items():
            out += _objects(value, f"{path}.{key}" if path else key)
    elif isinstance(node, list):
        for value in node:
            out += _objects(value, f"{path}[]")
    return out


def test_space_uses_no_version_1_field(space: dict[str, Any]) -> None:
    assert space["version"] == genie.SPACE_VERSION == 2
    used = {key for _, obj in _objects(space) for key in obj}
    assert not used & V1_FIELDS
    configs = [c for t in space["data_sources"]["tables"] for c in t["column_configs"]]
    flagged = [c for c in configs if "enable_format_assistance" in c]
    assert flagged
    for config in configs:
        assert "description" in config or config in flagged
    for config in flagged:
        assert config["enable_format_assistance"] is True
        assert config["enable_entity_matching"] is True


def test_space_fields_follow_the_version_2_format(space: dict[str, Any]) -> None:
    for path, obj in _objects(space):
        assert path in V2_FIELDS, path
        allowed = V2_FIELDS[path]
        for key, value in obj.items():
            assert key in allowed, f"{path}.{key}"
            assert isinstance(value, allowed[key]), f"{path}.{key}"
            if key in TEXT_LISTS:
                assert all(isinstance(v, str) for v in value), f"{path}.{key}"


def test_space_ids_are_32_lowercase_hex(space: dict[str, Any]) -> None:
    for path, obj in _objects(space):
        if "id" in obj:
            assert re.fullmatch(r"[0-9a-f]{32}", obj["id"]), path


def test_column_configs_are_sorted_and_unique(space: dict[str, Any]) -> None:
    seen: set[tuple[str, str]] = set()
    for kind in ("tables", "metric_views"):
        for source in space["data_sources"][kind]:
            names = [c["column_name"] for c in source["column_configs"]]
            assert names == sorted(names), source["identifier"]
            for name in names:
                assert (source["identifier"], name) not in seen
                seen.add((source["identifier"], name))


def test_generated_text_has_no_em_dash(compiled: Path) -> None:
    for path in compiled.rglob("*"):
        if path.is_file():
            assert "—" not in path.read_text(), path.name
