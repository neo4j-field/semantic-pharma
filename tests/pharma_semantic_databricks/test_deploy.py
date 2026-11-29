"""The dry run deploy: idempotent steps, phases and variables."""

from __future__ import annotations

import io
import json
import re
import secrets
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.cli import main
from pharma_semantic.databricks.common import CompileError, slug
from pharma_semantic.databricks.compile import METADATA_SECTIONS, build_plan
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.governance import ABAC_TAG_KEY, controls
from pharma_semantic.databricks.pages import DOMAIN_TAG_PREFIX, TAG_POLICY_PATH

from .conftest import DEV_QUESTIONS, FIXTURES


def _dry_run(plan: dict[str, Any], **kwargs: Any) -> deploy.DryRunClient:
    client = deploy.DryRunClient(out=io.StringIO())
    deploy.run(plan, client, **kwargs)
    return client


def _sql(client: deploy.DryRunClient) -> list[str]:
    return [s["sql"] for s in client.steps if s["kind"] == "sql"]


def test_metadata_runs_after_build_on_every_deploy(plan: dict[str, Any]) -> None:
    phases = [s["phase"] for _, s in deploy.select_steps(plan)]
    assert phases.index("metadata") > max(
        i for i, p in enumerate(phases) if p == "build"
    )
    sections = {s["section"] for s in plan["steps"] if s["phase"] == "metadata"}
    assert sections == set(METADATA_SECTIONS)


def test_only_metadata_reapplies_comments_and_tags(plan: dict[str, Any]) -> None:
    client = _dry_run(plan, only="metadata")
    sql = _sql(client)
    api = [s for s in client.steps if s["kind"] == "api"]
    assert api
    assert all(s["path"] == TAG_POLICY_PATH for s in api)
    assert any(s.startswith("COMMENT ON TABLE") for s in sql)
    assert any(s.startswith("COMMENT ON COLUMN") for s in sql)
    assert any("system.certification_status" in s for s in sql)
    assert not any(s.startswith("CREATE OR REPLACE TABLE") for s in sql)


def test_constraints_are_dropped_before_they_are_added(plan: dict[str, Any]) -> None:
    sql = _sql(_dry_run(plan, only="metadata"))
    drops = [i for i, s in enumerate(sql) if "DROP CONSTRAINT IF EXISTS" in s]
    adds = [i for i, s in enumerate(sql) if "ADD CONSTRAINT" in s]
    assert drops and adds
    assert max(drops) < min(adds)
    dropped = {
        s.split("DROP CONSTRAINT IF EXISTS ")[1].split()[0]
        for s in sql
        if "DROP CONSTRAINT" in s
    }
    added = {
        s.split("ADD CONSTRAINT ")[1].split()[0] for s in sql if "ADD CONSTRAINT" in s
    }
    assert added <= dropped


def test_masks_and_row_filters_are_dropped_before_they_are_set(
    plan: dict[str, Any],
) -> None:
    sql = _sql(_dry_run(plan, only="metadata"))
    for drop, add in (("DROP MASK", "SET MASK"), ("DROP ROW FILTER", "SET ROW FILTER")):
        sets = [i for i, s in enumerate(sql) if add in s]
        assert sets, add
        for i in sets:
            assert drop in sql[i - 1]


def test_every_sql_step_is_safe_to_repeat(plan: dict[str, Any]) -> None:
    safe = (
        "CREATE SCHEMA IF NOT EXISTS",
        "CREATE OR REPLACE",
        "COMMENT ON",
        "SET TAG",
        "INSERT INTO",
        "ALTER TABLE",
    )
    for governance in deploy.GOVERNANCE_CHOICES:
        for sql in _sql(_dry_run(plan, governance=governance)):
            assert sql.startswith(safe), sql[:80]


