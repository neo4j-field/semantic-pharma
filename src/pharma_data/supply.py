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
import itertools
from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

import numpy as np

from pharma_data.master import Tables
from pharma_data.spec import AS_OF, week_ends

FOREVER = dt.date(9999, 12, 31)
LEGACY_SYNC = dt.date(2024, 11, 30)
NEXT_PO_PROMISED = dt.date(2026, 10, 7)
NEXT_PO_QTY = 4200

PLANTS = (
    ("PL-01", "Riverside Sterile Operations", "US"),
    ("PL-02", "Lakeview Ophthalmics Plant", "US"),
    ("PL-03", "Harborside Solutions Plant", "US"),
    ("PL-04", "Kilbride Sterile Plant", "IE"),
)
DCS = (
    ("DC-EAST", "East Distribution Center", "EAST"),
    ("DC-CENTRAL", "Central Distribution Center", "CENTRAL"),
    ("DC-WEST", "West Distribution Center", "WEST"),
)
WHOLESALERS = (
    ("W-01", "Keystone Drug Distributors", "EAST"),
    ("W-02", "Atlas Pharma Supply", "EAST"),
    ("W-03", "Bridgeport Wholesale Drug", "CENTRAL"),
    ("W-04", "Heartland Rx Distribution", "CENTRAL"),
    ("W-05", "Pacific Crest Pharma", "WEST"),
)
WHSLR_SPLIT = {"W-01": 0.55, "W-02": 0.45, "W-03": 0.5, "W-04": 0.5, "W-05": 1.0}
COMMERCIAL_FGS = ("FG-1001", "FG-1002", "FG-1003", "FG-2001", "FG-2002")
FG_NDC = {
    "FG-1001": "99101-0101-05",
    "FG-1002": "99101-0101-10",
    "FG-1003": "99101-0202-05",
    "FG-2001": "99101-0303-25",
    "FG-2002": "99101-0303-50",
}

