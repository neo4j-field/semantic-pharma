"""Shipment, distribution inventory and plant material generation."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict

import numpy as np

from pharma_data.spec import AS_OF, week_ends
from pharma_data.supply_network import DEDICATED_CHAIN, N_DEDICATED_FG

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