def test_inserts_follow_a_replace_of_the_same_table(plan: dict[str, Any]) -> None:
    sql = _sql(_dry_run(plan, only="build"))
    replaced: set[str] = set()
    for s in sql:
        if s.startswith("CREATE OR REPLACE TABLE "):
            replaced.add(s.split()[4])
        if s.startswith("INSERT INTO "):
            assert s.split()[2] in replaced


def test_api_steps_are_upserts(plan: dict[str, Any]) -> None:
    client = _dry_run(plan)
    creates = [s for s in client.steps if s["kind"] == "api" and s["method"] == "POST"]
    assert creates
    for step in creates:
        assert step["update_method"] == "PATCH"
        assert step["update_path"]


def test_dry_run_prints_the_tag_policies_before_the_domains(
    plan: dict[str, Any],
) -> None:
    client = _dry_run(plan)
    printed = client.out.getvalue().splitlines()  # type: ignore[attr-defined]
    tags = [i for i, line in enumerate(printed) if line.startswith("# [tag_policies]")]
    domains = [i for i, line in enumerate(printed) if line.startswith("# [domains]")]
    assert len(tags) == len(domains) == 7
    assert max(tags) < min(domains)
    first = next(s for s in client.steps if s["section"] == "tag_policies")
    assert printed[tags[0]] == (
        "# [tag_policies] POST /api/2.1/tag-policies (PATCH "
        f"/api/2.1/tag-policies/{first['body']['tag_key']} when it exists)"
    )


_SET_TAG_KEY = re.compile(r"^SET TAG ON (?:TABLE|VIEW|COLUMN) \S+ `([\w.]+)`")
_UNGOVERNED_PREFIXES = ("system.", "pharma_policy_")
"""Keys a ``SET TAG`` may use without a tag policy step: system tags and the
per-policy tags of 50_policy_tags.sql."""


@pytest.mark.parametrize("governance", deploy.GOVERNANCE_CHOICES)
@pytest.mark.parametrize("only", [None, "metadata"])
def test_every_governed_tag_exists_before_a_set_tag_uses_it(
    plan: dict[str, Any], governance: str, only: str | None
) -> None:
    """A governed tag must exist before ``SET TAG`` uses its key, or a second
    workspace in the same account fails. This holds for a full deploy and for
    ``--only metadata``."""
    steps = [s for _, s in deploy.select_steps(plan, governance=governance, only=only)]
    created: dict[str, int] = {}
    used: dict[str, int] = {}
    for i, s in enumerate(steps):
        if s["kind"] == "api" and s["path"] == TAG_POLICY_PATH:
            created.setdefault(s["body"]["tag_key"], i)
        elif s["kind"] == "sql" and (match := _SET_TAG_KEY.match(s["sql"])):
            used.setdefault(match.group(1), i)
    governed = {k for k in used if not k.startswith(_UNGOVERNED_PREFIXES)}
    assert {k for k in governed if k.startswith(DOMAIN_TAG_PREFIX)}
    assert (ABAC_TAG_KEY in governed) == (governance == "abac")
    for key in sorted(governed):
        assert key in created, f"{key} is set but has no tag policy step"
        assert created[key] < used[key], f"{key} is set before its tag policy"


def test_abac_section_creates_its_governed_tag_first(
    plan: dict[str, Any], ctx: BuildContext
) -> None:
    steps = deploy.select_steps(plan, governance="abac")
    assert "governance_direct" not in {s["section"] for _, s in steps}
    abac = [(i, s) for i, s in steps if s["section"] == "governance_abac"]
    first_index, first = abac[0]
    assert (first["kind"], first["phase"]) == ("api", "metadata")
    assert deploy.tag_policy_request(first["body"]).tag_key == ABAC_TAG_KEY
    assert all(s["kind"] == "sql" for _, s in abac[1:])
    tagged = [
        (i, s["sql"])
        for i, s in steps
        if s["kind"] == "sql" and ABAC_TAG_KEY in s["sql"]
    ]
    uses = [sql for _, sql in tagged]
    assert any(sql.startswith("SET TAG") for sql in uses)
    assert any(sql.startswith("CREATE OR REPLACE POLICY") for sql in uses)
    assert first_index < min(i for i, _ in tagged)
    names = [v["name"] for v in first["body"]["values"]]
    allowed = set(names)
    assert len(names) == len(allowed)
    assert allowed == {
        slug(c.policy) for c in controls(ctx) if c.kind in {"column_mask", "row_filter"}
    }
    assert allowed < {slug(p.id) for p in ctx.kb.policies}
    set_values = {m for sql in uses for m in re.findall(r"` = `(\w+)`$", sql)}
    matched = {
        m for sql in uses for m in re.findall(r"has_tag_value\('\w+', '(\w+)'\)", sql)
    }
    # Every value used is matched and allowed, and every allowed value is used.
    assert set_values and set_values == matched == allowed