# (id, description, type, pack size)
CORE_MATERIALS: tuple[tuple[str, str, str, str | None], ...] = (
    ("RM-221", "Polysorbate 80 NF, low-peroxide", "RAW", "25 kg"),
    ("RM-222", "Benzalkonium chloride 50%", "RAW", "5 L"),
    ("RM-230", "Cyclosporine USP, micronized", "RAW", "1 kg"),
    ("RM-231", "Castor oil USP", "RAW", "200 L"),
    ("RM-232", "Glycerin USP", "RAW", "200 L"),
    ("RM-240", "Latanoprost API", "RAW", "10 g"),
    ("RM-241", "Sodium phosphate buffer salts", "RAW", "25 kg"),
    ("RM-250", "Carbomer copolymer type A", "RAW", "10 kg"),
    ("CMP-310", "Emulsifier premix (PS80/castor oil)", "COMPONENT", "200 L"),
    ("CMP-501", "Dropper bottle LDPE 5 mL", "COMPONENT", "1000 ea"),
    ("CMP-505", "Dropper bottle LDPE 2.5 mL", "COMPONENT", "1000 ea"),
    ("CMP-510", "Dropper bottle LDPE 10 mL", "COMPONENT", "1000 ea"),
    ("SEMI-031", "Cyclosporine emulsion concentrate", "SEMI", "200 L"),
    ("SEMI-044", "Cyclosporine 0.1% bulk emulsion", "SEMI", "500 L"),
    ("SEMI-045", "Cyclosporine 0.05% bulk emulsion", "SEMI", "500 L"),
    ("SEMI-071", "Latanoprost 0.005% bulk solution", "SEMI", "500 L"),
    ("FILL-1001", "Lacrivia 5 mL filled bottle (unlabeled)", "FILL", "5 mL"),
    ("FILL-1002", "Lacrivia 10 mL filled bottle (unlabeled)", "FILL", "10 mL"),
    ("FILL-1003", "Cyclosporine 0.05% 5 mL filled bottle (unlabeled)", "FILL", "5 mL"),
    ("FILL-2001", "Oculon 2.5 mL filled bottle (unlabeled)", "FILL", "2.5 mL"),
    ("FILL-2002", "Oculon 5 mL filled bottle (unlabeled)", "FILL", "5 mL"),
    ("KIT-100", "Ophthalmic pack kit (label, carton, leaflet)", "KIT", "1 ea"),
    ("FG-1001", "Lacrivia 0.1% ophthalmic emulsion 5 mL", "FG", "5 mL"),
    ("FG-1002", "Lacrivia 0.1% ophthalmic emulsion 10 mL", "FG", "10 mL"),
    ("FG-1003", "Cyclosporine 0.05% ophthalmic emulsion 5 mL", "FG", "5 mL"),
    ("FG-2001", "Oculon 0.005% ophthalmic solution 2.5 mL", "FG", "2.5 mL"),
    ("FG-2002", "Oculon 0.005% ophthalmic solution 5 mL", "FG", "5 mL"),
)
# (parent, child, qty per)
CORE_EDGES: tuple[tuple[str, str, str], ...] = (
    ("FG-1001", "FILL-1001", "1"),
    ("FG-1001", "KIT-100", "1"),
    ("FG-1002", "FILL-1002", "1"),
    ("FG-1002", "KIT-100", "1"),
    ("FG-1003", "FILL-1003", "1"),
    ("FG-1003", "KIT-100", "1"),
    ("FG-2001", "FILL-2001", "1"),
    ("FG-2001", "KIT-100", "1"),
    ("FG-2002", "FILL-2002", "1"),
    ("FG-2002", "KIT-100", "1"),
    ("FILL-1001", "SEMI-044", "0.005"),
    ("FILL-1001", "CMP-501", "1"),
    ("FILL-1002", "SEMI-044", "0.01"),
    ("FILL-1002", "CMP-510", "1"),
    ("FILL-1003", "SEMI-045", "0.005"),
    ("FILL-1003", "CMP-501", "1"),
    ("FILL-2001", "SEMI-071", "0.0025"),
    ("FILL-2001", "CMP-505", "1"),
    ("FILL-2002", "SEMI-071", "0.005"),
    ("FILL-2002", "CMP-501", "1"),
    ("SEMI-044", "SEMI-031", "0.25"),
    ("SEMI-044", "RM-232", "0.02"),
    ("SEMI-044", "RM-241", "0.01"),
    ("SEMI-045", "SEMI-031", "0.125"),
    ("SEMI-045", "RM-232", "0.02"),
    ("SEMI-045", "RM-241", "0.01"),
    ("SEMI-031", "CMP-310", "0.4"),
    ("SEMI-031", "RM-230", "0.004"),
    ("CMP-310", "RM-221", "0.35"),
    ("CMP-310", "RM-231", "0.65"),
    ("SEMI-031", "RM-222", "0.0002"),
    ("SEMI-071", "RM-240", "0.00005"),
    ("SEMI-071", "RM-241", "0.01"),
    ("SEMI-071", "RM-250", "0.002"),
)
# Expired edges: (parent, child, qty, eff_from, eff_to)
CORE_EXPIRED: tuple[tuple[str, str, str, dt.date, dt.date], ...] = (
    ("SEMI-071", "CMP-310", "0.05", dt.date(2021, 1, 1), dt.date(2025, 3, 31)),
    ("SEMI-044", "RM-250", "0.002", dt.date(2020, 1, 1), dt.date(2024, 6, 30)),
)
DEDICATED_CHAIN = ("INT-0901", "INT-0902", "SEMI-0901", "SEMI-0902")
N_DEDICATED_FG = 11
N_GENERIC_FG = 69
GENERIC_LAYERS: tuple[tuple[str, int], ...] = (
    ("FILL", 120),
    ("SEMI", 200),
    ("SEMI", 200),
    ("INTERMEDIATE", 200),
    ("INTERMEDIATE", 200),
    ("INTERMEDIATE", 150),
    ("INTERMEDIATE", 120),
    ("COMPONENT", 450),
    ("RAW", 1640),
)
N_GENERIC_KITS = 20
EXTRA_CHILDREN_LAMBDA = 2.15
N_GENERIC_EXPIRED = 240
N_GENERIC_SINGLE = 21
N_GENERIC_SINGLE_ONE_ROW = 6
N_EXTRA_UNQUALIFIED = 35

FRANCHISE_FG = (
    "Multipurpose lens solution {n} 360 mL",
    "Hydrogen peroxide lens care {n} 300 mL",
    "Sodium hyaluronate 1% viscoelastic {n} 0.85 mL",
    "Dispersive viscoelastic {n} 0.5 mL",
    "Ocular vitamin softgels {n} 60 ct",
    "Omega-3 eye health capsules {n} 90 ct",
    "Rewetting drops {n} 15 mL",
)
RAW_WORDS = (
    "Sodium chloride",
    "Boric acid",
    "Edetate disodium",
    "Hypromellose",
    "Polyvinyl alcohol",
    "Povidone K30",
    "Sodium citrate",
    "Trehalose",
    "Tromethamine",
    "Mannitol",
    "Sorbitol",
    "Hyaluronic acid",
    "Vitamin E acetate",
    "Fish oil concentrate",
    "Lutein ester",
    "Zinc oxide",
    "Purified water",
    "Gelatin",
    "Poloxamer 407",
    "Hydrochloric acid",
)
COMPONENT_WORDS = (
    "Vial",
    "Dropper tip",
    "Screw cap",
    "Tamper band",
    "Carton",
    "Leaflet",
    "Label stock",
    "Blister foil",
    "Syringe barrel",
    "Plunger stopper",
    "Bottle HDPE",
    "Lens case",
)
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


