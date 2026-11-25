"""Deployment rejects mixed metadata targets before selecting or running steps."""

from __future__ import annotations

import io
import json
from copy import deepcopy
from pathlib import Path
from shutil import copytree
from typing import Any

import pytest

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.cli import main
from pharma_semantic.databricks.common import CompileError, scoped_metadata_id
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext, load_context
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR
from pharma_settings.resources import ResourceNames

from .conftest import DEV_QUESTIONS, FIXTURES

PILOT = "pilot_layer"


@pytest.fixture
def renamed_plan(ctx: BuildContext, tmp_path: Path) -> dict[str, Any]:
    compile_all(
        ctx,
        tmp_path,
        DEV_QUESTIONS,
        resources=ResourceNames(semantic_catalog=PILOT),
    )
    plan: dict[str, Any] = json.loads((tmp_path / "deploy_plan.json").read_text())
    return plan


def test_mixed_plan_fails_before_client_creation(
    renamed_plan: dict[str, Any],
    plan: dict[str, Any],
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "mixed.json"
    path.write_text(json.dumps({**renamed_plan, "steps": plan["steps"]}))
    monkeypatch.setenv("PHARMA_DBX_SEMANTIC_CATALOG", PILOT)
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "warehouse")

    def unexpected_client(profile: str | None) -> None:
        pytest.fail(f"Built a workspace client for a mixed plan: {profile!r}")

    monkeypatch.setattr(deploy, "workspace_client", unexpected_client)
    assert main(["deploy", "--plan", str(path), "--only", "build"]) == 2
    assert "outside metadata scope" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("section", "kind", "method", "field", "message"),
    [
        ("domains", "api", "POST", "domain_id", "Domain ID"),
        ("domains", "api", "POST", "tag_key", "Domain tag key"),
        ("domains", "api", "POST", "update_path", "Domain update path"),
        ("pages", "api", "POST", "name", "Page ID"),
        ("pages", "api", "POST", "domain", "Page Domain ID"),
        ("pages", "api", "POST", "update_path", "Page update path"),
        ("pages", "api", "PATCH", "path", "Page publish path"),
        ("tag_policies", "api", "POST", "tag_key", "governed tag key"),
        ("tag_policies", "api", "POST", "update_path", "governed tag update path"),
        ("domain_tags", "sql", None, "sql", "Domain tag key"),
        ("governance_abac", "api", "POST", "tag_key", "governed tag key"),
        ("governance_abac", "sql", None, "sql", "ABAC tag key"),
        ("governance_abac", "sql", None, "predicate", "ABAC tag key"),
    ],
)
def test_mixed_metadata_fails_before_any_step_runs(
    renamed_plan: dict[str, Any],
    plan: dict[str, Any],
    section: str,
    kind: str,
    method: str | None,
    field: str,
    message: str,
) -> None:
    def target(item: dict[str, Any]) -> bool:
        if (item["section"], item["kind"], item.get("method")) != (
            section,
            kind,
            method,
        ):
            return False
        if field == "domain":
            return bool(item["body"].get("domain"))
        if field == "predicate":
            return "has_tag_value(" in item["sql"]
        return True

    mixed = deepcopy(renamed_plan)
    step = next(item for item in mixed["steps"] if target(item))
    legacy = next(item for item in plan["steps"] if target(item))
    if field in {"domain_id", "tag_key", "name", "domain"}:
        step["body"][field] = legacy["body"][field]
    else:
        key = "sql" if field == "predicate" else field
        step[key] = legacy[key]

    client = deploy.DryRunClient(out=io.StringIO())
    with pytest.raises(CompileError, match=message):
        deploy.run(mixed, client, only="build")
    assert client.steps == []


def test_rejects_ids_scoped_to_another_renamed_catalog(
    renamed_plan: dict[str, Any],
) -> None:
    page = next(
        item
        for item in renamed_plan["steps"]
        if item["section"] == "pages" and item["method"] == "PATCH"
    )
    page["path"] = "/api/2.0/knowledge/" + scoped_metadata_id("account", "other_pilot")
    with pytest.raises(CompileError, match="Page publish path"):
        deploy.run(renamed_plan, deploy.DryRunClient(out=io.StringIO()))


@pytest.mark.parametrize("renamed", [False, True], ids=["default", "renamed"])
def test_accepts_valid_metadata_plan(
    renamed: bool,
    request: pytest.FixtureRequest,
    plan: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    compiled = request.getfixturevalue("renamed_plan") if renamed else plan
    path = tmp_path / "valid.json"
    path.write_text(json.dumps(compiled))
    monkeypatch.chdir(tmp_path)
    loaded = deploy.load_plan(path)
    client = deploy.DryRunClient(out=io.StringIO())
    assert deploy.run(loaded, client, governance="abac") > 0
    assert any(step["section"] == "domains" for step in client.steps)
    assert any(step["section"] == "pages" for step in client.steps)
    assert any(step["section"] == "governance_abac" for step in client.steps)


def test_rejects_mismatched_metadata_endpoints(
    renamed_plan: dict[str, Any],
) -> None:
    page = next(
        item
        for item in renamed_plan["steps"]
        if item["section"] == "pages" and item["method"] == "PATCH"
    )
    page.update(path="/api/2.0/knowledge/account", section="miscellaneous")
    with pytest.raises(CompileError, match="Page publish path"):
        deploy.run(renamed_plan, deploy.DryRunClient(out=io.StringIO()))


def test_rejects_conflicting_semantic_catalog_headers(
    renamed_plan: dict[str, Any],
) -> None:
    renamed_plan.pop("catalog_prerequisite")
    with pytest.raises(CompileError, match="catalog disagrees"):
        deploy.run(renamed_plan, deploy.DryRunClient(out=io.StringIO()))


def test_deploy_uses_custom_knowledge_for_truncated_scoped_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    knowledge = copytree(DEFAULT_KNOWLEDGE_DIR, tmp_path / "knowledge")
    domain = knowledge / "domain.yaml"
    logical_id = "account-hierarchy-" + "n" * 40
    domain.write_text(
        domain.read_text().replace("  - id: account\n", f"  - id: {logical_id}\n")
    )
    ctx = load_context(FIXTURES / "manifest.json", knowledge, FIXTURES)
    out = tmp_path / "compiled"
    compile_all(
        ctx, out, DEV_QUESTIONS, resources=ResourceNames(semantic_catalog=PILOT)
    )
    path = out / "deploy_plan.json"
    monkeypatch.setenv("PHARMA_DBX_SEMANTIC_CATALOG", PILOT)

    plan = deploy.load_plan(path, knowledge=knowledge)
    expected_path = f"/api/2.0/knowledge/{scoped_metadata_id(logical_id, PILOT)}"
    assert len(expected_path.rsplit("/", 1)[-1]) == 63
    assert any(step.get("path") == expected_path for step in plan["steps"])
    assert (
        main(
            [
                "deploy",
                "--plan",
                str(path),
                "--knowledge",
                str(knowledge),
                "--section",
                "pages",
                "--dry-run",
            ]
        )
        == 0
    )
