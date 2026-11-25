"""Fabric SUPPLY_DEMO.dbo tables: materials, BOM, suppliers, POs, DCs, shipments.

Planted anchors:
- The ophthalmic core chain RM-221 > CMP-310 > SEMI-031 > SEMI-044 > FILL-1001 >
  FG-1001 has depth 5. FG-1002 and FG-1003 also sit at depth 5.
- A dedicated chain from CMP-310 reaches FG-3001 to FG-3011 at depth 7. These
  NDCs are not in CORE.PRODUCT.
- An expired edge links CMP-310 into the Oculon bulk SEMI-071. A walk that
  ignores EFF_TO wrongly adds FG-2001 and FG-2002.
- S-104 supplies RM-221 and RM-222. Both feed FG-1001, FG-1002 and FG-1003:
  RM-221 through CMP-310, RM-222 through SEMI-031. Neither feeds Oculon.
- RM-221 has only S-131 as an alternate, and S-131 is not qualified. RM-222 has
  S-130 as a qualified alternate.
- CMP-310 is single-sourced from S-201. CMP-505 feeds FG-2001 and is single-sourced.
- The next open S-104 PO is RM-221, promised 2026-10-07, quantity 4200.
- DC-EAST holds less than safety stock of FG-1001 and FG-1002 on the last three
  snapshots, with at most two days of supply left.
- BOM_FLAT_LEGACY predates S-104 and has no S-104, RM-221 or RM-222 rows.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np

from pharma_data.master import Tables
from pharma_data.spec import AS_OF
from pharma_data.supply_logistics import (
    COMMERCIAL_FGS,
    DC_EAST_COVER,
    DCS,
    PLANTS,
    SAFETY_DAYS,
    WHOLESALERS,
    WHSLR_SPLIT,
    _dc_inventory,
    _plant_material,
    _shipments,
)
from pharma_data.supply_network import (
    COMPONENT_WORDS,
    CORE_EDGES,
    CORE_EXPIRED,
    CORE_MATERIALS,
    DEDICATED_CHAIN,
    EXTRA_CHILDREN_LAMBDA,
    FOREVER,
    FRANCHISE_FG,
    GENERIC_LAYERS,
    N_DEDICATED_FG,
    N_EXTRA_UNQUALIFIED,
    N_GENERIC_EXPIRED,
    N_GENERIC_FG,
    N_GENERIC_KITS,
    N_GENERIC_SINGLE,
    N_GENERIC_SINGLE_ONE_ROW,
    RAW_WORDS,
    _build_bom,
    _date_between,
    _descendants,
)

__all__ = [
    "ANCHOR_SUPPLIERS",
    "COMMERCIAL_FGS",
    "COMPONENT_WORDS",
    "CORE_EDGES",
    "CORE_EXPIRED",
    "CORE_MATERIALS",
    "COUNTRIES",
    "COUNTRY_P",
    "DCS",
    "DC_EAST_COVER",
    "DEDICATED_CHAIN",
    "EXTRA_CHILDREN_LAMBDA",
    "FG_NDC",
    "FOREVER",
    "FRANCHISE_FG",
    "GENERIC_LAYERS",
    "LEGACY_SYNC",
    "NEXT_PO_PROMISED",
    "NEXT_PO_QTY",
    "N_DEDICATED_FG",
    "N_EXTRA_UNQUALIFIED",
    "N_GENERIC_EXPIRED",
    "N_GENERIC_FG",
    "N_GENERIC_KITS",
    "N_GENERIC_SINGLE",
    "N_GENERIC_SINGLE_ONE_ROW",
    "N_SUPPLIERS",
    "PLANTS",
    "RAW_WORDS",
    "SAFETY_DAYS",
    "SUPPLIER_MIDDLE",
    "SUPPLIER_PREFIX",
    "SUPPLIER_SUFFIX",
    "WHOLESALERS",
    "WHSLR_SPLIT",
    "SupplyPlant",
    "build_supply",
]

LEGACY_SYNC = dt.date(2024, 11, 30)
NEXT_PO_PROMISED = dt.date(2026, 10, 7)
NEXT_PO_QTY = 4200

FG_NDC = {
    "FG-1001": "99101-0101-05",
    "FG-1002": "99101-0101-10",
    "FG-1003": "99101-0202-05",
    "FG-2001": "99101-0303-25",
    "FG-2002": "99101-0303-50",
}

# (id, description, type, pack size)
SUPPLIER_PREFIX = (
    "Alder",
    "Apex",
    "Aurora",
    "Bayside",
    "Borealis",
    "Cascade",
    "Cobalt",
    "Crestline",
    "Delta",
    "Everest",
    "Fjord",
    "Granite",
    "Helix",
    "Ironwood",
    "Juniper",
    "Keystone",
    "Lumen",
    "Meridian",
    "Northwind",
    "Orion",
    "Pioneer",
    "Quarry",
    "Redstone",
    "Sapphire",
    "Summit",
    "Tidewater",
    "Unity",
    "Vantage",
    "Westbrook",
    "Zenith",
)
SUPPLIER_MIDDLE = (
    "Pharma",
    "Specialty",
    "Fine",
    "Bio",
    "Packaging",
    "Polymer",
    "Life Science",
    "Process",
)
SUPPLIER_SUFFIX = (
    "Chemicals",
    "Materials",
    "Industries",
    "Solutions",
    "Ingredients",
    "Components",
    "Labs",
    "Trading",
)
COUNTRIES = ("US", "DE", "MX", "IE", "CH", "CA", "IN", "CN", "IT", "JP", "SG", "BE")
COUNTRY_P = (0.4, 0.1, 0.06, 0.06, 0.06, 0.06, 0.07, 0.07, 0.04, 0.03, 0.03, 0.02)
ANCHOR_SUPPLIERS = {
    "S-102": ("Borealis Pharma Chemicals", "DE", 1),
    "S-104": ("Delmar Specialty Chemicals", "IN", 2),
    "S-130": ("Oakridge Chemicals", "US", 2),
    "S-131": ("Pinecrest Chemical Trading", "SG", 2),
    "S-201": ("Meridian Emulsion Sciences", "US", 1),
}
N_SUPPLIERS = 270


@dataclass
class SupplyPlant:
    next_po_id: str = ""
    single_source: list[str] = field(default_factory=list)
    dc_east_dos_target: dict[str, float] = field(default_factory=dict)


def _supplier_table(rng: np.random.Generator) -> dict[str, list[object]]:
    ids = [f"S-{101 + i}" for i in range(N_SUPPLIERS)]
    used = {v[0] for v in ANCHOR_SUPPLIERS.values()}
    names: list[object] = []
    countries: list[object] = []
    tiers: list[object] = []
    for sid in ids:
        if sid in ANCHOR_SUPPLIERS:
            name, country, tier = ANCHOR_SUPPLIERS[sid]
        else:
            while True:
                name = " ".join(
                    (
                        SUPPLIER_PREFIX[int(rng.integers(len(SUPPLIER_PREFIX)))],
                        SUPPLIER_MIDDLE[int(rng.integers(len(SUPPLIER_MIDDLE)))],
                        SUPPLIER_SUFFIX[int(rng.integers(len(SUPPLIER_SUFFIX)))],
                    )
                )
                if name not in used:
                    used.add(name)
                    break
            country = COUNTRIES[int(rng.choice(len(COUNTRIES), p=COUNTRY_P))]
            tier = 1 if rng.random() < 0.7 else 2
        names.append(name)
        countries.append(country)
        tiers.append(tier)
    return {
        "SUPPLIER_ID": list(ids),
        "SUPPLIER_NM": names,
        "COUNTRY": countries,
        "TIER": tiers,
    }


def _supplier_material(
    rng: np.random.Generator,
    purchased: list[str],
    generic_single: list[str],
    supplier_ids: list[str],
) -> list[tuple[str, str, str, str]]:
    """Rows of (supplier, material, qualified, primary)."""
    pool = [s for s in supplier_ids if s not in ("S-104", "S-131")]
    rows: list[tuple[str, str, str, str]] = [
        ("S-104", "RM-221", "Y", "Y"),
        ("S-131", "RM-221", "N", "N"),
        ("S-104", "RM-222", "Y", "Y"),
        ("S-130", "RM-222", "Y", "N"),
        ("S-201", "CMP-310", "Y", "Y"),
    ]
    fixed = {"RM-221", "RM-222", "CMP-310"}
    one_row = set(generic_single[:N_GENERIC_SINGLE_ONE_ROW])
    single = set(generic_single) | {"CMP-505"}
    extra_n = set(
        rng.choice(
            [m for m in purchased if m not in single and m not in fixed],
            size=N_EXTRA_UNQUALIFIED,
            replace=False,
        ).tolist()
    )
    for mat in purchased:
        if mat in fixed:
            continue
        n_q = 1 if mat in single else 2 if rng.random() < 0.52 else 3
        n_n = 0 if mat in one_row else 1 if (mat in single or mat in extra_n) else 0
        picks = rng.choice(len(pool), size=n_q + n_n, replace=False)
        for j, p in enumerate(picks):
            qualified = "Y" if j < n_q else "N"
            primary = "Y" if j == 0 else "N"
            rows.append((pool[int(p)], mat, qualified, primary))
    rows.sort()
    return rows


# (supplier, material, order_dt, promised, actual, qty, status)
type PoRow = tuple[str, str, dt.date, dt.date, dt.date | None, int, str]


def _purchase_orders(
    rng: np.random.Generator, sm_rows: list[tuple[str, str, str, str]]
) -> tuple[list[PoRow], list[PoRow]]:
    """Return (archive rows, current rows) without PO ids.

    Each row is (supplier, material, order_dt, promised, actual, qty, status).
    """
    current: list[PoRow] = []
    archive: list[PoRow] = []
    # S-104 RM-221: 46 closed weekly through 2026-09-30, then 4 open.
    s104_closed: list[tuple[str, str, dt.date, int]] = []
    for i in range(50):
        promised = dt.date(2025, 11, 19) + dt.timedelta(weeks=i)
        qty = NEXT_PO_QTY if promised == NEXT_PO_PROMISED else _po_qty(rng, 4200)
        s104_closed.append(("S-104", "RM-221", promised, qty))
    for i in range(49):
        promised = dt.date(2025, 11, 21) + dt.timedelta(weeks=i)
        if promised > AS_OF:
            promised += dt.timedelta(weeks=1)
        s104_closed.append(("S-104", "RM-222", promised, _po_qty(rng, 800)))
    closed_idx = [i for i, r in enumerate(s104_closed) if r[2] <= AS_OF]
    late_pool = [i for i in closed_idx if s104_closed[i][2] <= dt.date(2026, 9, 15)]
    late = set(rng.choice(late_pool, size=29, replace=False).tolist())
    for i, (sup, mat, promised, qty) in enumerate(s104_closed):
        order = promised - dt.timedelta(days=35)
        if promised > AS_OF:
            current.append((sup, mat, order, promised, None, qty, "OPEN"))
            continue
        if i in late:
            delay = int(rng.integers(1, 10))
            delay = min(delay, (AS_OF - promised).days)
        else:
            delay = -int(rng.integers(0, 4))
        actual = promised + dt.timedelta(days=delay)
        current.append((sup, mat, order, promised, actual, qty, "CLOSED"))
    # S-201 CMP-310: 50 closed, 4 open.
    for i in range(54):
        promised = dt.date(2025, 10, 20) + dt.timedelta(weeks=i)
        order = promised - dt.timedelta(days=21)
        qty = _po_qty(rng, 2000)
        if promised > AS_OF:
            current.append(("S-201", "CMP-310", order, promised, None, qty, "OPEN"))
            continue
        delay = int(rng.integers(1, 6)) if rng.random() < 0.15 else 0
        actual = min(promised + dt.timedelta(days=delay), AS_OF)
        current.append(("S-201", "CMP-310", order, promised, actual, qty, "CLOSED"))
    # S-130 RM-222: 11 closed monthly, 1 open.
    for i in range(12):
        promised = dt.date(2025, 10, 20) + dt.timedelta(days=30 * i)
        if promised <= AS_OF < promised + dt.timedelta(days=30):
            promised = dt.date(2026, 10, 20)
        order = promised - dt.timedelta(days=30)
        qty = _po_qty(rng, 400)
        if promised > AS_OF:
            current.append(("S-130", "RM-222", order, promised, None, qty, "OPEN"))
        else:
            current.append(
                ("S-130", "RM-222", order, promised, promised, qty, "CLOSED")
            )
    # Archive: August and September 2025.
    for mat, n in (("RM-221", 9), ("RM-222", 9)):
        for i in range(n):
            order = dt.date(2025, 8, 1) + dt.timedelta(
                days=6 * i + int(rng.integers(3))
            )
            promised = order + dt.timedelta(days=35)
            delay = int(rng.integers(-2, 6))
            actual = promised + dt.timedelta(days=delay)
            archive.append(
                ("S-104", mat, order, promised, actual, _po_qty(rng, 4000), "CLOSED")
            )
    for i in range(3):
        order = dt.date(2025, 8, 5) + dt.timedelta(days=20 * i)
        promised = order + dt.timedelta(days=30)
        archive.append(
            ("S-130", "RM-222", order, promised, promised, _po_qty(rng, 400), "CLOSED")
        )

    anchored = {"RM-221", "RM-222", "CMP-310"}
    primaries = [(s, m) for s, m, q, p in sm_rows if p == "Y" and m not in anchored]
    start, end = dt.date(2025, 10, 1), dt.date(2026, 9, 29)
    for sup, mat in primaries:
        for _ in range(int(rng.poisson(2.6))):
            current.append(_generic_po(rng, sup, mat, start, end))
        if rng.random() < 0.28:
            row = _generic_po(rng, sup, mat, dt.date(2025, 8, 1), dt.date(2025, 9, 30))
            if row[4] is not None:
                archive.append((*row[:6], "CLOSED"))
    archive.sort(key=lambda r: (r[2], r[0], r[1], r[3]))
    current.sort(key=lambda r: (r[2], r[0], r[1], r[3]))
    return archive, current


def _generic_po(
    rng: np.random.Generator, sup: str, mat: str, lo: dt.date, hi: dt.date
) -> PoRow:
    order = _date_between(rng, lo, hi)
    promised = order + dt.timedelta(days=int(rng.integers(14, 61)))
    if rng.random() < 0.25:
        delay = int(rng.integers(1, 13))
    else:
        delay = -int(rng.integers(0, 4))
    actual = promised + dt.timedelta(days=delay)
    qty = int(rng.integers(2, 200)) * 50
    if actual <= AS_OF:
        return (sup, mat, order, promised, actual, qty, "CLOSED")
    return (sup, mat, order, promised, None, qty, "OPEN")


def _po_qty(rng: np.random.Generator, base: int) -> int:
    return round(base * float(rng.uniform(0.85, 1.15)) / 100.0) * 100


def _po_columns(rows: list[PoRow], first_id: int) -> dict[str, list[object]]:
    return {
        "PO_ID": [f"PO{first_id + i:06d}" for i in range(len(rows))],
        "SUPPLIER_ID": [r[0] for r in rows],
        "MATERIAL_ID": [r[1] for r in rows],
        "ORDER_DT": [r[2] for r in rows],
        "PROMISED_SHIP_DT": [r[3] for r in rows],
        "ACTUAL_SHIP_DT": [r[4] for r in rows],
        "QTY": [r[5] for r in rows],
        "STATUS": [r[6] for r in rows],
    }


def build_supply(
    rng: np.random.Generator, regional: dict[tuple[str, str], np.ndarray]
) -> tuple[Tables, SupplyPlant]:
    plant = SupplyPlant()
    bom, layers = _build_bom(rng)
    mat_typ = {m[0]: m[2] for m in bom.materials}
    purchased = sorted(
        m for m, t in mat_typ.items() if t in ("RAW", "COMPONENT", "KIT")
    )
    made = sorted(m for m, t in mat_typ.items() if t not in ("RAW", "COMPONENT", "KIT"))
    current = [(p, c) for p, c, _, _, e in bom.edges if e >= AS_OF]
    has_parent = {c for _, c in current}
    deep = [m for m in layers[-1] + layers[-2] if m in has_parent]
    generic_single = sorted(
        rng.choice(deep, size=N_GENERIC_SINGLE, replace=False).tolist()
    )
    plant.single_source = sorted([*generic_single, "CMP-310", "RM-221", "CMP-505"])

    suppliers = _supplier_table(rng)
    supplier_ids = [str(s) for s in suppliers["SUPPLIER_ID"]]
    sm_rows = _supplier_material(rng, purchased, generic_single, supplier_ids)
    archive_rows, current_rows = _purchase_orders(rng, sm_rows)
    archive = _po_columns(archive_rows, 1)
    orders = _po_columns(current_rows, len(archive_rows) + 1)
    for i, row in enumerate(current_rows):
        if row[0] == "S-104" and row[1] == "RM-221" and row[3] == NEXT_PO_PROMISED:
            plant.next_po_id = str(orders["PO_ID"][i])

    # Legacy flat BOM: commercial FGs, the dedicated FGs and a sample of generic FGs.
    legacy_rows: list[tuple[str, str, str]] = []
    primary = {m: s for s, m, q, p in sm_rows if p == "Y"}
    fg_sample = [*COMMERCIAL_FGS, *(f"FG-{3001 + i}" for i in range(N_DEDICATED_FG))]
    fg_sample += sorted(rng.choice(layers[0], size=20, replace=False).tolist())
    for fg in fg_sample:
        for comp in sorted(_descendants(current, fg)):
            if comp not in primary or comp in ("RM-221", "RM-222"):
                continue
            if primary[comp] == "S-104":
                continue
            legacy_rows.append((fg, comp, primary[comp]))

    ships = _shipments(rng, regional)
    inventory = _dc_inventory(rng, ships)
    plant.dc_east_dos_target = {k: v[-1] for k, v in DC_EAST_COVER.items()}

    xref_ids = [*COMMERCIAL_FGS, *(f"FG-{3001 + i}" for i in range(80))]
    xref_ndc = [FG_NDC[f] for f in COMMERCIAL_FGS]
    for i in range(80):
        xref_ndc.append(f"99101-{4001 + i:04d}-{int(rng.integers(10, 100)):02d}")

    materials = sorted(bom.materials, key=lambda m: m[0])
    edges = sorted(bom.edges, key=lambda e: (e[0], e[1], e[3]))
    tables: Tables = {
        "dbo.MATERIAL": {
            "MATERIAL_ID": [m[0] for m in materials],
            "MATERIAL_DESC": [m[1] for m in materials],
            "MATERIAL_TYP": [m[2] for m in materials],
            "PACK_SZ": [m[3] for m in materials],
        },
        "dbo.BOM": {
            "PARENT_MATERIAL_ID": [e[0] for e in edges],
            "CHILD_MATERIAL_ID": [e[1] for e in edges],
            "QTY_PER": [e[2] for e in edges],
            "EFF_FROM": [e[3] for e in edges],
            "EFF_TO": [e[4] for e in edges],
        },
        "dbo.BOM_FLAT_LEGACY": {
            "FG_MATERIAL_ID": [r[0] for r in legacy_rows],
            "COMPONENT_MATERIAL_ID": [r[1] for r in legacy_rows],
            "SUPPLIER_ID": [r[2] for r in legacy_rows],
            "LAST_SYNC_DT": [LEGACY_SYNC] * len(legacy_rows),
        },
        "dbo.SUPPLIER": suppliers,
        "dbo.SUPPLIER_MATERIAL": {
            "SUPPLIER_ID": [r[0] for r in sm_rows],
            "MATERIAL_ID": [r[1] for r in sm_rows],
            "QUALIFIED_FLG": [r[2] for r in sm_rows],
            "PRIMARY_FLG": [r[3] for r in sm_rows],
        },
        "dbo.PLANT": {
            "PLANT_ID": [p[0] for p in PLANTS],
            "PLANT_NM": [p[1] for p in PLANTS],
            "COUNTRY": [p[2] for p in PLANTS],
        },
        "dbo.PLANT_MATERIAL": _plant_material(rng, made),
        "dbo.MATERIAL_NDC_XREF": {"MATERIAL_ID": xref_ids, "NDC": xref_ndc},
        "dbo.PURCH_ORD": orders,
        "dbo.PURCH_ORD_ARCHIVE": archive,
        "dbo.DC": {
            "DC_ID": [d[0] for d in DCS],
            "DC_NM": [d[1] for d in DCS],
            "REGION": [d[2] for d in DCS],
        },
        "dbo.DC_INV": inventory,
        "dbo.WHSLR": {
            "WHSLR_ID": [w[0] for w in WHOLESALERS],
            "WHSLR_NM": [w[1] for w in WHOLESALERS],
            "REGION": [w[2] for w in WHOLESALERS],
        },
        "dbo.WHSLR_SHIP": ships,
    }
    return tables, plant