@dataclass
class _Bom:
    materials: list[tuple[str, str, str, str | None]] = field(default_factory=list)
    edges: list[tuple[str, str, Decimal, dt.date, dt.date]] = field(
        default_factory=list
    )
    layer_of: dict[str, int] = field(default_factory=dict)


def _date_between(rng: np.random.Generator, lo: dt.date, hi: dt.date) -> dt.date:
    return lo + dt.timedelta(days=int(rng.integers((hi - lo).days + 1)))


def _qty(rng: np.random.Generator) -> Decimal:
    value = float(rng.lognormal(-1.0, 1.2))
    return Decimal(f"{min(value, 999.0):.6f}")


def _dec(text: str) -> Decimal:
    return Decimal(text).quantize(Decimal("0.000001"))


def _build_bom(rng: np.random.Generator) -> tuple[_Bom, list[list[str]]]:
    bom = _Bom()
    bom.materials.extend(CORE_MATERIALS)
    current_from = (dt.date(2019, 1, 1), dt.date(2025, 6, 30))
    for parent, child, qty in CORE_EDGES:
        eff = _date_between(rng, *current_from)
        bom.edges.append((parent, child, _dec(qty), eff, FOREVER))
    for parent, child, qty, eff_from, eff_to in CORE_EXPIRED:
        bom.edges.append((parent, child, _dec(qty), eff_from, eff_to))

    kits = [f"KIT-{101 + i}" for i in range(N_GENERIC_KITS)]
    for kit in kits:
        bom.materials.append((kit, "Pack kit (label, carton, insert)", "KIT", "1 ea"))

    # Dedicated chain from CMP-310 to FG-3001..FG-3011, depth 7 from RM-221.
    chain_desc = (
        ("INT-0901", "Surfactant blend intermediate", "INTERMEDIATE", "200 L"),
        ("INT-0902", "Conditioned surfactant intermediate", "INTERMEDIATE", "200 L"),
        ("SEMI-0901", "Lens care base solution", "SEMI", "1000 L"),
        ("SEMI-0902", "Lens care buffered bulk", "SEMI", "1000 L"),
    )
    bom.materials.extend(chain_desc)
    chain = ("CMP-310", *DEDICATED_CHAIN)
    for child, parent in itertools.pairwise(chain):
        eff = _date_between(rng, *current_from)
        bom.edges.append((parent, child, _qty(rng), eff, FOREVER))
    fg_ids: list[str] = []
    for i in range(N_DEDICATED_FG + N_GENERIC_FG):
        fg = f"FG-{3001 + i}"
        fg_ids.append(fg)
        template = FRANCHISE_FG[i % len(FRANCHISE_FG)]
        desc = template.format(n=f"{chr(65 + i // len(FRANCHISE_FG))}")
        pack = desc.rsplit(" ", 2)[-2] + " " + desc.rsplit(" ", 1)[-1]
        bom.materials.append((fg, desc.replace(" " + pack, ""), "FG", pack))
        kit = kits[int(rng.integers(len(kits)))]
        bom.edges.append(
            (fg, kit, _dec("1"), _date_between(rng, *current_from), FOREVER)
        )
    for i in range(N_DEDICATED_FG):
        fill = f"FILL-{4001 + i}"
        bom.materials.append((fill, f"Lens care filled unit {i + 1}", "FILL", None))
        eff = _date_between(rng, *current_from)
        bom.edges.append((fill, DEDICATED_CHAIN[-1], _qty(rng), eff, FOREVER))
        bom.edges.append((fg_ids[i], fill, _dec("1"), eff, FOREVER))

    # Generic layered DAG for FG-3012 onward.
    layers: list[list[str]] = [fg_ids[N_DEDICATED_FG:]]
    counters = {"FILL": 5001, "SEMI": 1001, "INTERMEDIATE": 1001}
    counters |= {"COMPONENT": 1001, "RAW": 1001}
    prefix = {
        "FILL": "FILL",
        "SEMI": "SEMI",
        "INTERMEDIATE": "INT",
        "COMPONENT": "CMP",
        "RAW": "RM",
    }
    for typ, count in GENERIC_LAYERS:
        ids = []
        for _ in range(count):
            mid = f"{prefix[typ]}-{counters[typ]:04d}"
            counters[typ] += 1
            ids.append(mid)
            bom.materials.append((mid, *_generic_desc(rng, typ, mid)))
        layers.append(ids)
    for k, ids in enumerate(layers):
        for mid in ids:
            bom.layer_of[mid] = k
    pairs: set[tuple[str, str]] = set()

    def add_edge(parent: str, child: str) -> None:
        if (parent, child) in pairs:
            return
        pairs.add((parent, child))
        eff = _date_between(rng, *current_from)
        bom.edges.append((parent, child, _qty(rng), eff, FOREVER))

    for k in range(1, len(layers)):
        for mid in layers[k]:
            if k == 1 or rng.random() < 0.6:
                src = k - 1
            else:
                src = int(rng.integers(max(0, k - 4), k - 1))
            parents = layers[src]
            add_edge(parents[int(rng.integers(len(parents)))], mid)
    deepest = len(layers) - 1
    for k in range(deepest):
        for mid in layers[k]:
            for _ in range(int(rng.poisson(EXTRA_CHILDREN_LAMBDA))):
                if k + 1 == deepest or rng.random() < 0.75:
                    tgt = k + 1
                else:
                    tgt = int(rng.integers(k + 2, deepest + 1))
                pool = layers[tgt]
                add_edge(mid, pool[int(rng.integers(len(pool)))])
    expired_keys: set[tuple[str, str, dt.date]] = set()
    for _ in range(N_GENERIC_EXPIRED):
        k = int(rng.integers(deepest))
        parent = layers[k][int(rng.integers(len(layers[k])))]
        child = layers[k + 1][int(rng.integers(len(layers[k + 1])))]
        eff_from = _date_between(rng, dt.date(2017, 1, 1), dt.date(2018, 12, 31))
        eff_to = _date_between(rng, dt.date(2022, 1, 1), dt.date(2025, 8, 31))
        expired_qty = _qty(rng)
        if (parent, child, eff_from) in expired_keys:
            continue
        expired_keys.add((parent, child, eff_from))
        bom.edges.append((parent, child, expired_qty, eff_from, eff_to))
    return bom, layers


