"""Geography, people names and sampling for the commercial generator."""

from __future__ import annotations

import numpy as np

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


def _person_name(rng: np.random.Generator) -> tuple[str, str]:
    first = FIRST_NAMES[int(rng.integers(len(FIRST_NAMES)))]
    last = LAST_NAMES[int(rng.integers(len(LAST_NAMES)))]
    return first, last


def _zip3(rng: np.random.Generator, state: str) -> str:
    lo, hi = ZIP3_RANGES[state]
    return f"{int(rng.integers(lo, hi + 1)):03d}"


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


def territory_ids() -> list[str]:
    return [f"T0{d}{k}" for d in range(1, 7) for k in range(1, 5)]
