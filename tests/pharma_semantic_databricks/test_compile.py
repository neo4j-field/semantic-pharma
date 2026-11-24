"""The compile covers the shared knowledge and is deterministic."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from pharma_semantic.databricks import genie
from pharma_semantic.databricks.common import (
    CERTIFIED,
    DEPRECATED,
    CompileError,
    uc_table,
)
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext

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


def test_unknown_dev_example_is_an_error(ctx: BuildContext) -> None:
    with pytest.raises(CompileError):
        genie.build_space(ctx, [], [], [], [], [{"id": "DEV01", "question": "q"}])


def test_generated_text_has_no_em_dash(compiled: Path) -> None:
    for path in compiled.rglob("*"):
        if path.is_file():
            assert "—" not in path.read_text(), path.name
