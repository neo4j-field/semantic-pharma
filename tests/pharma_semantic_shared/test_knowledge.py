from __future__ import annotations

import re
from pathlib import Path

import pytest

from pharma_semantic.shared.knowledge import (
    KnowledgeBase,
    KnowledgeError,
    load_knowledge,
    match_purpose,
    purpose_context_patterns,
    purpose_keywords,
    restricts_table,
    unknown_role_error,
)


def test_loads_the_ported_model(kb: KnowledgeBase) -> None:
    assert [m.name for m in kb.semantic_models] == ["commercial", "supply"]
    assert len(kb.metrics()) == 11
    assert len(kb.metric_links) == 11
    assert len(kb.join_paths) == 7
    assert [r.id for r in kb.business_rules] == [
        "BR-CUST-01",
        "BR-ALLOC-01",
        "BR-REGION-01",
        "BR-SUB-01",
        "BR-LEAD-01",
    ]
    assert len(kb.policies) == 5
    assert len(kb.concepts) == 28
    assert len(kb.teams) == 6
    assert len(kb.roles) == 5
    assert len(kb.data_products) == 7
    assert [s.name for s in kb.imported_sets] == [
        "supply_contracts",
        "dc_service_regions",
        "list_prices",
        "lead_times",
        "approved_substitutes",
        "prior_decisions",
    ]


def test_metric_expressions_use_ansi_sql(kb: KnowledgeBase) -> None:
    paid = kb.metrics()["paid_rate"]
    assert "claims.adj_stat = 'P'" in paid.expression


def test_policy_restrictions_are_parsed(kb: KnowledgeBase) -> None:
    by_id = {p.id: p for p in kb.policies}
    assert by_id["POL-DUA-01"].tables == ("pharma_demo.raw_3p.pathpt_lvl",)
    assert by_id["POL-PHI-02"].columns == ("pharma_demo.raw_3p.pathpt_lvl.pat_key",)
    assert by_id["POL-IC-03"].permits_roles == ("FIELD_SALES", "COMP_ANALYST")
    assert by_id["POL-GOV-04"].table_status == ("deprecated", "sandbox")


@pytest.mark.parametrize(
    ("table", "status", "expected"),
    [
        ("db.s.named", "ratified", True),
        ("db.s.masked", "ratified", True),
        ("db.s.old", "deprecated", True),
        ("db.s.other", "ratified", False),
        ("db.s.other", None, False),
        ("db.s.other", "", False),
    ],
)
def test_a_policy_restricts_a_named_column_or_status_table(
    table: str, status: str | None, expected: bool
) -> None:
    assert (
        restricts_table(
            table,
            status,
            tables=("db.s.named",),
            column_tables={"db.s.masked"},
            table_status=("deprecated", "sandbox"),
        )
        is expected
    )


def test_purpose_keywords_are_one_list_per_category(kb: KnowledgeBase) -> None:
    keywords = purpose_keywords(kb.policies)
    assert list(keywords) == [
        "compensation",
        "rep_ranking",
        "rep_performance",
        "write",
        "export",
    ]
    assert "coaching" in keywords["rep_performance"]
    assert keywords["compensation"] == (
        "bonus",
        "bonuses",
        "commission",
        "commissions",
        "compensation",
        "ic plan",
        "ic plans",
        "incentive",
        "incentives",
        "payout",
        "payouts",
        "quota",
        "quotas",
    )


def test_a_keyword_counts_only_as_a_whole_word_or_phrase(kb: KnowledgeBase) -> None:
    keywords = purpose_keywords(kb.policies)
    patterns = purpose_context_patterns(kb.policies)

    def match(purpose: str) -> list[str]:
        return match_purpose(purpose, keywords, patterns)

    assert match("the NRx drop last week") == []
    assert match("commissioning the new plant") == []
    assert match("DROP TABLE claims") == ["write"]
    # A space in a phrase matches any run of other characters, or none.
    assert match("drop-table claims") == ["write"]
    assert match("droptable claims") == ["write"]
    assert match("Sales-Force leaderboard") == ["rep_ranking"]
    assert match("salesforce leaderboard") == ["rep_ranking"]


def test_ranking_and_performance_need_rep_context(kb: KnowledgeBase) -> None:
    keywords = purpose_keywords(kb.policies)
    patterns = purpose_context_patterns(kb.policies)
    assert set(patterns) == {"rep_ranking", "rep_performance"}

    def match(purpose: str) -> list[str]:
        return match_purpose(purpose, keywords, patterns)

    assert match("rank payers by volume") == []
    assert match("rank territories by NRx") == ["rep_ranking"]
    assert match("Rank the Sales Force") == ["rep_ranking"]
    assert match("coach each rep's performance") == ["rep_performance"]
    assert match("rank the representatives") == ["rep_ranking"]
    # A word only counts when it stands alone: "prepare" holds "rep".
    assert match("prepare a performance ranking") == []
    assert match("bonus payout") == ["compensation"]


