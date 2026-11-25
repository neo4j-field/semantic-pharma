"""A bad knowledge entry fails the load with the file and the failing field."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from pharma_semantic.shared.knowledge import KnowledgeError, load_knowledge


@pytest.mark.parametrize(
    ("file", "old", "new", "message"),
    [
        (
            "join_paths.yaml",
            "max_depth: 10",
            'max_depth: "10"',
            "join_paths.yaml:join_paths[1].max_depth: expected an integer",
        ),
        (
            "policies.yaml",
            "    owner: Compliance\n",
            "    owner: [Compliance]\n",
            "policies.yaml:policies[0].owner: expected a string",
        ),
        (
            "policies.yaml",
            'restricts: {tables: ["${PHARMA_DBX_DATA_CATALOG}.raw_3p.pathpt_lvl"]',
            "restricts: {tables: {pathpt_lvl: 1}",
            "policies.yaml:policies[0].restricts.tables: expected a list",
        ),
        (
            "policies.yaml",
            "policies:\n",
            "polices: []\npolicies:\n",
            "policies.yaml: unknown keys ['polices']",
        ),
        (
            "policies.yaml",
            "restricts: {purposes: [write, export]}",
            "restricts: {purposes: [export]}",
            "policies.yaml:policies[4].purpose_keywords.write: "
            "not one of the policy's purposes",
        ),
        (
            "policies.yaml",
            "categories: [rep_ranking, rep_performance]",
            "categories: [rep_ranking, write]",
            "policies.yaml:policies[0].purpose_context.categories: "
            "['write'] have no purpose_keywords",
        ),
        (
            "metric_links.yaml",
            "Market Access, status: ratified,",
            "Market Access, status: [ratified],",
            "metric_links.yaml:metrics.paid_rate.status: expected a string",
        ),
        (
            "semantic_model.yaml",
            "{dialect: ANSI_SQL, expression: abndn_flg}",
            "{dialect: ANSI_SQL, expression: [abndn_flg]}",
            "semantic_model.yaml:semantic_model[0].datasets[3].fields[5]"
            ".expression.dialects[0].expression: expected a string",
        ),
        (
            "platforms.yaml",
            "case: lower",
            "case: [lower]",
            "platforms.yaml:platforms[0].case: expected a string",
        ),
        (
            "org.yaml",
            "{name: Commercial Analytics,",
            "{name: [Commercial Analytics],",
            "org.yaml:teams[0].name: expected a string",
        ),
        (
            "domain.yaml",
            "  - [PackagedProduct, PACKAGES, MedicinalProduct]",
            "  - [PackagedProduct, PACKAGES]",
            "domain.yaml:relationships[0]: expected [from, TYPE, to]",
        ),
        (
            "domain.yaml",
            "[[FHIR, MedicinalProductDefinition],",
            "[[FHIR],",
            "domain.yaml:concepts[0].aligned_with[0]: expected [standard, term] pairs",
        ),
        (
            "reference_sets.yaml",
            "    fields:\n      market:",
            "    fields: {}\n    moved:\n      market:",
            "reference_sets.yaml:warehouse[0].fields: expected a non-empty mapping",
        ),
        (
            "warehouse_metadata.yaml",
            '    comment: "Market definition business-driver file'
            ' (loaded from spreadsheet)."\n',
            "",
            "warehouse_metadata.yaml:tables[0]: "
            "comment is required unless comment_recovered is false",
        ),
        (
            "warehouse_metadata.yaml",
            "comment_recovered: false",
            'comment_recovered: "no"',
            "warehouse_metadata.yaml:tables[19].comment_recovered: "
            "expected true or false",
        ),
        (
            "semantic_model.yaml",
            "{dialect: ANSI_SQL, expression: abndn_flg}",
            "{dialect: ANSI_SQL, expression: abndn_flg}, "
            "{dialect: ANSI_SQL, expression: abndn_flg}",
            "semantic_model.yaml:semantic_model[0].datasets[3].fields[5]"
            ".expression.dialects: expected exactly one ANSI_SQL dialect",
        ),
        (
            "semantic_model.yaml",
            "expression: wk_end_dt}]}, dimension: {is_time: true}",
            'expression: wk_end_dt}]}, dimension: {is_time: "yes"}',
            "semantic_model.yaml:semantic_model[0].datasets[0].fields[0]"
            ".dimension.is_time: expected true or false",
        ),
        (
            "domain.yaml",
            '[["${PHARMA_DBX_DATA_CATALOG}.core.product", '
            "[brand_nm, molecule, co_flg]]]",
            '[["${PHARMA_DBX_DATA_CATALOG}.core.product"]]',
            "domain.yaml:concepts[0].maps_to[0]: expected [table, [columns]] pairs",
        ),
        (
            "org.yaml",
            "  - {name: Commercial Analytics, description:",
            "  - Commercial Analytics\n  - {name: Commercial Analytics, description:",
            "org.yaml:teams[0]: expected a mapping, got str",
        ),
        (
            "metric_links.yaml",
            "metrics:\n",
            "metrics: []\nmoved:\n",
            "metric_links.yaml:metrics: expected a mapping, got list",
        ),
        (
            "policies.yaml",
            "compensation: [bonus, bonuses, commission, commissions, compensation,"
            " ic plan, ic plans, incentive, incentives,"
            " payout, payouts, quota, quotas]",
            "compensation: []",
            "policies.yaml:policies[0].purpose_keywords.compensation: "
            "expected at least one word",
        ),
    ],
)
def test_a_bad_value_names_the_file_and_field(
    knowledge_copy: Path, file: str, old: str, new: str, message: str
) -> None:
    path = knowledge_copy / file
    text = path.read_text(encoding="utf-8")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(KnowledgeError, match=re.escape(message)):
        load_knowledge(knowledge_copy)


def test_every_bad_entry_in_a_file_is_reported(knowledge_copy: Path) -> None:
    path = knowledge_copy / "policies.yaml"
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("    owner: Compliance\n", "", 2), encoding="utf-8")
    with pytest.raises(KnowledgeError) as caught:
        load_knowledge(knowledge_copy)
    assert str(caught.value).splitlines() == [
        "policies.yaml:policies[0]: missing keys ['owner']",
        "policies.yaml:policies[1]: missing keys ['owner']",
    ]


@pytest.mark.parametrize(
    ("file", "keys"),
    [
        ("platforms.yaml", ["platforms"]),
        ("semantic_model.yaml", ["semantic_model"]),
        ("join_paths.yaml", ["join_paths"]),
        ("metric_links.yaml", ["metrics"]),
        ("business_rules.yaml", ["business_rules"]),
        ("domain.yaml", ["concepts", "relationships", "standards"]),
        ("data_products.yaml", ["data_products", "reports"]),
        ("org.yaml", ["roles", "teams"]),
        ("table_status.yaml", ["tables"]),
        ("reference_sets.yaml", ["imported", "warehouse"]),
        ("table_descriptions.yaml", ["tables"]),
        ("warehouse_metadata.yaml", ["tables"]),
        ("policies.yaml", ["policies"]),
    ],
)
def test_a_file_without_its_sections_fails(
    knowledge_copy: Path, file: str, keys: list[str]
) -> None:
    (knowledge_copy / file).write_text("{}\n", encoding="utf-8")
    with pytest.raises(KnowledgeError) as caught:
        load_knowledge(knowledge_copy)
    assert str(caught.value) == f"{file}: missing keys {keys}"


@pytest.mark.parametrize(
    ("file", "key"),
    [("metric_links.yaml", "metrics"), ("domain.yaml", "standards")],
)
def test_a_null_mapping_section_fails(
    knowledge_copy: Path, file: str, key: str
) -> None:
    path = knowledge_copy / file
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    data[key] = None
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(KnowledgeError) as caught:
        load_knowledge(knowledge_copy)
    assert str(caught.value) == f"{file}:{key}: expected a mapping, got NoneType"
