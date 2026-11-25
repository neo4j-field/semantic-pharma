"""The compile covers the shared knowledge and is deterministic."""

from __future__ import annotations

import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml

from pharma_semantic.databricks import deploy, genie, genie_examples
from pharma_semantic.databricks.cli import main
from pharma_semantic.databricks.common import (
    CERTIFIED,
    DEPRECATED,
    LAYER_CATALOG,
    CompileError,
    uc_table,
)
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.snapshot import snapshot_dir
from pharma_semantic.shared.cli_common import EXIT_CONFIG
from pharma_semantic.shared.question_file import QuestionFileError

from .conftest import (
    RFC_1034_LABEL,
    compiled_files,
)

REPO = Path(__file__).resolve().parents[2]
DEV_QUESTIONS = REPO / "eval" / "questions" / "dev.yaml"
EVAL_QUESTIONS = REPO / "eval" / "questions" / "questions.yaml"
COMMITTED = REPO / "semantic" / "databricks"


def test_compile_is_deterministic(
    ctx: BuildContext, compiled: Path, tmp_path: Path
) -> None:
    compile_all(ctx, tmp_path, DEV_QUESTIONS)
    assert compiled_files(tmp_path) == compiled_files(compiled)


@pytest.mark.parametrize("reference", [True, False], ids=["reference", "fresh"])
def test_deployment_artifacts_agree_on_semantic_targets(
    ctx: BuildContext, compiled: Path, reference: bool
) -> None:
    root = COMMITTED if reference else compiled
    plan = deploy.load_plan(root / "deploy_plan.json")
    assert plan["catalog_prerequisite"] == LAYER_CATALOG
    steps = deploy.select_steps(plan)
    deploy.check_live(
        steps,
        {"WAREHOUSE_ID": "warehouse", "PARENT_PATH": "/Shared", "PAGE_OWNER_ID": "id"},
    )

    domain_calls = {
        step["body"]["domain_id"]: step["body"]["tag_key"]
        for _, step in steps
        if step["section"] == "domains"
    }
    assert set(domain_calls) == {product.id for product in ctx.kb.data_products}
    governed_tags = {
        step["body"]["tag_key"]
        for _, step in steps
        if step["section"] == "tag_policies"
    }
    assert set(domain_calls.values()) == governed_tags
    pages = {
        step["body"]["name"]: step["body"]["domain"]
        for _, step in steps
        if step["section"] == "pages" and step["method"] == "POST"
    }
    assert set(pages) == {concept.id for concept in ctx.kb.concepts}
    assert {domain for domain in pages.values() if domain} <= set(domain_calls)

    [request] = [step["body"] for _, step in steps if step["section"] == "genie"]
    serialized = json.loads(request["serialized_space"])
    assert serialized == json.loads((root / "genie/serialized_space.json").read_text())
    assert {
        view["identifier"] for view in serialized["data_sources"]["metric_views"]
    } == {
        f"{LAYER_CATALOG}.metrics.{link.name}"
        for link in ctx.kb.metric_links
        if link.status == "ratified"
    }
    assert snapshot_dir(root) == json.loads((root / "snapshot.json").read_text())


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
    files = {name: data.decode() for name, data in compiled_files(compiled).items()}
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
        genie.build_space(ctx, [], [], [], [], [genie.DevQuestion("DEV01", "q")])


def test_an_empty_dev_list_does_not_build_a_space(ctx: BuildContext) -> None:
    with pytest.raises(CompileError, match="example SQL for unknown dev questions"):
        genie.build_space(ctx, [], [], [], [], [])


def test_a_duplicate_dev_id_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "dev.yaml"
    path.write_text(
        "questions:\n  - {id: DEV01, question: a}\n  - {id: DEV02, question: b}\n"
        "  - {id: DEV01, question: c}\n"
    )
    with pytest.raises(CompileError, match=r"repeats the id DEV01"):
        genie.load_dev_questions(path)