def test_direct_governance_skips_the_abac_tag(plan: dict[str, Any]) -> None:
    client = _dry_run(plan, governance="direct")
    sections = {s["section"] for s in client.steps}
    assert "governance_direct" in sections and "governance_abac" not in sections
    assert all(
        s["body"].get("tag_key") != ABAC_TAG_KEY
        for s in client.steps
        if s["kind"] == "api"
    )
    assert all(ABAC_TAG_KEY not in sql for sql in _sql(client))
    with pytest.raises(CompileError, match="no plan steps"):
        deploy.select_steps(plan, governance="direct", section="governance_abac")


def test_two_runs_issue_the_same_steps(plan: dict[str, Any]) -> None:
    assert _dry_run(plan).steps == _dry_run(plan).steps


def test_variables_are_filled(plan: dict[str, Any]) -> None:
    client = _dry_run(
        plan,
        only="knowledge",
        variables={"WAREHOUSE_ID": "wh1", "GENIE_SPACE_ID": "sp1"},
    )
    genie = next(s for s in client.steps if s["section"] == "genie")
    assert genie["body"]["warehouse_id"] == "wh1"
    assert genie["update_path"].endswith("/sp1")
    assert genie["body"]["parent_path"] == "{{PARENT_PATH}}"


def test_bad_options_are_rejected(plan: dict[str, Any]) -> None:
    with pytest.raises(CompileError):
        deploy.select_steps(plan, governance="both")
    with pytest.raises(CompileError):
        deploy.select_steps(plan, only="everything")
    with pytest.raises(CompileError):
        deploy.parse_vars(["NOVALUE"])


def test_cli_dry_run(compiled: Path, capsys: pytest.CaptureFixture[str]) -> None:
    plan_path = str(compiled / "deploy_plan.json")
    code = main(["deploy", "--dry-run", "--plan", plan_path, "--only", "metadata"])
    assert code == 0
    out = capsys.readouterr().out
    assert "DROP CONSTRAINT IF EXISTS" in out
    api = [line for line in out.splitlines() if "/api/" in line]
    assert api
    assert all(line.startswith("# [tag_policies] POST /api/2.1/") for line in api)


@pytest.mark.parametrize("command", ["deploy", "validate"])
def test_cli_builds_the_compiled_plan_in_memory(
    command: str,
    ctx: BuildContext,
    compiled: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    written = compiled / "deploy_plan.json"
    assert build_plan(ctx, DEV_QUESTIONS) == json.loads(written.read_text())
    monkeypatch.setattr(secrets, "token_hex", lambda _: "0a1b2c3d")
    inputs = ["--manifest", str(FIXTURES / "manifest.json"), "--data", str(FIXTURES)]
    inputs += ["--dev-questions", str(DEV_QUESTIONS)]
    assert main([command, "--dry-run", *inputs]) == 0
    in_memory = capsys.readouterr()
    assert main([command, "--dry-run", "--plan", str(written)]) == 0
    assert capsys.readouterr() == in_memory


def test_cli_snapshot_matches_compile(
    compiled: Path, report: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["snapshot", "--dir", str(compiled)]) == 0
    assert report["snapshot"] in capsys.readouterr().out
