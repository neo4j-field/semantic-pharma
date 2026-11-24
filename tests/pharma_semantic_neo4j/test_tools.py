"""The arm N tools against canned graph rows: C3 shapes, the worked examples,
policy effects, truncation and errors."""

from __future__ import annotations

import json
from datetime import date
from typing import Any

import pytest
from neo4j.exceptions import ClientError

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.tools import (
    NeoTools,
    context_policies,
    evaluate_policies,
    lead_time_stages,
    normalize_table_name,
    purpose_categories,
    rank_concepts,
)
from pharma_semantic.shared.tool_contract import ARM_N_TOOLS, ROW_LIMIT, ToolResult

from .conftest import AS_OF, FakeGraph

# Result keys from contracts/tools.md, "Arm N tools".
CONTEXT_KEYS = {
    "concepts",
    "data_products",
    "tables",
    "policies",
    "prior_decisions",
}
CONTEXT_POLICY_KEYS = {
    "policy",
    "name",
    "effect",
    "text",
    "tables",
    "columns",
    "purposes",
    "applies_to",
    "applies_to_role",
    "permits",
    "source_agreement",
    "alternative",
}
DECISION_KEYS = {
    "id",
    "question",
    "answer",
    "role",
    "when",
    "artifacts_used",
    "shared_artifacts",
    "sql",
}
TRACE_KEYS = {
    "supplier",
    "material_filter",
    "starting_materials",
    "finished_goods",
    "finished_good_count",
    "ndc11_in_commercial_db",
    "single_source_materials_downstream",
    "approved_substitute_check",
    "expired_bom_edges_ignored_count",
}
STARTING_KEYS = {"material", "name", "qualified", "alternates", "single_source"}
FINISHED_KEYS = {
    "finished_good",
    "product",
    "ndc_dashed",
    "ndc11",
    "in_commercial_db",
    "via_material",
    "depth",
    "example_path",
}
SUBSTITUTE_KEYS = {
    "brand",
    "substitute",
    "condition",
    "substitute_also_constrained",
    "rule",
}
LEAD_KEYS = {
    "from_material",
    "to_finished_good",
    "stages",
    "total_days_from_arrival_to_dc",
    "rule",
}
STAGE_KEYS = {
    "material",
    "name",
    "type",
    "transit_days",
    "make_days",
    "qc_days",
    "note",
    "source",
    "stage_days",
    "cumulative_days",
}
POLICY_KEYS = {
    "decision",
    "role",
    "purpose",
    "purpose_categories",
    "tables_checked",
    "violations",
    "masking",
    "unknown_tables",
}
VIOLATION_KEYS = {"policy", "table", "text", "source_agreement", "alternative"}
MASK_KEYS = {"policy", "table", "columns", "text"}

PATH_1001 = ["RM-221", "CMP-310", "SEMI-031", "SEMI-044", "FILL-501", "FG-1001"]
ROLES = [
    {"role": r}
    for r in ("COMMERCIAL_ANALYST", "COMP_ANALYST", "MARKET_ACCESS", "SUPPLY_PLANNER")
]


def term(concept: str, **kw: Any) -> dict[str, Any]:
    """One context_terms row with empty name lists unless given."""
    return {
        "concept": concept,
        "synonyms": kw.get("synonyms", []),
        "id_prefixes": kw.get("id_prefixes", []),
        "metrics": kw.get("metrics", []),
        "tables": kw.get("tables", []),
        "products": kw.get("products", []),
        "reports": kw.get("reports", []),
    }


def times(
    transit: int | None = None, make: int | None = None, qc: int | None = None
) -> dict[str, Any]:
    return {"transitDays": transit, "makeDays": make, "qcDays": qc, "note": None}


def stage(position: int, material: str, kind: str, **kw: Any) -> dict[str, Any]:
    return {
        "position": position,
        "material": material,
        "name": material,
        "type": kind,
        "override": kw.get("override"),
        "type_default": kw.get("default"),
    }


LEAD_ROWS = [
    stage(0, "RM-221", "RAW", override=times(transit=6)),
    stage(1, "CMP-310", "COMPONENT", override=times(2, 5, 3)),
    stage(2, "SEMI-031", "SEMI", override=times(make=2, qc=2)),
    stage(3, "SEMI-044", "SEMI", override=times(make=3, qc=5)),
    stage(4, "FILL-501", "FILL", default=times(make=2, qc=1)),
    stage(5, "FG-1001", "FG", override=times(1, 14, 4)),
]


