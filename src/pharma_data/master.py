"""Commercial master data: products, reference tables, geography, prescribers, payers.

Listed master data (products, REF tables) is copied in full from
docs/pharma-schema.md. Accounts, prescribers, reps and plans are generated with
the original structure and planted anchor IDs.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass

import numpy as np

Columns = Mapping[str, object]
Tables = dict[str, Columns]


@dataclass(frozen=True)
class Product:
    ndc11: str
    brand: str
    pack: str
    molecule: str
    co_flg: str
    market: str

    @property
    def label(self) -> str:
        return f"{self.brand} {self.pack}"


PRODUCTS: tuple[Product, ...] = (
    Product("99101010105", "LACRIVIA", "0.1% 5 mL", "cyclosporine", "Y", "DRY_EYE"),
    Product("99101010110", "LACRIVIA", "0.1% 10 mL", "cyclosporine", "Y", "DRY_EYE"),
    Product(
        "99101020205", "CYCLOSPORINE OS", "0.05% 5 mL", "cyclosporine", "Y", "DRY_EYE"
    ),
    Product("99101030325", "OCULON", "0.005% 2.5 mL", "latanoprost", "Y", "GLAUCOMA"),
    Product("99101030350", "OCULON", "0.005% 5 mL", "latanoprost", "Y", "GLAUCOMA"),
    Product("99201011005", "TEARSOL", "0.25% 5 mL", "lifitegrast", "N", "DRY_EYE"),
    Product("99202012005", "CYCLOMIST", "0.09% 5 mL", "cyclosporine", "N", "DRY_EYE"),
    Product(
        "99203013005",
        "HYDROVA",
        "0.1% 5 mL",
        "perfluorohexyloctane",
        "N",
        "DRY_EYE",
    ),
    Product("99204021025", "GLAUCEX", "0.01% 2.5 mL", "bimatoprost", "N", "GLAUCOMA"),
    Product("99205022005", "PRESSURA", "0.5% 5 mL", "timolol", "N", "GLAUCOMA"),
    Product(
        "99301014005",
        "CYCLOSPORINE GENERIC",
        "0.05% 5 mL",
        "cyclosporine",
        "N",
        "DRY_EYE",
    ),
    Product(
        "99302023025",
        "LATANOPROST GENERIC",
        "0.005% 2.5 mL",
        "latanoprost",
        "N",
        "GLAUCOMA",
    ),
)
NDC_INDEX = {p.ndc11: i for i, p in enumerate(PRODUCTS)}
LAC5, LAC10, CYCOS, OCU25, OCU5 = 0, 1, 2, 3, 4
TEARSOL, CYCLOMIST, HYDROVA, GLAUCEX, PRESSURA, CYCGEN, LATGEN = range(5, 12)
DRY_EYE_IDX = (LAC5, LAC10, CYCOS, TEARSOL, CYCLOMIST, HYDROVA, CYCGEN)
GLAUCOMA_IDX = (OCU25, OCU5, GLAUCEX, PRESSURA, LATGEN)

REJ_CODES: tuple[tuple[str, str, str], ...] = (
    ("70", "Product/Service Not Covered", "NOT_COVERED"),
    ("MR", "Product Not On Formulary", "NOT_COVERED"),
    ("75", "Prior Authorization Required", "PRIOR_AUTH"),
    ("3N", "Prior Authorization Denied", "PRIOR_AUTH"),
    ("PA", "PA Exhausted/Not Renewable", "PRIOR_AUTH"),
    ("608", "Step Therapy, Alternate Drug Therapy Required", "STEP"),
    ("76", "Plan Limitations Exceeded", "PLAN_LIMIT"),
    ("7X", "Days Supply Exceeds Plan Limitation", "PLAN_LIMIT"),
    ("AG", "Days Supply Limitation For Product/Service", "PLAN_LIMIT"),
    ("79", "Refill Too Soon", "REFILL"),
    ("88", "DUR Reject Error", "REFILL"),
    ("LD", "Limited Distribution Pharmacy Required", "DISTRIBUTION_LIMIT"),
    ("SP", "Specialty Pharmacy Network Only", "DISTRIBUTION_LIMIT"),
    ("65", "Patient Is Not Covered", "OTHER"),
    ("41", "Submit Bill To Other Processor/Primary Payer", "OTHER"),
    ("85", "Claim Not Processed", "OTHER"),
)
REJ_GROUPS: tuple[str, ...] = (
    "PRIOR_AUTH",
    "NOT_COVERED",
    "STEP",
    "PLAN_LIMIT",
    "REFILL",
    "DISTRIBUTION_LIMIT",
    "OTHER",
)

CHANNELS: tuple[tuple[str, str], ...] = (
    ("C", "Commercial"),
    ("D", "Medicare Part D"),
    ("M", "Medicaid FFS"),
    ("MM", "Managed Medicaid"),
    ("H", "Health Exchange"),
    ("X", "Cash / Discount"),
)
CHANNEL_CODES = tuple(c for c, _ in CHANNELS)
CHANNEL_NAMES = dict(CHANNELS)

CVG_TIERS: tuple[tuple[str, str], ...] = (
    ("1", "Generic / preferred"),
    ("2", "Preferred brand"),
    ("3", "Non-preferred brand"),
    ("NC", "Not covered"),
    ("NA", "Cash"),
)

STATES_EAST = ("NY", "NJ", "PA", "MA", "FL", "GA", "NC", "OH")
STATES_CENTRAL = ("IL", "TX", "MN", "CO")
STATES_WEST = ("AZ", "CA", "WA")
ALL_STATES = STATES_EAST + STATES_CENTRAL + STATES_WEST
STATE_REGION = (
    dict.fromkeys(STATES_EAST, "EAST")
    | dict.fromkeys(STATES_CENTRAL, "CENTRAL")
    | dict.fromkeys(STATES_WEST, "WEST")
)
REGION_DISTRICTS = {
    "EAST": ("D-01", "D-02", "D-03"),
    "CENTRAL": ("D-04", "D-05"),
    "WEST": ("D-06",),
}
ZIP3_RANGES = {
    "NY": (100, 149),
    "NJ": (70, 89),
    "PA": (150, 196),
    "MA": (10, 27),
    "FL": (320, 349),
    "GA": (300, 319),
    "NC": (270, 289),
    "OH": (430, 458),
    "IL": (600, 629),
    "TX": (750, 799),
    "MN": (550, 567),
    "CO": (800, 816),
    "AZ": (850, 865),
    "CA": (900, 961),
    "WA": (980, 994),
}

# (account id, short name, state, hospitals)
IDNS: tuple[tuple[str, str, str, int], ...] = (
    ("AC00001", "Clearview", "OH", 3),
    ("AC00017", "Brightwater", "IL", 4),
    ("AC00038", "Oak Hollow", "PA", 4),
    ("AC00059", "Riverbend", "NY", 4),
    ("AC00080", "Stonegate", "TX", 4),
    ("AC00101", "Willow Creek", "CA", 3),
    ("AC00117", "Northfield", "MA", 4),
    ("AC00138", "Sunridge", "FL", 4),
)
HOSPITAL_SUFFIXES = (
    "General Hospital",
    "Medical Center Hospital",
    "Eye Institute Hospital",
    "Regional Hospital",
)
TOWNS = (
    "Ashford",
    "Harbor Point",
    "Maple Grove",
    "Cedar Falls",
    "Fairhaven",
    "Kingsport",
    "Silver Lake",
    "Brookfield",
    "Elmwood",
    "Westbury",
    "Lakemont",
    "Glenmoor",
    "Clearview",
    "Pine Ridge",
    "Granite Bay",
    "Riverside",
    "Stonegate",
    "Bayview",
    "Millbrook",
    "Sunridge",
    "Foxborough",
    "Oakdale",
    "Hillcrest",
    "Redfield",
    "Copper Hill",
    "Highland",
    "Wexford",
    "Briarwood",
    "Northgate",
    "Seacliff",
)
FIRST_NAMES = (
    "James",
    "Maria",
    "Robert",
    "Linda",
    "Michael",
    "Susan",
    "David",
    "Karen",
    "Daniel",
    "Nancy",
    "Paul",
    "Lisa",
    "Mark",
    "Sandra",
    "Steven",
    "Emily",
    "Andrew",
    "Laura",
    "Kevin",
    "Rachel",
    "Brian",
    "Megan",
    "Thomas",
    "Priya",
    "Anil",
    "Wei",
    "Carlos",
    "Sofia",
    "Omar",
    "Hannah",
    "Grace",
    "Victor",
    "Elena",
    "Samuel",
    "Nina",
    "Arjun",
)
LAST_NAMES = (
    "Smith",
    "Johnson",
    "Patel",
    "Nguyen",
    "Garcia",
    "Brown",
    "Miller",
    "Davis",
    "Chen",
    "Wilson",
    "Moore",
    "Taylor",
    "Anderson",
    "Thomas",
    "Lee",
    "Martin",
    "Clark",
    "Lewis",
    "Walker",
    "Hall",
    "Young",
    "Allen",
    "King",
    "Wright",
    "Lopez",
    "Hill",
    "Scott",
    "Green",
    "Adams",
    "Baker",
    "Nelson",
    "Carter",
    "Mitchell",
    "Perez",
    "Roberts",
    "Turner",
    "Phillips",
    "Campbell",
    "Parker",
    "Evans",
    "Edwards",
    "Collins",
    "Stewart",
    "Sanchez",
    "Morris",
    "Rogers",
    "Reed",
    "Cook",
    "Morgan",
    "Bell",
    "Murphy",
    "Bailey",
    "Rivera",
    "Cooper",
    "Kim",
    "Shah",
    "Singh",
    "Ward",
    "Flores",
    "Gray",
)

DECILE_COUNTS = (46, 57, 65, 47, 47, 38, 35, 18, 10, 37)
DECILE_WEEKLY_TRX = (2.0, 4.0, 6.0, 8.0, 10.0, 13.0, 17.0, 22.0, 28.0, 38.0)

# (payer, channel codes). Plan counts follow the original spine.
PAYERS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("Bluecrest Mutual", ("C", "D", "MM", "H", "M")),
    ("Cash / Discount Card", ("X",)),
    ("Coastal State Medicaid", ("M",)),
    ("Evergreen Health Plans", ("C", "D", "M", "MM", "H", "X")),
    ("Granite Plains Health", ("C", "D", "MM")),
    ("Harborview Health", ("C", "D", "MM", "H", "M")),
    ("Keystone Medical Plan", ("C", "D", "MM")),
    ("Lakeshore Health", ("C", "D", "MM", "H")),
    ("Meadowbrook Care", ("C", "D")),
    ("Northstar Health", ("C", "D", "MM", "H", "M")),
    ("Pinnacle Benefit Group", ("C", "D", "MM", "H", "M")),
    ("Prairie State Medicaid", ("M",)),
    ("Redwood Benefit Trust", ("C", "D", "MM", "H")),
    ("Silverline Health", ("C", "D", "MM")),
    ("Summit Care", ("C", "D", "MM")),
    ("Tidewater Health Alliance", ("C", "D")),
)
PBMS = ("OptiScript", "CoreRx PBM", "MedPath PBM", "Clarus Rx")
CHANNEL_TRX_SHARE = {
    "C": 0.493,
    "D": 0.249,
    "M": 0.043,
    "MM": 0.099,
    "H": 0.060,
    "X": 0.054,
}
TOP_PA_PLAN = "Northstar Health \u2013 Commercial"


@dataclass
class Geography:
    account_id: list[str]
    account_nm: list[str]
    parent: list[str | None]
    acct_typ: list[str]
    state: list[str]
    terr_id: list[str]


@dataclass
class Prescribers:
    me: list[str]
    name: list[str]
    decile: np.ndarray
    account_idx: np.ndarray
    terr_id: list[str]
    glaucoma_only: np.ndarray
    dry_share: np.ndarray
    volume: np.ndarray


@dataclass
class Plans:
    plan_id: list[str]
    plan_nm: list[str]
    payer_nm: list[str]
    channel: list[str]
    weight: np.ndarray


def product_tables() -> Tables:
    product: Columns = {
        "prod_ndc11": [p.ndc11 for p in PRODUCTS],
        "brand_nm": [p.brand for p in PRODUCTS],
        "pack_desc": [p.pack for p in PRODUCTS],
        "molecule": [p.molecule for p in PRODUCTS],
        "co_flg": [p.co_flg for p in PRODUCTS],
    }
    n = len(PRODUCTS)
    driver: Columns = {
        "prod_ndc11": [p.ndc11 for p in PRODUCTS],
        "mkt_def": [p.market for p in PRODUCTS],
        "eff_from": [dt.date(2024, 1, 1)] * n,
        "eff_to": [dt.date(9999, 12, 31)] * n,
        "src_file": ["mkt_def_driver_v7.xlsx"] * n,
    }
    return {"core.product": product, "biz.mkt_def_driver": driver}


def ref_tables() -> Tables:
    return {
        "ref.rej_code": {
            "rej_rsn_cd": [c for c, _, _ in REJ_CODES],
            "rej_desc": [d for _, d, _ in REJ_CODES],
            "rej_grp": [g for _, _, g in REJ_CODES],
        },
        "ref.chnl": {
            "chnl_cd": [c for c, _ in CHANNELS],
            "chnl_nm": [n for _, n in CHANNELS],
        },
        "ref.cvg_tier": {
            "cvg_tier": [c for c, _ in CVG_TIERS],
            "cvg_tier_desc": [d for _, d in CVG_TIERS],
        },
    }


def territory_ids() -> list[str]:
    return [f"T0{d}{k}" for d in range(1, 7) for k in range(1, 5)]


def _person_name(rng: np.random.Generator) -> tuple[str, str]:
    first = FIRST_NAMES[int(rng.integers(len(FIRST_NAMES)))]
    last = LAST_NAMES[int(rng.integers(len(LAST_NAMES)))]
    return first, last


def build_territories_and_reps(rng: np.random.Generator) -> Tables:
    terr = territory_ids()
    territory: Columns = {
        "terr_id": terr,
        "terr_nm": [f"D-0{t[2]} Territory {t[3]}" for t in terr],
        "district_id": [f"D-0{t[2]}" for t in terr],
    }
    reps: list[tuple[str, str, str | None, str, str]] = []
    for d in range(1, 7):
        for k in range(1, 5):
            teal = (d - 1) * 8 + (k - 1) * 2 + 1
            for offset, team in ((0, "TEAL"), (1, "CORAL")):
                first, last = _person_name(rng)
                reps.append(
                    (
                        f"R{teal + offset:03d}",
                        f"{first} {last}",
                        f"T0{d}{k}",
                        f"D-0{d}",
                        team,
                    )
                )
    for d in range(1, 7):
        first, last = _person_name(rng)
        reps.append((f"R{48 + d:03d}", f"{first} {last}", None, f"D-0{d}", "INDIGO"))
    roster: Columns = {
        "rep_id": [r[0] for r in reps],
        "rep_nm": [r[1] for r in reps],
        "terr_id": [r[2] for r in reps],
        "district_id": [r[3] for r in reps],
        "team": [r[4] for r in reps],
    }
    return {"core.territory": territory, "core.rep_roster": roster}


def _zip3(rng: np.random.Generator, state: str) -> str:
    lo, hi = ZIP3_RANGES[state]
    return f"{int(rng.integers(lo, hi + 1)):03d}"


def build_accounts(rng: np.random.Generator) -> tuple[Columns, Geography]:
    ids: list[str] = []
    names: list[str] = []
    parents: list[str | None] = []
    types: list[str] = []
    states: list[str] = []

    def add(name: str, parent: str | None, typ: str, state: str) -> str:
        acct = f"AC{len(ids) + 1:05d}"
        ids.append(acct)
        names.append(name)
        parents.append(parent)
        types.append(typ)
        states.append(state)
        return acct

    for idn_id, short, state, n_hosp in IDNS:
        got = add(f"{short} Health System", None, "IDN", state)
        if got != idn_id:
            raise ValueError(f"IDN id drift: expected {idn_id}, got {got}")
        for h in range(1, n_hosp + 1):
            h_state = state if rng.random() < 0.75 else _random_state(rng)
            hosp = add(f"{short} {HOSPITAL_SUFFIXES[h - 1]}", idn_id, "HOSP", h_state)
            for letter in "ABCD":
                c_state = h_state if rng.random() < 0.75 else _random_state(rng)
                add(f"{short} Eye Clinic {h}{letter}", hosp, "CLINIC", c_state)
    town_order = rng.permutation(len(TOWNS))
    for i in range(30):
        n = len(ids) + 1 - 158
        town = TOWNS[int(town_order[i])]
        add(f"{town} Vision Associates {n}", None, "CLINIC", _random_state(rng))

    terr: list[str] = []
    for state in states:
        district = _pick(rng, REGION_DISTRICTS[STATE_REGION[state]])
        terr.append(f"T0{district[-1]}{int(rng.integers(1, 5))}")
    _fill_empty_territories(terr, types)
    zips = [_zip3(rng, s) for s in states]
    table: Columns = {
        "account_id": ids,
        "account_nm": names,
        "parent_account_id": parents,
        "acct_typ": types,
        "state": states,
        "zip3": zips,
    }
    geo = Geography(ids, names, parents, types, states, terr)
    return table, geo


MIN_TERRITORY_ACCOUNTS = 3


def _fill_empty_territories(terr: list[str], types: list[str]) -> None:
    """Move accounts within a district so every territory has prescriber sites.

    A donor is the fullest territory in the same district, so the moved account
    stays in its region. The move uses no random draws.
    """
    for target in territory_ids():
        district = target[:3]
        while True:
            sites = [
                i
                for i, t in enumerate(terr)
                if t.startswith(district) and types[i] != "IDN"
            ]
            counts = {t: 0 for t in territory_ids() if t.startswith(district)}
            for i in sites:
                counts[terr[i]] += 1
            if counts[target] >= MIN_TERRITORY_ACCOUNTS:
                break
            donor = max(sorted(counts), key=lambda t: counts[t])
            if counts[donor] <= MIN_TERRITORY_ACCOUNTS:
                raise ValueError(f"district {district} has too few accounts")
            terr[max(i for i in sites if terr[i] == donor)] = target


def _random_state(rng: np.random.Generator) -> str:
    return _pick(rng, ALL_STATES)


def _pick(rng: np.random.Generator, items: tuple[str, ...]) -> str:
    return items[int(rng.integers(len(items)))]


def build_prescribers(
    rng: np.random.Generator, geo: Geography
) -> tuple[Columns, Prescribers]:
    n = sum(DECILE_COUNTS)
    decile = np.repeat(np.arange(1, 11), DECILE_COUNTS)
    decile = decile[rng.permutation(n)]
    eligible = [i for i, t in enumerate(geo.acct_typ) if t != "IDN"]
    weights = np.array([1.5 if geo.acct_typ[i] == "HOSP" else 1.0 for i in eligible])
    acct_idx = rng.choice(eligible, size=n, p=weights / weights.sum())
    me_nums = rng.choice(10**9, size=n, replace=False)
    npi_nums = rng.choice(9 * 10**8, size=n, replace=False) + 10**9
    me = [f"ME7{x:09d}" for x in me_nums]
    names = []
    for _ in range(n):
        first, last = _person_name(rng)
        names.append(f"{last}, {first}")
    spclty = np.where(rng.random(n) < 0.55, "OPHTHALMOLOGY", "OPTOMETRY")
    glaucoma_only = rng.random(n) < 0.12
    dry_share = np.clip(rng.normal(0.85, 0.08, n), 0.6, 0.97)
    dry_share[glaucoma_only] = 0.0
    volume = np.array(DECILE_WEEKLY_TRX)[decile - 1] * rng.lognormal(0, 0.2, n)
    terr = [geo.terr_id[i] for i in acct_idx]
    table: Columns = {
        "prscrbr_me": me,
        "npi": [str(x) for x in npi_nums],
        "prscrbr_nm": names,
        "spclty": spclty.tolist(),
        "decile": decile.astype(np.int32),
        "account_id": [geo.account_id[i] for i in acct_idx],
        "terr_id": terr,
    }
    pres = Prescribers(
        me, names, decile, acct_idx, terr, glaucoma_only, dry_share, volume
    )
    return table, pres


def build_payers(rng: np.random.Generator) -> tuple[Columns, Plans]:
    plan_id: list[str] = []
    plan_nm: list[str] = []
    payer_id: list[str] = []
    payer_nm: list[str] = []
    pbm: list[str] = []
    chnl: list[str] = []
    for p, (payer, channels) in enumerate(PAYERS):
        payer_pbm = PBMS[int(rng.integers(len(PBMS)))]
        for code in channels:
            plan_id.append(f"PL{1001 + len(plan_id)}")
            plan_nm.append(f"{payer} \u2013 {CHANNEL_NAMES[code]}")
            payer_id.append(f"PY{100 + p}")
            payer_nm.append(payer)
            pbm.append(payer_pbm)
            chnl.append(code)
    raw = rng.lognormal(0.0, 0.45, len(plan_id))
    raw[plan_nm.index(TOP_PA_PLAN)] *= 2.2
    weight = np.zeros(len(plan_id))
    for code, share in CHANNEL_TRX_SHARE.items():
        idx = [i for i, c in enumerate(chnl) if c == code]
        weight[idx] = raw[idx] / raw[idx].sum() * share
    weight /= weight.sum()
    table: Columns = {
        "plan_id": plan_id,
        "plan_nm": plan_nm,
        "payer_id": payer_id,
        "payer_nm": payer_nm,
        "pbm_nm": pbm,
        "chnl_cd": chnl,
    }
    return table, Plans(plan_id, plan_nm, payer_nm, chnl, weight)


def build_fmly_map(rng: np.random.Generator, plans: Plans) -> Columns:
    rows: dict[str, list[object]] = {
        "plan_id": [],
        "prod_ndc11": [],
        "cvg_tier": [],
        "pa_req_flg": [],
        "step_req_flg": [],
        "covered_lives": [],
    }
    for i, plan in enumerate(plans.plan_id):
        lives = int(rng.integers(40, 2400)) * 1000
        for prod in PRODUCTS:
            if plans.channel[i] == "X":
                tier = "NA"
            elif prod.brand.endswith("GENERIC"):
                tier = "1"
            else:
                tier = str(rng.choice(["2", "3", "NC"], p=[0.5, 0.38, 0.12]))
            branded = tier in ("2", "3")
            rows["plan_id"].append(plan)
            rows["prod_ndc11"].append(prod.ndc11)
            rows["cvg_tier"].append(tier)
            pa = branded and rng.random() < 0.45
            step = branded and rng.random() < 0.2
            rows["pa_req_flg"].append("Y" if pa else "N")
            rows["step_req_flg"].append("Y" if step else "N")
            rows["covered_lives"].append(lives)
    return dict(rows)