def test_dev_questions_load_as_typed_values() -> None:
    questions = genie.load_dev_questions(DEV_QUESTIONS)
    assert all(isinstance(q, genie.DevQuestion) for q in questions)
    with pytest.raises(CompileError, match="not a DEV id"):
        genie.DevQuestion("Q6", "q")


@pytest.mark.parametrize("name", ["questions.yaml", "holdout.yaml"])
def test_eval_question_files_are_refused_as_dev_questions(name: str) -> None:
    path = REPO / "eval" / "questions" / name
    assert path.exists()
    with pytest.raises(CompileError, match="is an eval question file"):
        genie.load_dev_questions(path)


def test_a_file_with_non_dev_ids_is_refused_as_dev_questions(tmp_path: Path) -> None:
    path = tmp_path / "mixed.yaml"
    path.write_text(
        "questions:\n  - {id: DEV01, question: q}\n  - {id: Q6, question: q}\n"
    )
    with pytest.raises(CompileError, match=r"not dev questions: \['Q6'\]"):
        genie.load_dev_questions(path)


def test_a_dev_question_with_eval_text_is_refused(tmp_path: Path) -> None:
    evals = yaml.safe_load(EVAL_QUESTIONS.read_text())["questions"]
    (q6,) = [q["question"] for q in evals if q["id"] == "Q6"]
    reworded = "  " + q6.upper().replace(" ", "   \n ").rstrip("?") + " ?!"
    path = tmp_path / "dev.yaml"
    path.write_text(
        yaml.safe_dump({"questions": [{"id": "DEV99", "question": reworded}]})
    )
    with pytest.raises(CompileError, match="DEV99 has the text of eval question Q6"):
        genie.load_dev_questions(path)


def test_a_missing_eval_file_fails_the_dev_load(tmp_path: Path) -> None:
    with pytest.raises(CompileError, match="cannot read the eval questions"):
        genie.load_dev_questions(DEV_QUESTIONS, eval_questions=tmp_path / "none.yaml")


def test_a_dev_file_read_error_is_a_compile_error(tmp_path: Path) -> None:
    with pytest.raises(CompileError, match="cannot read the dev questions") as raised:
        genie.load_dev_questions(tmp_path / "dev.yaml")
    assert isinstance(raised.value.__cause__, QuestionFileError)


def test_an_unknown_dev_file_key_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "dev.yaml"
    path.write_text("version: 1\nquestion: []\nquestions: [{id: DEV01, question: a}]\n")
    with pytest.raises(CompileError, match=r"unknown keys \['question'\]"):
        genie.load_dev_questions(path)


def test_every_eval_question_key_is_long_enough_to_guard() -> None:
    evals = yaml.safe_load(EVAL_QUESTIONS.read_text())["questions"]
    assert evals
    short = [
        q["id"] for q in evals if len(genie_examples._squashed(q["question"])) < 40
    ]
    assert not short


def test_no_dev_question_has_the_text_of_an_eval_or_holdout_question() -> None:
    dev = {
        genie.question_key(q.question).replace(" ", ""): q.id
        for q in genie.load_dev_questions(DEV_QUESTIONS)
    }
    assert len(dev) == 10
    for name in ("questions.yaml", "holdout.yaml"):
        others = yaml.safe_load((REPO / "eval" / "questions" / name).read_text())
        assert others["questions"], name
        for q in others["questions"]:
            key = genie.question_key(q["question"]).replace(" ", "")
            assert not [d for d in dev if key in d], (name, q["id"])


def test_question_key_folds_case_space_and_punctuation() -> None:
    key = genie.question_key("  Which DC?\n  Ships  FIRST ?! ")
    assert key == "which dc ships first"


NEAR_COPY_EVAL = 'Which DC ships S-104\'s "first" lot, by region?'