def _generic_desc(
    rng: np.random.Generator, typ: str, mid: str
) -> tuple[str, str, str | None]:
    num = mid.split("-")[1]
    if typ == "RAW":
        word = RAW_WORDS[int(rng.integers(len(RAW_WORDS)))]
        pack = ("25 kg", "50 kg", "200 L", "1 kg", "10 kg")[int(rng.integers(5))]
        return f"{word} grade {num}", typ, pack
    if typ == "COMPONENT":
        word = COMPONENT_WORDS[int(rng.integers(len(COMPONENT_WORDS)))]
        return f"{word} {num}", typ, "1000 ea"
    if typ == "INTERMEDIATE":
        return f"Process intermediate {num}", typ, "200 L"
    if typ == "SEMI":
        return f"Bulk solution {num}", typ, "1000 L"
    return f"Filled unit {num}", typ, None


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


def _purchase_orders(
    rng: np.random.Generator, sm_rows: list[tuple[str, str, str, str]]
) -> tuple[list[tuple], list[tuple]]:
    """Return (archive rows, current rows) without PO ids.

    Each row is (supplier, material, order_dt, promised, actual, qty, status).
    """
    current: list[tuple] = []
    archive: list[tuple] = []
    # S-104 RM-221: 46 closed weekly through 2026-09-30, then 4 open.
    s104_closed: list[tuple] = []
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
) -> tuple:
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


def _po_columns(rows: list[tuple], first_id: int) -> dict[str, list[object]]:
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


def _reach(edges: list[tuple[str, str]], start: str) -> set[str]:
    """Every ancestor of start over (parent, child) edges."""
    parents: dict[str, list[str]] = defaultdict(list)
    for p, c in edges:
        parents[c].append(p)
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        for p in parents.get(node, []):
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


def _descendants(edges: list[tuple[str, str]], start: str) -> set[str]:
    children: dict[str, list[str]] = defaultdict(list)
    for p, c in edges:
        children[p].append(c)
    seen: set[str] = set()
    stack = [start]
    while stack:
        node = stack.pop()
        for c in children.get(node, []):
            if c not in seen:
                seen.add(c)
                stack.append(c)
    return seen