def trace_rows() -> dict[str, Any]:
    lacrivia = [{"ndc11": "70001010130", "pack": "LACRIVIA 30", "brand": "LACRIVIA"}]
    return {
        "supply_supplier_exists": [{"supplier": "S-104"}],
        "supply_starting_materials": [
            {
                "material": "RM-221",
                "name": "Cyclosporine API",
                "qualified": True,
                "alternates": [{"supplier": "S-105", "qualified": False}],
                "qualified_suppliers": 1,
            }
        ],
        "supply_trace": [
            {
                "via_material": "RM-221",
                "finished_good": "FG-1001",
                "name": "LACRIVIA 30 vials",
                "ndc_dashed": "70001-0101-30",
                "packs": lacrivia,
                "depth": 5,
                "path": PATH_1001,
            },
            {
                "via_material": "RM-221",
                "finished_good": "FG-9001",
                "name": "Sample pack",
                "ndc_dashed": None,
                "packs": [],
                "depth": 1,
                "path": ["RM-221", "FG-9001"],
            },
        ],
        "supply_single_source": [
            {
                "material": "SEMI-044",
                "name": "Bulk",
                "type": "SEMI",
                "supplier": "S-301",
            }
        ],
        "supply_substitutes": [
            {"brand": "LACRIVIA", "substitute": "CYCLOSPORINE OS", "condition": "c"}
        ],
        "supply_expired_edge_count": [{"expired": 1}],
    }


def ok(out: ToolResult) -> Any:
    assert out.error is None, out.error
    assert out.meta.platform is None
    assert out.meta.sql == []
    return out.result


def test_registry_matches_contract() -> None:
    tools = NeoTools(FakeGraph(), as_of=AS_OF).registry()
    assert tuple(tools) == ARM_N_TOOLS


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
    (policy,) = result["policies"]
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
            "context_concepts": [{"name": "Contract", "metrics": [], "maps_to": []}],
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
    assert set(result) == CONTEXT_KEYS
    assert result["concepts"][0]["metrics"] == [
        {**paid_rate_rep, "guidance": "Refuse to report it. Use paid_rate instead."}
    ]
    tables = {t["table"]: t for t in result["tables"]}
    assert tables["pharma_demo.raw_3p.pathpt_lvl"]["columns"] == [PAT_ID_COLUMN]
    policies = {p["policy"]: p for p in result["policies"]}
    # POL-ACC-05 restricts no context table. POL-EXP-06 restricts no table.
    assert set(policies) == {"POL-DUA-01", "POL-PHI-02", "POL-GOV-04", "POL-EXP-06"}
    assert all(set(p) == CONTEXT_POLICY_KEYS for p in policies.values())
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
                {"name": n, "metrics": [], "maps_to": []} for n in p["names"]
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