@pytest.mark.parametrize(
    "probe",
    [
        NEAR_COPY_EVAL.replace("DC", "D\u200bC"),
        NEAR_COPY_EVAL.replace("DC", "\uff24\uff23"),
        NEAR_COPY_EVAL.replace("?", "\uff1f"),
        NEAR_COPY_EVAL.replace("'", "\u2019").replace('"first"', "\u201cfirst\u201d"),
        NEAR_COPY_EVAL.replace(",", ""),
        "- " + NEAR_COPY_EVAL,
        NEAR_COPY_EVAL.replace("S-104", "S104"),
        "Please: " + NEAR_COPY_EVAL,
    ],
    ids=[
        "zero-width-space",
        "full-width-letters",
        "full-width-question-mark",
        "curly-quotes",
        "comma-removed",
        "list-dash",
        "id-without-hyphen",
        "please-prefix",
    ],
)
def test_a_near_copy_of_an_eval_question_is_refused(tmp_path: Path, probe: str) -> None:
    evals = tmp_path / "questions.yaml"
    evals.write_text(
        yaml.safe_dump({"questions": [{"id": "Q99", "question": NEAR_COPY_EVAL}]})
    )
    path = tmp_path / "dev.yaml"
    path.write_text(yaml.safe_dump({"questions": [{"id": "DEV99", "question": probe}]}))
    with pytest.raises(CompileError, match="DEV99 has the text of eval question Q99"):
        genie.load_dev_questions(path, eval_questions=evals)


SHIPPED_DEV_IDS = [f"DEV{n:02d}" for n in (1, 2, 3, 4, 5, 6, 7, 9, 10)]


def test_the_dev_set_loads_as_dev_questions(
    report: dict[str, Any], space: dict[str, Any]
) -> None:
    questions = genie.load_dev_questions(DEV_QUESTIONS)
    assert [q.id for q in questions] == [f"DEV{n:02d}" for n in range(1, 11)]
    assert report["genie"]["dev_examples"] == SHIPPED_DEV_IDS
    assert report["genie"]["dev_questions_without_example"] == ["DEV08"]
    text = {q.id: q.question for q in questions}
    shipped = sorted(
        e["question"][0] for e in space["instructions"]["example_question_sqls"]
    )
    assert shipped == sorted(text[i] for i in SHIPPED_DEV_IDS)


def test_dev09_needs_no_per_plan_dedup() -> None:
    (dev09,) = [q for q in genie.load_dev_questions(DEV_QUESTIONS) if q.id == "DEV09"]
    sql = genie._dev_sql("2026-09-30")["DEV09"].lower()
    assert "covered lives" not in dev09.question.lower()
    assert "covered_lives" not in sql
    assert "fmly_map" not in sql
    assert "pharma_demo.core.payer_spine" in sql


def test_dev10_avoids_the_2026q3_claims_window() -> None:
    (dev10,) = [q for q in genie.load_dev_questions(DEV_QUESTIONS) if q.id == "DEV10"]
    sql = genie._dev_sql("2026-09-30")["DEV10"]
    assert "2026Q2" in dev10.question
    assert "2026Q3" not in dev10.question
    assert "c.clm_dt BETWEEN DATE'2026-04-01' AND DATE'2026-06-30'" in sql
    assert "-07-01" not in sql and "-09-30" not in sql


def test_dev01_names_the_prescriber_account_state() -> None:
    (dev01,) = [q for q in genie.load_dev_questions(DEV_QUESTIONS) if q.id == "DEV01"]
    assert "prescriber's own account" in dev01.question


def test_compile_cli_refuses_the_eval_set(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixtures = REPO / "tests" / "pharma_semantic_shared" / "fixtures"
    code = main(
        [
            "compile",
            "--manifest",
            str(fixtures / "manifest.json"),
            "--data",
            str(fixtures),
            "--dev-questions",
            str(REPO / "eval" / "questions" / "questions.yaml"),
            "--out",
            str(tmp_path / "out"),
        ]
    )
    assert code == EXIT_CONFIG
    assert "is an eval question file" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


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
