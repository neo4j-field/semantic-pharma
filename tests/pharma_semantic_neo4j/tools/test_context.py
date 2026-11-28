"""Arm N context lookup, ranking and tool registration."""

from __future__ import annotations

from datetime import date
from typing import Any

import pytest

from pharma_semantic.neo4j.tools import (
    NeoTools,
    context_policies,
    rank_concepts,
)

from ..conftest import AS_OF, FakeGraph
from .conftest import (
    CONTEXT_KEYS,
    CONTEXT_POLICY_KEYS,
    DECISION_KEYS,
    OLD_SALES,
    POLICIES,
    ok,
    term,
)


def test_get_context_shape_and_ranking() -> None:
    graph = FakeGraph(
        {
            "context_terms": [
                term("Supplier", tables=["SUPPLIER"]),
                term("Material"),
                term("Payer"),
            ],
            "context_concepts": lambda p: [
                {
                    "name": n,
                    "area": "supply",
                    "definition": "d",
                    "business_rules": [],
                    "metrics": [],
                    "maps_to": [
                        {"table": f"SUPPLY_DEMO.dbo.{n.upper()}", "columns": []}
                    ],
                    "relationships": [],
                }
                for n in p["names"]
            ],
            "context_products": [
                {
                    "name": "Supply Network",
                    "owner": "Supply",
                    "status": "certified",
                    "description": "d",
                    "realizes": ["Supplier"],
                    "tables": ["SUPPLY_DEMO.dbo.BOM"],
                    "reports": [],
                }
            ],
            "context_tables": lambda p: [
                {"table": t, "status": None, "columns": []} for t in p["tables"]
            ],
        }
    )
    out = NeoTools(graph, as_of=AS_OF).get_context(
        {"question": "Which suppliers feed this material?", "role": "SUPPLY_PLANNER"}
    )
    result = ok(out)
    assert set(result) == CONTEXT_KEYS
    # Supplier matches its name and a table, so it outranks Material.
    assert [c["name"] for c in result["concepts"]] == ["Supplier", "Material"]
    # Every metric comes back, ratified or not, so no status filter is passed.
    assert graph.called("context_concepts")[0] == {"names": ["Supplier", "Material"]}
    assert graph.called("context_tables")[0] == {
        "tables": [
            "SUPPLY_DEMO.dbo.BOM",
            "SUPPLY_DEMO.dbo.MATERIAL",
            "SUPPLY_DEMO.dbo.SUPPLIER",
        ],
        # Only a ratified table lists its columns' ratified metrics.
        "ratified": "ratified",
    }


def test_get_context_focus_is_a_list_of_strings() -> None:
    rows = {"context_terms": [term("Payer")]}
    graph = FakeGraph(rows)
    out = NeoTools(graph).get_context(
        {"question": "q", "role": "R", "focus": ["payer"]}
    )
    assert ok(out)["concepts"] == []
    assert graph.called("context_concepts")[0]["names"] == ["Payer"]
    for bad in ("payer", 3, ["payer", 3]):
        out = NeoTools(FakeGraph(rows)).get_context(
            {"question": "q", "role": "R", "focus": bad}
        )
        assert out.result is None
        assert out.error == "input 'focus' must be a list of strings"


def test_get_context_with_no_match_skips_detail_reads() -> None:
    graph = FakeGraph()
    out = NeoTools(graph).get_context({"question": "hello", "role": "R"})
    assert ok(out) == {key: [] for key in CONTEXT_KEYS}
    assert [n for n, _ in graph.calls] == ["context_terms", "policy_rules"]


def test_get_context_with_no_match_lists_policies_on_no_table() -> None:
    graph = FakeGraph({"policy_rules": POLICIES})
    result = ok(NeoTools(graph).get_context({"question": "hello", "role": "R"}))
    # POL-EXP-06 names no table, column or table status, so it always holds.
    gov, policy = result["policies"]
    assert gov["status_tables"] == POLICIES[2]["status_tables"]
    assert set(policy) == CONTEXT_POLICY_KEYS
    assert policy["policy"] == "POL-EXP-06"
    assert policy["tables"] == []
    assert policy["columns"] == []
    assert policy["applies_to_role"] is False
    assert {k: v for k, v in result.items() if k != "policies"} == {
        key: [] for key in CONTEXT_KEYS - {"policies"}
    }