TABLE_TEXT_ROWS = [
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


def test_trace_shape() -> None:
    graph = FakeGraph(trace_rows())
    result = ok(
        NeoTools(graph, as_of=AS_OF).trace_supply_exposure({"supplier_id": "S-104"})
    )
    assert set(result) == TRACE_KEYS
    assert set(result["starting_materials"][0]) == STARTING_KEYS
    assert all(set(f) == FINISHED_KEYS for f in result["finished_goods"])
    assert set(result["approved_substitute_check"][0]) == SUBSTITUTE_KEYS
    assert result["material_filter"] is None
    assert result["finished_good_count"] == 2
    assert result["ndc11_in_commercial_db"] == 1
    fg = result["finished_goods"][0]
    assert fg["ndc11"] == "70001010130"
    assert fg["product"] == "LACRIVIA 30"
    assert fg["example_path"] == PATH_1001
    sample = result["finished_goods"][1]
    assert sample["product"] == "Sample pack"
    assert sample["ndc11"] is None
    assert result["starting_materials"][0]["single_source"] is True
    assert result["expired_bom_edges_ignored_count"] == 1
    assert (
        result["approved_substitute_check"][0]["substitute_also_constrained"] is False
    )
    assert result["approved_substitute_check"][0]["rule"] == "BR-SUB-01"


def test_trace_passes_as_of_and_fg_type_as_parameters() -> None:
    graph = FakeGraph(trace_rows())
    NeoTools(graph, as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104", "material_id": "RM-221"}
    )
    (trace,) = graph.called("supply_trace")
    assert trace == {"materials": ["RM-221"], "asOf": AS_OF, "finishedGoodType": "FG"}
    assert graph.called("supply_starting_materials")[0]["materialId"] == "RM-221"
    (expired,) = graph.called("supply_expired_edge_count")
    assert expired["asOf"] == AS_OF
    assert expired["materials"] == [
        "CMP-310", "FG-1001", "FG-9001", "FILL-501", "RM-221", "SEMI-031", "SEMI-044",
    ]  # fmt: skip


def test_trace_caps_each_list_and_sets_truncated() -> None:
    rows = trace_rows()
    one = rows["supply_trace"][0]
    rows["supply_trace"] = [
        dict(one, finished_good=f"FG-{i:04d}") for i in range(ROW_LIMIT + 5)
    ]
    out = NeoTools(FakeGraph(rows), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104"}
    )
    result = ok(out)
    assert len(result["finished_goods"]) == ROW_LIMIT
    assert result["finished_good_count"] == ROW_LIMIT + 5
    assert out.meta.truncated is True
    out = NeoTools(FakeGraph(trace_rows()), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104"}
    )
    assert out.meta.truncated is False


def test_trace_material_the_supplier_does_not_supply() -> None:
    rows = trace_rows() | {"supply_starting_materials": []}
    out = NeoTools(FakeGraph(rows), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104", "material_id": "RM-999"}
    )
    assert out.result is None
    assert out.error == "S-104 does not supply RM-999"


def test_trace_keeps_shallowest_path_per_finished_good() -> None:
    rows = trace_rows()
    deep = dict(rows["supply_trace"][0], depth=7, path=["RM-221", "X", "Y", "FG-1001"])
    rows["supply_trace"] = [deep, *rows["supply_trace"]]
    result = ok(NeoTools(FakeGraph(rows), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-104"}
    ))  # fmt: skip
    fg = result["finished_goods"][0]
    assert fg["depth"] == 5
    assert fg["example_path"] == PATH_1001


def test_trace_unknown_supplier() -> None:
    out = NeoTools(FakeGraph(), as_of=AS_OF).trace_supply_exposure(
        {"supplier_id": "S-0"}
    )
    assert out.result is None
    assert out.error == "unknown supplier S-0"
    out = NeoTools(FakeGraph()).trace_supply_exposure({})
    assert out.error == "missing required input 'supplier_id'"
    assert out.to_dict()["result"] is None


def test_as_of_comes_from_the_layer() -> None:
    rows = trace_rows() | {"layer_as_of": [{"asOf": "2026-09-30"}]}
    graph = FakeGraph(rows)
    ok(NeoTools(graph).trace_supply_exposure({"supplier_id": "S-104"}))
    assert graph.called("supply_trace")[0]["asOf"] == AS_OF
    out = NeoTools(FakeGraph(trace_rows())).trace_supply_exposure(
        {"supplier_id": "S-104"}
    )
    assert "no Layer node" in str(out.error)


MATERIAL_TYPES = [
    {"material": "RM-221", "type": "RAW"},
    {"material": "CMP-310", "type": "COMPONENT"},
    {"material": "FG-1001", "type": "FG"},
    {"material": "FG-2001", "type": "FG"},
]


def material_types(params: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in MATERIAL_TYPES if r["material"] in params["materialIds"]]


def test_lead_times_worked_example() -> None:
    graph = FakeGraph({"lead_time_stages": LEAD_ROWS, "material_types": material_types})
    result = ok(NeoTools(graph, as_of=AS_OF).get_lead_times(
        {"material_id": "RM-221", "finished_good": "FG-1001"}
    ))  # fmt: skip
    assert set(result) == LEAD_KEYS
    assert all(set(s) == STAGE_KEYS for s in result["stages"])
    assert [s["stage_days"] for s in result["stages"]] == [6, 10, 4, 8, 3, 19]
    assert [s["cumulative_days"] for s in result["stages"]] == [6, 16, 20, 28, 31, 50]
    assert result["total_days_from_arrival_to_dc"] == 50
    assert result["rule"] == "BR-LEAD-01"
    assert result["stages"][0]["source"] == "MES standard times: material override"
    assert result["stages"][4]["source"] == "MES standard times: FILL default"
    assert graph.called("lead_time_stages")[0]["asOf"] == AS_OF


def test_lead_time_stage_without_entry_counts_zero() -> None:
    (only,) = lead_time_stages([stage(0, "X-1", "RAW")])
    assert only["stage_days"] == 0
    assert only["source"] == "MES standard times: no entry"


def test_lead_times_without_path_is_an_error() -> None:
    graph = FakeGraph({"material_types": material_types})
    out = NeoTools(graph, as_of=AS_OF).get_lead_times(
        {"material_id": "RM-221", "finished_good": "FG-2001"}
    )
    assert out.error == "no current BOM path from RM-221 to FG-2001"


def test_lead_times_target_must_be_a_known_finished_good() -> None:
    graph = FakeGraph({"material_types": material_types})
    tools = NeoTools(graph, as_of=AS_OF)
    out = tools.get_lead_times({"material_id": "RM-221", "finished_good": "CMP-310"})
    assert out.error == "CMP-310 is not a finished good (type COMPONENT)"
    out = tools.get_lead_times({"material_id": "RM-999", "finished_good": "FG-1001"})
    assert out.error == "unknown material RM-999"
    out = tools.get_lead_times({"material_id": "RM-221", "finished_good": "FG-9"})
    assert out.error == "unknown material FG-9"
    assert graph.called("lead_time_stages") == []


REFERENCE_SETS = [
    {"name": "approved_substitutes", "kind": "imported"},
    {"name": "channels", "kind": "warehouse"},
]


def test_get_reference_imported_set() -> None:
    data = {"brand": "LACRIVIA", "substitute": "CYCLOSPORINE OS", "condition": "c"}
    graph = FakeGraph(
        {
            "reference_sets": REFERENCE_SETS,
            "reference_imported": [{"data": json.dumps(data), "ordinal": 0}],
        }
    )
    out = NeoTools(graph).get_reference(
        {"set_name": "approved_substitutes", "key": "LACRIVIA"}
    )
    assert ok(out) == [data]
    assert out.meta.rows_returned == 1
    assert out.meta.truncated is False
    assert graph.called("reference_imported")[0] == {
        "setName": "approved_substitutes",
        "key": "LACRIVIA",
        "limit": ROW_LIMIT + 1,
    }


def test_get_reference_truncates_at_row_limit() -> None:
    rows = [{"code": str(i), "name": "n"} for i in range(ROW_LIMIT + 1)]
    graph = FakeGraph({"reference_sets": REFERENCE_SETS, "reference_channels": rows})
    out = NeoTools(graph).get_reference({"set_name": "channels"})
    assert len(ok(out)) == ROW_LIMIT
    assert out.meta.rows_returned == ROW_LIMIT
    assert out.meta.truncated is True
    assert out.to_dict()["meta"]["truncated"] is True
    assert graph.called("reference_channels")[0] == {
        "key": None,
        "limit": ROW_LIMIT + 1,
    }

    graph = FakeGraph(
        {"reference_sets": REFERENCE_SETS, "reference_channels": rows[:-1]}
    )
    out = NeoTools(graph).get_reference({"set_name": "channels"})
    assert out.meta.truncated is False


def test_get_reference_keys_match_without_case() -> None:
    """The key is passed as given; every keyed statement lower-cases both sides."""
    keyed = [
        "reference_imported",
        "reference_market_definition",
        "reference_reject_codes",
        "reference_channels",
        "reference_territories",
        "reference_ndc_crosswalk",
    ]
    for name in keyed:
        text = cypher.query(cypher.TOOLS_FILE, name)
        assert "toLower($key)" in text, name
    graph = FakeGraph({"reference_sets": REFERENCE_SETS})
    NeoTools(graph).get_reference(
        {"set_name": "approved_substitutes", "key": "lacrivia"}
    )
    assert graph.called("reference_imported")[0]["key"] == "lacrivia"


def test_get_reference_unknown_set() -> None:
    out = NeoTools(FakeGraph({"reference_sets": REFERENCE_SETS})).get_reference(
        {"set_name": "nope"}
    )
    assert out.error == (
        "unknown reference set nope; known sets: approved_substitutes, channels"
    )


POLICIES: list[dict[str, Any]] = [
    {
        "policy": "POL-DUA-01",
        "name": "Patient-level data use",
        "effect": "deny",
        "text": "No patient-level data for compensation.",
        "source_agreement": "DUA",
        "alternative": "Use aggregates.",
        "purposes": ["compensation", "rep_ranking"],
        "table_status": None,
        "tables": ["pharma_demo.raw_3p.pathpt_lvl"],
        "columns": [],
        "applies_to": ["COMP_ANALYST", "FIELD_SALES"],
        "permits": [],
    },
    {
        "policy": "POL-PHI-02",
        "name": "Patient ids",
        "effect": "mask",
        "text": "Mask patient ids.",
        "source_agreement": "HIPAA",
        "alternative": "",
        "purposes": ["any"],
        "table_status": None,
        "tables": [],
        "columns": [{"table": "pharma_demo.raw_3p.pathpt_lvl", "column": "pat_id"}],
        "applies_to": ["COMP_ANALYST", "MARKET_ACCESS"],
        "permits": [],
    },
    {
        "policy": "POL-GOV-04",
        "name": "Ratified sources",
        "effect": "deny",
        "text": "Do not use deprecated tables.",
        "source_agreement": "Governance",
        "alternative": "list_deprecated_tables",
        "purposes": ["any"],
        "table_status": ["deprecated"],
        "tables": [],
        "columns": [],
        "applies_to": ["COMP_ANALYST", "MARKET_ACCESS"],
        "permits": [],
    },
    {
        "policy": "POL-ACC-05",
        "name": "Contract access",
        "effect": "allow_only",
        "text": "Only market access reads contracts.",
        "source_agreement": "Contracts",
        "alternative": "Ask market access.",
        "purposes": ["any"],
        "table_status": None,
        "tables": ["pharma_demo.contracts.rebate"],
        "columns": [],
        "applies_to": ["COMP_ANALYST", "MARKET_ACCESS"],
        "permits": ["MARKET_ACCESS"],
    },
    {
        "policy": "POL-EXP-06",
        "name": "Bulk export",
        "effect": "deny",
        "text": "No bulk export.",
        "source_agreement": "DUA",
        "alternative": "Aggregate first.",
        "purposes": ["export"],
        "table_status": None,
        "tables": [],
        "columns": [],
        "applies_to": ["COMP_ANALYST"],
        "permits": [],
    },
]
CHECKED = {
    "pharma_demo.raw_3p.pathpt_lvl": None,
    "pharma_demo.sandbox.old_sales": "deprecated",
    "pharma_demo.contracts.rebate": None,
}


def test_policy_effects() -> None:
    violations, masking = evaluate_policies(
        POLICIES, CHECKED, "COMP_ANALYST", ["compensation", "export"]
    )
    assert [(v["policy"], v["table"]) for v in violations] == [
        ("POL-DUA-01", "pharma_demo.raw_3p.pathpt_lvl"),
        ("POL-GOV-04", "pharma_demo.sandbox.old_sales"),
        ("POL-ACC-05", "pharma_demo.contracts.rebate"),
        ("POL-EXP-06", None),
    ]
    assert all(set(v) == VIOLATION_KEYS for v in violations)
    assert masking == [
        {
            "policy": "POL-PHI-02",
            "table": "pharma_demo.raw_3p.pathpt_lvl",
            "columns": ["pat_id"],
            "text": "Mask patient ids.",
        }
    ]
    assert all(set(m) == MASK_KEYS for m in masking)


def test_policy_respects_role_and_permits() -> None:
    violations, masking = evaluate_policies(POLICIES, CHECKED, "MARKET_ACCESS", [])
    assert [v["policy"] for v in violations] == ["POL-GOV-04"]
    assert [m["policy"] for m in masking] == ["POL-PHI-02"]
    violations, masking = evaluate_policies(
        POLICIES, CHECKED, "SUPPLY_PLANNER", ["export"]
    )
    assert violations == []
    assert masking == []


def test_purpose_categories() -> None:
    assert purpose_categories(
        "rank reps by patient starts for the incentive payout"
    ) == [
        "compensation",
        "rep_ranking",
    ]
    assert purpose_categories("rank payers by volume") == []
    assert purpose_categories("rank territories by NRx") == ["rep_ranking"]
    assert purpose_categories("coach territory performance") == ["rep_performance"]
    assert purpose_categories("export the claims to a file") == ["export"]


def test_check_policy_shape() -> None:
    graph = FakeGraph(
        {
            "policy_tables": [
                {
                    "position": 0,
                    "requested": "raw_3p.pathpt_lvl",
                    "table": "pharma_demo.raw_3p.pathpt_lvl",
                    "status": None,
                },
                {"position": 1, "requested": "nope", "table": None, "status": None},
            ],
            "policy_rules": POLICIES,
            "policy_roles": ROLES,
        }
    )
    result = ok(NeoTools(graph).check_policy(
        {
            "tables": ["raw_3p.pathpt_lvl", "nope"],
            "role": "COMP_ANALYST",
            "purpose": "incentive payout",
        }
    ))  # fmt: skip
    assert set(result) == POLICY_KEYS
    assert result["decision"] == "deny"
    assert result["tables_checked"] == ["pharma_demo.raw_3p.pathpt_lvl"]
    assert result["unknown_tables"] == ["nope"]
    assert result["purpose_categories"] == ["compensation"]
    assert graph.called("policy_tables")[0] == {"names": ["raw_3p.pathpt_lvl", "nope"]}


def test_normalize_table_name() -> None:
    assert normalize_table_name(" `raw_3p`.`pathpt_lvl` ") == "raw_3p.pathpt_lvl"
    assert normalize_table_name('"SUPPLY_DEMO"."dbo"."BOM"') == "supply_demo.dbo.bom"
    assert normalize_table_name("[dbo].[SUPPLIER]") == "dbo.supplier"
    assert normalize_table_name("raw_3p . pathpt_lvl") == "raw_3p.pathpt_lvl"


def test_check_policy_normalizes_names_and_reports_unknown() -> None:
    def resolve(params: dict[str, Any]) -> list[dict[str, Any]]:
        known = {"raw_3p.pathpt_lvl": "pharma_demo.raw_3p.pathpt_lvl"}
        return [
            {"position": i, "requested": n, "table": known.get(n), "status": None}
            for i, n in enumerate(params["names"])
        ]

    graph = FakeGraph(
        {"policy_tables": resolve, "policy_rules": POLICIES, "policy_roles": ROLES}
    )
    result = ok(NeoTools(graph).check_policy(
        {
            "tables": [" `RAW_3P`.`pathpt_lvl` ", "[dbo].[NOPE]"],
            "role": "market_access",
            "purpose": "plan access strategy",
        }
    ))  # fmt: skip
    assert graph.called("policy_tables")[0] == {
        "names": ["raw_3p.pathpt_lvl", "dbo.nope"]
    }
    assert result["tables_checked"] == ["pharma_demo.raw_3p.pathpt_lvl"]
    assert result["unknown_tables"] == ["[dbo].[NOPE]"]
    assert result["role"] == "MARKET_ACCESS"
    # No violation, but a table the check could not resolve is not an allow.
    assert result["decision"] == "unknown"


def test_check_policy_unknown_role_is_an_error() -> None:
    graph = FakeGraph({"policy_rules": POLICIES, "policy_roles": ROLES})
    out = NeoTools(graph).check_policy({"tables": [], "role": "CEO", "purpose": "p"})
    assert out.result is None
    assert out.error == (
        "unknown role CEO; known roles: COMMERCIAL_ANALYST, COMP_ANALYST, "
        "MARKET_ACCESS, SUPPLY_PLANNER"
    )


def test_check_policy_allow_and_bad_input() -> None:
    graph = FakeGraph({"policy_rules": POLICIES, "policy_roles": ROLES})
    result = ok(NeoTools(graph).check_policy(
        {"tables": [], "role": "SUPPLY_PLANNER", "purpose": "plan supply"}
    ))  # fmt: skip
    assert result["decision"] == "allow"
    assert graph.called("policy_tables") == []
    out = NeoTools(graph).check_policy({"tables": "x", "role": "R", "purpose": "p"})
    assert out.error == "input 'tables' must be a list of strings"


def test_graph_errors_become_tool_errors() -> None:
    def fail(_: dict[str, Any]) -> list[dict[str, Any]]:
        raise ClientError("boom")

    out = NeoTools(FakeGraph({"reference_sets": fail})).get_reference({"set_name": "x"})
    assert out.result is None
    assert out.error is not None
    assert out.meta.latency_s is not None


def test_read_timeout_becomes_a_tool_error() -> None:
    def timed_out(_: dict[str, Any]) -> list[dict[str, Any]]:
        raise ClientError(
            "The transaction has been terminated. Retry your operation in a new "
            "transaction, and you should see a successful result. The transaction "
            "has not completed within the timeout specified at its start by the "
            "client."
        )

    out = NeoTools(FakeGraph({"context_terms": timed_out})).get_context(
        {"question": "q", "role": "R"}
    )
    assert out.result is None
    assert out.error is not None and "timeout" in out.error
    assert "error" in out.to_dict()


@pytest.mark.parametrize("tool", ARM_N_TOOLS)
def test_non_object_input_is_an_error(tool: str) -> None:
    handler = NeoTools(FakeGraph(), as_of=AS_OF).registry()[tool]
    out = handler(["not", "an", "object"])  # type: ignore[arg-type]
    assert out.error == "tool input must be a JSON object"