def test_implementation_note_stays_out_of_the_policy_text(kb: KnowledgeBase) -> None:
    gov = next(p for p in kb.policies if p.id == "POL-GOV-04")
    assert gov.text == (
        "Deprecated and sandbox tables must not be used to produce reported "
        "numbers. Use the ratified table of the owning data product."
    )
    assert "pharma_semantic.metrics" in gov.implementation_note


def test_arm_facing_policy_text_names_no_semantic_layer(kb: KnowledgeBase) -> None:
    for p in kb.policies:
        for value in (p.name, p.text, p.alternative, p.source_agreement):
            assert "pharma_semantic" not in value, p.id


@pytest.mark.parametrize(
    ("old", "new", "message"),
    [
        (
            "rep_ranking: [bottom rep,",
            "rep_ranking: [Bottom rep,",
            "must be lowercase words split by single spaces",
        ),
        ("rep_ranking: [bottom rep,", "rep_ranking: [rank_%,", "must be lowercase"),
        ("rep_ranking: [bottom rep,", "rep_ranking: [rank, rank,", "repeated words"),
        (
            "categories: [rep_ranking, rep_performance]",
            "categories: [rep_ranking, write]",
            "['write'] have no purpose_keywords",
        ),
        ("words: [rep, reps,", "words: [rep|x, reps,", "must be lowercase"),
        (
            "    purpose_context:\n",
            "    implementation_note: [x]\n    purpose_context:\n",
            "implementation_note: expected a string",
        ),
    ],
)
def test_bad_purpose_rules_are_rejected(
    knowledge_copy: Path, old: str, new: str, message: str
) -> None:
    path = knowledge_copy / "policies.yaml"
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
    with pytest.raises(KnowledgeError, match=re.escape(message)):
        load_knowledge(knowledge_copy)


def test_frozen_metadata(kb: KnowledgeBase) -> None:
    purch = kb.metadata_of("SUPPLY_DEMO.dbo.PURCH_ORD")
    assert purch is not None
    assert purch.not_null == ("PO_ID",)
    rej = kb.metadata_of("pharma_demo.ref.rej_code")
    assert rej is not None
    assert not rej.comment_recovered


def test_unknown_key_is_rejected(knowledge_copy: Path) -> None:
    path = knowledge_copy / "org.yaml"
    path.write_text(
        path.read_text().replace(
            "{name: Finance, description:", "{name: Finance, colour: red, description:"
        )
    )
    with pytest.raises(KnowledgeError, match="unknown keys \\['colour'\\]"):
        load_knowledge(knowledge_copy)


def test_ids_are_read_from_the_source(kb: KnowledgeBase) -> None:
    products = {p.name: p.id for p in kb.data_products}
    concepts = {c.name: c.id for c in kb.concepts}
    assert products["Commercial Demand"] == "commercial-demand"
    assert concepts["BillOfMaterials"] == "bill-of-materials"


@pytest.mark.parametrize(
    ("file", "old", "new", "message"),
    [
        (
            "data_products.yaml",
            "id: commercial-demand",
            "id: commercial_demand",
            "data product 'Commercial Demand': id 'commercial_demand' is not an "
            "RFC-1034 label",
        ),
        (
            "domain.yaml",
            "id: bill-of-materials",
            "id: Bill-of-materials",
            "concept 'BillOfMaterials': id 'Bill-of-materials' is not an RFC-1034",
        ),
        ("domain.yaml", "id: call-plan", "id: call-", "id 'call-' is not"),
        ("domain.yaml", "id: plant", f"id: p{'x' * 63}", "is not an RFC-1034"),
        (
            "domain.yaml",
            "id: call-plan",
            "id: call",
            "concept 'CallPlan': id 'call' is already used by 'Call'",
        ),
        (
            "data_products.yaml",
            "id: market-access",
            "id: field-force",
            "id 'field-force' is already used by 'Market Access'",
        ),
    ],
)
def test_bad_id_is_rejected(
    knowledge_copy: Path, file: str, old: str, new: str, message: str
) -> None:
    path = knowledge_copy / file
    text = path.read_text()
    assert old in text
    path.write_text(text.replace(old, new, 1))
    with pytest.raises(KnowledgeError, match=re.escape(message)):
        load_knowledge(knowledge_copy)


def test_missing_id_is_rejected(knowledge_copy: Path) -> None:
    path = knowledge_copy / "domain.yaml"
    path.write_text(path.read_text().replace("  - id: plant\n    name:", "  - name:"))
    with pytest.raises(KnowledgeError, match=re.escape("missing keys ['id']")):
        load_knowledge(knowledge_copy)


def test_missing_file_is_reported(knowledge_copy: Path) -> None:
    (knowledge_copy / "policies.yaml").unlink()
    with pytest.raises(KnowledgeError, match="missing knowledge file"):
        load_knowledge(knowledge_copy)


def test_the_unknown_role_error_lists_the_known_roles_sorted() -> None:
    error = unknown_role_error("ceo", ["FIELD_SALES", "COMP_ANALYST"])
    assert error == "unknown role ceo; known roles: COMP_ANALYST, FIELD_SALES"