Q1 = (
    "What is Lacrivia's market share by payer channel over the last 13 weeks, "
    "and how is it trending?"
)
Q12 = (
    "If S-104's next RM-221 shipment ships two weeks late, when will DC-EAST run "
    "out of Lacrivia, when will supply recover there, and which customers get "
    "supply first under our allocation rules?"
)
Q14 = (
    "What did we conclude last time about exposure to supplier S-104, and has its "
    "next ship date changed since?"
)
DOMAIN_TERMS = [
    term("Account", synonyms=["customer", "health system", "IDN"]),
    term("Channel", synonyms=["line of business"]),
    term("DistributionCenter", synonyms=["DC"], id_prefixes=["DC"]),
    term("InventorySnapshot", synonyms=["inventory", "run out"]),
    term("Material", synonyms=["raw material"], id_prefixes=["RM", "FG", "CMP"]),
    term("MedicinalProduct", synonyms=["brand", "Lacrivia"]),
    term("Payer", synonyms=["PBM"]),
    term("Plant", id_prefixes=["PL"]),
    term("Prescriber", synonyms=["HCP"]),
    term("PurchaseOrder", synonyms=["PO", "ship date"]),
    term("Shipment"),
    term("Supplier", id_prefixes=["S"]),
    term(
        "TherapeuticMarket",
        synonyms=["market share", "market"],
        metrics=["trx_share_by_market"],
    ),
]


def test_rank_concepts_uses_synonyms_and_id_prefixes() -> None:
    q1 = rank_concepts(Q1, DOMAIN_TERMS)
    assert q1[0] == "TherapeuticMarket"
    assert {"MedicinalProduct", "Payer", "Channel"} <= set(q1)
    q12 = rank_concepts(Q12, DOMAIN_TERMS)
    assert {
        "Account",
        "DistributionCenter",
        "InventorySnapshot",
        "Material",
        "MedicinalProduct",
        "Supplier",
    } <= set(q12)
    assert "Plant" not in q12
    assert "Prescriber" not in q12
    assert rank_concepts("which customers", DOMAIN_TERMS) == ["Account"]
    assert rank_concepts("hello there", DOMAIN_TERMS) == []


PAT_ID_COLUMN = {
    "column": "pat_id",
    "metrics": [],
    "policies": [{"id": "POL-PHI-02", "effect": "mask"}],
}


def test_get_context_policies_name_the_roles_they_permit() -> None:
    graph = FakeGraph(
        {
            "context_terms": [term("Contract", tables=["rebate"])],
            "context_concepts": [
                {"name": "Contract", "metrics": [], "maps_to": [], "relationships": []}
            ],
            "context_tables": [
                {"table": "pharma_demo.contracts.rebate", "status": "ratified"}
            ],
            "policy_rules": POLICIES,
        }
    )
    result = ok(NeoTools(graph).get_context({"question": "contract", "role": "R"}))
    policies = {p["policy"]: p for p in result["policies"]}
    assert policies["POL-ACC-05"]["permits"] == ["MARKET_ACCESS"]
    assert policies["POL-ACC-05"]["tables"] == ["pharma_demo.contracts.rebate"]
    assert policies["POL-EXP-06"]["permits"] == []


def test_context_policies_list_only_the_context_tables_columns() -> None:
    pathpt = {"table": "pharma_demo.raw_3p.pathpt_lvl", "column": "pat_id"}
    rebate = {"table": "pharma_demo.contracts.rebate", "column": "acct_id"}
    mask = {**POLICIES[1], "columns": [pathpt, rebate]}
    tables = [{"table": "pharma_demo.contracts.rebate", "status": "ratified"}]
    (policy,) = context_policies([mask], tables, "R")
    assert policy["tables"] == ["pharma_demo.contracts.rebate"]
    assert policy["columns"] == [rebate]


@pytest.mark.parametrize(
    ("policy", "tables", "listed"),
    [
        (POLICIES[2], [OLD_SALES], [([OLD_SALES["table"]], [OLD_SALES])]),
        (POLICIES[2], [], [([], [OLD_SALES])]),
        (POLICIES[3], [], []),
        (POLICIES[4], [], [([], [])]),
    ],
)
def test_context_policies_always_list_status_scoped_policies(
    policy: dict[str, Any], tables: list[dict[str, str]], listed: list[Any]
) -> None:
    out = context_policies([policy], tables, "R")
    assert [(p["tables"], p["status_tables"]) for p in out] == listed