def _shipments(
    rng: np.random.Generator, regional: dict[tuple[str, str], np.ndarray]
) -> dict[str, list[object]]:
    weeks = week_ends()
    first_day = weeks[0] - dt.timedelta(days=4)
    last_day = AS_OF - dt.timedelta(days=1)
    rows: list[tuple[dt.date, str, str, str, int]] = []
    day = first_day
    while day <= last_day:
        if day.weekday() < 5:
            w = min((day - first_day).days // 7, len(weeks) - 1)
            for dc_id, _, region in DCS:
                for w_id, _, w_region in WHOLESALERS:
                    if w_region != region:
                        continue
                    for fg in COMMERCIAL_FGS:
                        weekly = float(regional[(dc_id, fg)][w])
                        mean = weekly / 5.0 * WHSLR_SPLIT[w_id]
                        units = round(mean * float(rng.lognormal(0.0, 0.15)))
                        if units > 0:
                            rows.append((day, dc_id, w_id, fg, units))
        day += dt.timedelta(days=1)
    return {
        "SHIP_ID": [f"SH{i + 1:06d}" for i in range(len(rows))],
        "DC_ID": [r[1] for r in rows],
        "WHSLR_ID": [r[2] for r in rows],
        "MATERIAL_ID": [r[3] for r in rows],
        "SHIP_DT": [r[0] for r in rows],
        "UNITS": [r[4] for r in rows],
    }


DC_EAST_COVER = {
    "FG-1001": (20.0, 17.0, 15.5, 9.0, 5.0, 1.3),
    "FG-1002": (21.0, 18.0, 16.0, 10.0, 6.0, 1.9),
}
SAFETY_DAYS = 13.5


def _dc_inventory(
    rng: np.random.Generator, ships: dict[str, list[object]]
) -> dict[str, list[object]]:
    ship_dates = ships["SHIP_DT"]
    max_dt = max(d for d in ship_dates if isinstance(d, dt.date))
    lo = max_dt - dt.timedelta(days=28)
    recent: dict[tuple[str, str], int] = defaultdict(int)
    for d, dc_id, fg, units in zip(
        ship_dates, ships["DC_ID"], ships["MATERIAL_ID"], ships["UNITS"], strict=True
    ):
        if isinstance(d, dt.date) and d > lo and isinstance(units, int):
            recent[(str(dc_id), str(fg))] += units
    snapshots = week_ends()[-26:]
    rows: list[tuple[str, str, dt.date, int, int]] = []
    for dc_id, _, _ in DCS:
        for fg in COMMERCIAL_FGS:
            daily = recent[(dc_id, fg)] / 28.0
            safety = round(daily * SAFETY_DAYS)
            planted = DC_EAST_COVER.get(fg) if dc_id == "DC-EAST" else None
            for s, snap in enumerate(snapshots):
                tail = len(snapshots) - s
                if planted is not None and tail <= len(planted):
                    cover = planted[len(planted) - tail]
                else:
                    cover = float(rng.uniform(18.0, 32.0))
                on_hand = int(np.floor(daily * cover))
                rows.append((dc_id, fg, snap, on_hand, safety))
    return {
        "DC_ID": [r[0] for r in rows],
        "MATERIAL_ID": [r[1] for r in rows],
        "SNAPSHOT_DT": [r[2] for r in rows],
        "ON_HAND_UNITS": [r[3] for r in rows],
        "SAFETY_STOCK_UNITS": [r[4] for r in rows],
    }


def _plant_material(
    rng: np.random.Generator, made: list[str]
) -> dict[str, list[object]]:
    fixed = {
        "PL-01": ("SEMI-031", "SEMI-044", "SEMI-045", "FILL-1001", "FILL-1002"),
        "PL-02": ("SEMI-071", "FILL-2001", "FILL-2002", "FG-2001", "FG-2002"),
        "PL-03": ("FILL-1003", "FG-1001", "FG-1002", "FG-1003"),
    }
    rows: set[tuple[str, str]] = set()
    assigned: set[str] = set()
    for plant, mats in fixed.items():
        for m in mats:
            rows.add((plant, m))
            assigned.add(m)
    dedicated = {*DEDICATED_CHAIN, *(f"FILL-{4001 + i}" for i in range(11))}
    dedicated |= {f"FG-{3001 + i}" for i in range(N_DEDICATED_FG)}
    for m in sorted(dedicated):
        rows.add(("PL-04", m))
        assigned.add(m)
    plant_ids = [p[0] for p in PLANTS]
    for m in made:
        if m in assigned:
            continue
        rows.add((plant_ids[int(rng.integers(4))], m))
        if rng.random() < 0.1:
            rows.add((plant_ids[int(rng.integers(4))], m))
    ordered = sorted(rows)
    return {
        "PLANT_ID": [r[0] for r in ordered],
        "MATERIAL_ID": [r[1] for r in ordered],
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
