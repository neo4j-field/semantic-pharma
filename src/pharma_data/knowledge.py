"""Off-warehouse knowledge files written to data/knowledge/ as JSON lists.

Field names follow the original business_rules.yaml. The prior decision record
is built from the generated data, so Q14 can check it against the warehouse.
"""

from __future__ import annotations

from collections import defaultdict

import numpy as np

from pharma_data.demand import WINDOW_WEEK, Weekly
from pharma_data.master import (
    CYCOS,
    LAC5,
    LAC10,
    PRODUCTS,
    STATES_CENTRAL,
    STATES_EAST,
    STATES_WEST,
    Geography,
    Prescribers,
)
from pharma_data.supply import NEXT_PO_PROMISED

Record = dict[str, object]

SUPPLY_CONTRACTS: tuple[Record, ...] = (
    {
        "account_id": "AC00038",
        "account": "Oak Hollow Health System",
        "tier": "A",
        "expires": "2027-06-30",
    },
    {
        "account_id": "AC00117",
        "account": "Northfield Health System",
        "tier": "A",
        "expires": "2027-03-31",
    },
    {
        "account_id": "AC00001",
        "account": "Clearview Health System",
        "tier": "B",
        "expires": "2026-12-31",
    },
    {
        "account_id": "AC00059",
        "account": "Riverbend Health System",
        "tier": "A",
        "expires": "2027-09-30",
    },
    {
        "account_id": "AC00138",
        "account": "Sunridge Health System",
        "tier": "B",
        "expires": "2027-01-31",
    },
)
DC_SERVICE_REGIONS: tuple[Record, ...] = (
    {"dc_id": "DC-EAST", "states": list(STATES_EAST)},
    {"dc_id": "DC-CENTRAL", "states": list(STATES_CENTRAL)},
    {"dc_id": "DC-WEST", "states": list(STATES_WEST)},
)
APPROVED_SUBSTITUTES: tuple[Record, ...] = (
    {
        "brand": "LACRIVIA",
        "substitute": "CYCLOSPORINE OS",
        "condition": "unless constrained by the same supply issue",
    },
    {
        "brand": "OCULON",
        "substitute": None,
        "condition": "no approved company substitute",
    },
)
LIST_PRICES: tuple[Record, ...] = (
    {
        "ndc11": "99101010105",
        "product": "LACRIVIA 0.1% 5 mL",
        "list_price_usd": 420,
    },
    {
        "ndc11": "99101010110",
        "product": "LACRIVIA 0.1% 10 mL",
        "list_price_usd": 780,
    },
    {
        "ndc11": "99101020205",
        "product": "CYCLOSPORINE OS 0.05% 5 mL",
        "list_price_usd": 160,
    },
    {
        "ndc11": "99101030325",
        "product": "OCULON 0.005% 2.5 mL",
        "list_price_usd": 290,
    },
    {
        "ndc11": "99101030350",
        "product": "OCULON 0.005% 5 mL",
        "list_price_usd": 520,
    },
)
_STERILITY = "QC release incl. 14-day sterility test; 4 days to DC"


def _sterile_fg(fg: str) -> Record:
    return {
        "scope": "material",
        "material_id": fg,
        "make_days": 1,
        "qc_days": 14,
        "transit_days": 4,
        "note": _STERILITY,
    }


LEAD_TIMES: tuple[Record, ...] = (
    {"scope": "default", "material_typ": "RAW", "transit_days": 7},
    {
        "scope": "default",
        "material_typ": "COMPONENT",
        "make_days": 4,
        "qc_days": 3,
        "transit_days": 3,
    },
    {
        "scope": "default",
        "material_typ": "INTERMEDIATE",
        "make_days": 3,
        "qc_days": 2,
    },
    {"scope": "default", "material_typ": "SEMI", "make_days": 3, "qc_days": 4},
    {"scope": "default", "material_typ": "FILL", "make_days": 2, "qc_days": 1},
    {"scope": "default", "material_typ": "KIT", "make_days": 1},
    {
        "scope": "default",
        "material_typ": "FG",
        "make_days": 1,
        "qc_days": 7,
        "transit_days": 4,
    },
    {
        "scope": "material",
        "material_id": "RM-221",
        "transit_days": 6,
        "note": "ocean + road from S-104 (IN) to the S-201 premix site",
    },
    {
        "scope": "material",
        "material_id": "CMP-310",
        "make_days": 5,
        "qc_days": 3,
        "transit_days": 2,
        "note": "made by S-201, shipped to PL-01",
    },
    {"scope": "material", "material_id": "SEMI-031", "make_days": 2, "qc_days": 2},
    {"scope": "material", "material_id": "SEMI-044", "make_days": 3, "qc_days": 5},
    {"scope": "material", "material_id": "SEMI-045", "make_days": 3, "qc_days": 5},
    *(
        _sterile_fg(fg)
        for fg in ("FG-1001", "FG-1002", "FG-1003", "FG-2001", "FG-2002")
    ),
)
PRIOR_DECISION_TS = "2026-09-28T16:42:00Z"
N_PRIOR_CUSTOMERS = 5


def top_level_account(geo: Geography) -> list[int]:
    """Index of each account's top-level account under BR-CUST-01."""
    index = {a: i for i, a in enumerate(geo.account_id)}
    top: list[int] = []
    for i in range(len(geo.account_id)):
        j = i
        while (parent := geo.parent[j]) is not None:
            j = index[parent]
        top.append(j)
    return top


def _prior_customers(weekly: Weekly, pres: Prescribers, geo: Geography) -> list[str]:
    top = top_level_account(geo)
    mask = (weekly.week >= WINDOW_WEEK) & np.isin(weekly.ndc, (LAC5, LAC10, CYCOS))
    by_top: dict[int, int] = defaultdict(int)
    for p, q in zip(weekly.pres[mask], weekly.trx[mask], strict=True):
        by_top[top[int(pres.account_idx[int(p)])]] += int(q)
    ranked = sorted(by_top.items(), key=lambda kv: (-kv[1], geo.account_id[kv[0]]))
    return [geo.account_nm[i] for i, _ in ranked[:N_PRIOR_CUSTOMERS]]


def build_knowledge(
    weekly: Weekly, pres: Prescribers, geo: Geography, next_po_id: str
) -> dict[str, list[Record]]:
    products = [PRODUCTS[i].label for i in (LAC5, LAC10, CYCOS)]
    customers = _prior_customers(weekly, pres, geo)
    decision: Record = {
        "id": "DEC-0001",
        "question": (
            "Which customers are exposed if supplier S-104 misses its next ship date?"
        ),
        "answer": (
            f"S-104's next open PO {next_po_id} for RM-221 is promised "
            f"{NEXT_PO_PROMISED.isoformat()}. A miss exposes "
            f"{', '.join(products)}. The largest exposed customers are "
            f"{', '.join(customers)}."
        ),
        "role": "SUPPLY_PLANNER",
        "agent": "supply-agent",
        "ts": PRIOR_DECISION_TS,
        "supplier": "S-104",
        "next_ship_date": NEXT_PO_PROMISED.isoformat(),
        "po_id": next_po_id,
        "products": products,
        "customers": customers,
    }
    return {
        "supply_contracts": [dict(r) for r in SUPPLY_CONTRACTS],
        "dc_service_regions": [dict(r) for r in DC_SERVICE_REGIONS],
        "list_prices": [dict(r) for r in LIST_PRICES],
        "lead_times": [dict(r) for r in LEAD_TIMES],
        "approved_substitutes": [dict(r) for r in APPROVED_SUBSTITUTES],
        "prior_decisions": [decision],
    }