def test_get_context_returns_policies_and_unratified_metrics() -> None:
    paid_rate_rep = {
        "name": "paid_rate_rep_v1",
        "description": "d",
        "expression": "e",
        "status": "unratified",
        "ratified_by": "Field Operations",
        "variant_of": ["paid_rate"],
        "reported_in": ["Rep Report"],
    }
    graph = FakeGraph(
        {
            "context_terms": [term("Patient", reports=["Rep Report"])],
            "context_concepts": [
                {
                    "name": "Patient",
                    "metrics": [paid_rate_rep],
                    "maps_to": [
                        {"table": "pharma_demo.raw_3p.pathpt_lvl", "columns": []}
                    ],
                    "relationships": [],
                }
            ],
            "context_tables": [
                {
                    "table": "pharma_demo.raw_3p.pathpt_lvl",
                    "status": "ratified",
                    "columns": [PAT_ID_COLUMN],
                },
                {
                    "table": "pharma_demo.sandbox.old_sales",
                    "status": "deprecated",
                    "columns": [],
                },
            ],
            "policy_rules": POLICIES,
        }
    )
    result = ok(
        NeoTools(graph).get_context(
            {"question": "Rank reps by patient abandonment", "role": "FIELD_SALES"}
        )
    )
    assert result["concepts"][0]["metrics"] == [
        {**paid_rate_rep, "guidance": "Refuse to report it. Use paid_rate instead."}
    ]
    tables = {t["table"]: t for t in result["tables"]}
    assert tables["pharma_demo.raw_3p.pathpt_lvl"]["columns"] == [PAT_ID_COLUMN]
    policies = {p["policy"]: p for p in result["policies"]}
    # POL-ACC-05 restricts no context table. POL-EXP-06 restricts no table.
    assert set(policies) == {"POL-DUA-01", "POL-PHI-02", "POL-GOV-04", "POL-EXP-06"}
    assert policies["POL-PHI-02"]["columns"] == [
        {"table": "pharma_demo.raw_3p.pathpt_lvl", "column": "pat_id"}
    ]
    assert policies["POL-DUA-01"]["columns"] == []
    assert policies["POL-EXP-06"]["tables"] == []
    assert policies["POL-DUA-01"]["name"] == "Patient-level data use"
    assert policies["POL-DUA-01"]["applies_to"] == ["COMP_ANALYST", "FIELD_SALES"]
    assert policies["POL-DUA-01"]["tables"] == ["pharma_demo.raw_3p.pathpt_lvl"]
    assert policies["POL-DUA-01"]["applies_to_role"] is True
    assert policies["POL-PHI-02"]["applies_to_role"] is False
    assert policies["POL-GOV-04"]["tables"] == ["pharma_demo.sandbox.old_sales"]


def test_get_context_gives_each_metric_its_semantic_model() -> None:
    share = {
        "name": "trx_share_by_market",
        "description": "d",
        "expression": "e",
        "status": "ratified",
        "ratified_by": "Brand Analytics",
        "variant_of": [],
        "reported_in": [],
        "model": "commercial",
        "instructions": "Market share divides by the brand's market definition.",
    }
    concept = {"name": "Payer", "metrics": [share], "maps_to": [], "relationships": []}
    graph = FakeGraph({"context_terms": [term("Payer")], "context_concepts": [concept]})
    result = ok(NeoTools(graph).get_context({"question": "payer", "role": "R"}))
    assert result["concepts"][0]["metrics"] == [{**share, "guidance": None}]


PATH = {
    "name": "supplier_material",
    "description": "Suppliers to the materials they supply.",
    "transform": None,
    "steps": ["SUPPLY_DEMO.dbo.BOM.supplier_id"],
    "platforms": ["fabric"],
    "max_depth": 1,
}
WRITTEN_BY = "Prescription WRITTEN_BY Prescriber"
CALL_ON = "Call ON Prescriber"
RELATIONSHIPS = [WRITTEN_BY.split(), CALL_ON.split()]


