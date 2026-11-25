"""Input rows and expected envelopes for arm N tool tests."""

from __future__ import annotations

from typing import Any

from pharma_semantic.shared.tool_contract import ToolResult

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
