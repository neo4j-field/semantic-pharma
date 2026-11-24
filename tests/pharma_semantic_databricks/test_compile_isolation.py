"""Verify compiled Databricks targets and their isolation."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.common import (
    CompileError,
)
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext
from pharma_settings.resources import ResourceNames

from .conftest import (
    RFC_1034_LABEL,
    compiled_files,
)

REPO = Path(__file__).resolve().parents[2]
DEV_QUESTIONS = REPO / "eval" / "questions" / "dev.yaml"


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

        first_compile = compiled_files(out)
        compile_all(ctx, out, DEV_QUESTIONS, resources=names)
        assert compiled_files(out) == first_compile


def test_unscoped_renamed_plan_requires_recompile(
    plan: dict[str, Any], tmp_path: Path
) -> None:
    path = tmp_path / "deploy_plan.json"
    path.write_text(json.dumps({**plan, "catalog_prerequisite": "benchmark_layer"}))
    with pytest.raises(
        CompileError, match="recompile to scope metadata to benchmark_layer"
    ):
        deploy.load_plan(path)


def test_catalog_rendering_preserves_governance_group_names(
    ctx: BuildContext, tmp_path: Path
) -> None:
    group = "pilot-pharma_demo-sales"
    names = ResourceNames.from_env(
        {
            "PHARMA_DBX_DATA_CATALOG": "pilot_data",
            "PHARMA_DBX_SEMANTIC_CATALOG": "pilot_layer",
            "PHARMA_DBX_FIELD_SALES_GROUP": group,
        }
    )
    compile_all(ctx, tmp_path, DEV_QUESTIONS, resources=names)

    plan = deploy.load_plan(tmp_path / "deploy_plan.json")
    [row_filter] = [
        step["sql"]
        for step in plan["steps"]
        if step["section"] == "governance" and "is_account_group_member" in step["sql"]
    ]
    assert row_filter.startswith("CREATE OR REPLACE FUNCTION pilot_layer.tools.")
    assert f"is_account_group_member('{group}')" in row_filter
    assert row_filter in (tmp_path / "sql/40_governance.sql").read_text()