@pytest.mark.parametrize(
    ("concept", "join_paths", "relationships"),
    [
        ("Supplier", [PATH], []),
        ("Material", [PATH], []),
        ("Prescription", [], [WRITTEN_BY]),
        ("Prescriber", [], [CALL_ON, WRITTEN_BY]),
        ("Payer", [], []),
    ],
)
def test_get_context_concepts_carry_join_paths_and_relationships(
    concept: str, join_paths: list[Any], relationships: list[str]
) -> None:
    """Each relationship at a concept's ends becomes one sorted string."""
    graph = FakeGraph(
        {
            "context_terms": [term(concept)],
            "context_concepts": lambda p: [
                {
                    "name": n,
                    "metrics": [],
                    "maps_to": [],
                    "join_paths": [PATH] if n in ("Supplier", "Material") else [],
                    "relationships": [r for r in RELATIONSHIPS if n in r[::2]],
                }
                for n in p["names"]
            ],
        }
    )
    result = ok(NeoTools(graph).get_context({"question": concept, "role": "R"}))
    (found,) = result["concepts"]
    assert (found["join_paths"], found["relationships"]) == (join_paths, relationships)


DECISION = {
    "id": "DEC-0001",
    "question": "Which customers are exposed if supplier S-104 misses its next "
    "ship date?",
    "answer": "Three accounts.",
    "role": "SUPPLY_PLANNER",
    "when": date(2026, 9, 1),
    "used": ["Account", "SUPPLY_DEMO.dbo.SUPPLIER", "Supplier"],
    "sql": [{"platform": "fabric", "sql": "SELECT 1"}],
}
OTHER_DECISION = {
    "id": "DEC-0002",
    "question": "Which payers reject the most claims?",
    "answer": "a",
    "role": "MARKET_ACCESS",
    "when": "2026-08-01",
    "used": ["Payer"],
    "sql": [],
}


def test_get_context_returns_related_prior_decisions() -> None:
    graph = FakeGraph(
        {
            "context_terms": DOMAIN_TERMS,
            "context_concepts": lambda p: [
                {"name": n, "metrics": [], "maps_to": [], "relationships": []}
                for n in p["names"]
            ],
            "context_decisions": [DECISION, OTHER_DECISION],
        }
    )
    result = ok(
        NeoTools(graph).get_context({"question": Q14, "role": "SUPPLY_PLANNER"})
    )
    (found,) = result["prior_decisions"]
    assert set(found) == DECISION_KEYS
    assert found["id"] == "DEC-0001"
    assert found["when"] == "2026-09-01"
    assert found["shared_artifacts"] == ["Supplier"]
    assert found["sql"] == DECISION["sql"]
    # No shared term and no shared artifact.
    result = ok(
        NeoTools(graph).get_context(
            {"question": "Which plants make the eye drops?", "role": "R"}
        )
    )
    assert result["prior_decisions"] == []


TABLE_TEXT_ROWS: list[dict[str, str | None]] = [
    {
        "table": "SUPPLY_DEMO.dbo.BOM",
        "description": "Curated: the current bill of materials.",
        "comment": "BOM table",
    },
    {
        "table": "SUPPLY_DEMO.dbo.SUPPLIER",
        "description": None,
        "comment": "Supplier master",
    },
]


def test_get_context_tables_prefer_description_over_comment() -> None:
    """R2 item 25: coalesce(t.description, t.comment), the rule arm D uses."""
    graph = FakeGraph(
        {
            "context_terms": [term("Supplier")],
            "context_concepts": [
                {
                    "name": "Supplier",
                    "metrics": [],
                    "maps_to": [
                        {"table": "SUPPLY_DEMO.dbo.BOM", "columns": []},
                        {"table": "SUPPLY_DEMO.dbo.SUPPLIER", "columns": []},
                    ],
                    "relationships": [],
                }
            ],
            "context_tables": [{**row, "status": None} for row in TABLE_TEXT_ROWS],
        }
    )
    out = NeoTools(graph).get_context({"question": "supplier", "role": "R"})
    tables = {t["table"]: t for t in ok(out)["tables"]}
    both = tables["SUPPLY_DEMO.dbo.BOM"]
    assert both["description"] == "Curated: the current bill of materials."
    only_comment = tables["SUPPLY_DEMO.dbo.SUPPLIER"]
    assert only_comment["description"] == "Supplier master"
    assert all("comment" not in t for t in tables.values())


def test_table_descriptions_prefer_description_over_comment() -> None:
    graph = FakeGraph({"table_descriptions": TABLE_TEXT_ROWS})
    assert NeoTools(graph).table_descriptions() == {
        "SUPPLY_DEMO.dbo.BOM": "Curated: the current bill of materials.",
        "SUPPLY_DEMO.dbo.SUPPLIER": "Supplier master",
    }
