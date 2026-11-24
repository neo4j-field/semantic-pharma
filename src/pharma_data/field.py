"""Field force facts: CORE.CALL_ACT, CORE.CALL_PLAN and CORE.IC_GOAL.

Planted anchors:
- Q4: 25 high-decile dry-eye prescribers have no call on or after 2026-07-03.
  Five of them were last called exactly on 2026-07-02, which is day 90.
- Q4 traps: some covered prescribers were last called exactly on 2026-07-03,
  and some high-decile glaucoma-only prescribers are also uncalled.
- Q4 window trap: three of the 25 have dry-eye TRx earlier in the 52 weeks but
  no TRx at all in the last 13 weeks. A 13-week dry-eye window drops them.
- Q3: in district D-03, R017 and R022 attain under 70% of their IC goal.
- One TEAL rep (R041) has no calls.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

import numpy as np

from pharma_data.demand import WINDOW_WEEK, Weekly
from pharma_data.master import (
    DRY_EYE_IDX,
    LAC5,
    LAC10,
    OCU5,
    OCU25,
    Columns,
    Prescribers,
    Tables,
)
from pharma_data.spec import CALL_CUTOFF, CALLS_END, CLAIMS_START, QUARTER

NO_CALL_REP = "R041"
UNDER_70 = {"R017": 0.624, "R022": 0.671}
Q4_UNCOVERED = 25
Q4_DAY90 = 5
Q4_BOUNDARY = 3
Q4_GLAUCOMA_TRAP = 4
Q4_STALE = 3
CALL_TYPES = ("DETAIL", "VIRTUAL", "SAMPLE_DROP", "LUNCH")
CALL_TYPE_P = np.array([3337, 1239, 570, 515]) / 5661


@dataclass
class FieldPlant:
    """Prescriber sets planted for Q4, kept for the tests and the report."""

    uncovered: list[str] = field(default_factory=list)
    day90: list[str] = field(default_factory=list)
    boundary: list[str] = field(default_factory=list)
    glaucoma_trap: list[str] = field(default_factory=list)
    stale: list[str] = field(default_factory=list)
    stale_idx: list[int] = field(default_factory=list)


def _teal(terr: str) -> str:
    d, k = int(terr[2]), int(terr[3])
    return f"R{(d - 1) * 8 + (k - 1) * 2 + 1:03d}"


def _coral(terr: str) -> str:
    return f"R{int(_teal(terr)[1:]) + 1:03d}"


def _indigo(terr: str) -> str:
    return f"R{48 + int(terr[2]):03d}"


def build_calls(
    rng: np.random.Generator, pres: Prescribers, weekly: Weekly
) -> tuple[Columns, FieldPlant]:
    n_days = (CALLS_END - CLAIMS_START).days + 1
    window = dt.date(2026, 7, 3)
    calls: dict[int, list[tuple[str, dt.date]]] = {}
    for i in range(len(pres.me)):
        rate = (3.0 + 2.2 * int(pres.decile[i])) * 1.07
        terr = pres.terr_id[i]
        rows: list[tuple[str, dt.date]] = []
        for _ in range(int(rng.poisson(rate))):
            u = rng.random()
            if pres.glaucoma_only[i]:
                rep = _indigo(terr) if u < 0.5 else _coral(terr)
            elif u < 0.08:
                rep = _indigo(terr)
            elif u < 0.08 + 0.92 * 0.42:
                rep = _teal(terr)
            else:
                rep = _coral(terr)
            if rep == NO_CALL_REP:
                rep = _coral(terr)
            day = CLAIMS_START + dt.timedelta(days=int(rng.integers(n_days)))
            rows.append((rep, day))
        calls[i] = rows

    dry_mask = np.isin(weekly.ndc, DRY_EYE_IDX)
    dry_writers = set(np.unique(weekly.pres[dry_mask]).tolist())
    high = [i for i in range(len(pres.me)) if int(pres.decile[i]) >= 8]
    cand = [i for i in high if i in dry_writers]
    picks = rng.permutation(len(cand))
    uncovered = [cand[int(j)] for j in picks[:Q4_UNCOVERED]]
    covered = [cand[int(j)] for j in picks[Q4_UNCOVERED:]]
    day90 = uncovered[:Q4_DAY90]
    plant = FieldPlant()

    def any_rep(i: int) -> str:
        terr = pres.terr_id[i]
        rep = _teal(terr) if rng.random() < 0.45 else _coral(terr)
        return _coral(terr) if rep == NO_CALL_REP else rep

    for i in uncovered:
        cutoff = CALL_CUTOFF if i in day90 else CALL_CUTOFF - dt.timedelta(days=1)
        kept = [c for c in calls[i] if c[1] < CALL_CUTOFF]
        kept = [c for c in kept if c[1] <= cutoff]
        if i in day90:
            kept.append((any_rep(i), CALL_CUTOFF))
        calls[i] = kept
        plant.uncovered.append(pres.me[i])
        if i in day90:
            plant.day90.append(pres.me[i])
    for i in covered:
        if not any(c[1] >= window for c in calls[i]):
            offset = int(rng.integers((CALLS_END - window).days + 1))
            calls[i].append((any_rep(i), window + dt.timedelta(days=offset)))
    for i in covered[:Q4_BOUNDARY]:
        kept = [c for c in calls[i] if c[1] < window]
        kept.append((any_rep(i), window))
        calls[i] = kept
        plant.boundary.append(pres.me[i])
    gl_high = [i for i in high if pres.glaucoma_only[i]]
    for i in gl_high[:Q4_GLAUCOMA_TRAP]:
        calls[i] = [c for c in calls[i] if c[1] < window]
        plant.glaucoma_trap.append(pres.me[i])

    flat = [(day, rep, pres.me[i]) for i, rows in calls.items() for rep, day in rows]
    flat.sort()
    types = rng.choice(len(CALL_TYPES), size=len(flat), p=CALL_TYPE_P)
    table: Columns = {
        "call_id": [f"CL{k + 1:07d}" for k in range(len(flat))],
        "rep_id": [r for _, r, _ in flat],
        "prscrbr_me": [m for _, _, m in flat],
        "call_dt": [d for d, _, _ in flat],
        "call_typ": [CALL_TYPES[int(t)] for t in types],
    }
    return table, plant


def build_call_plan(rng: np.random.Generator, pres: Prescribers) -> Columns:
    rows: list[tuple[str, str, int, str]] = []
    for i, me in enumerate(pres.me):
        terr = pres.terr_id[i]
        dec = int(pres.decile[i])
        if not pres.glaucoma_only[i]:
            if dec >= 4:
                rows.append((_teal(terr), me, 2 + dec // 2, "DEPTH"))
            rows.append((_coral(terr), me, int(rng.integers(2, 4)), "BREADTH"))
        if pres.glaucoma_only[i] or dec >= 7:
            rows.append((_indigo(terr), me, int(rng.integers(3, 7)), "DEPTH"))
    rows.sort()
    return {
        "rep_id": [r[0] for r in rows],
        "prscrbr_me": [r[1] for r in rows],
        "fqtr": [QUARTER] * len(rows),
        "plan_calls": np.array([r[2] for r in rows], dtype=np.int32),
        "target_typ": [r[3] for r in rows],
    }


def build_ic_goal(
    rng: np.random.Generator, pres: Prescribers, weekly: Weekly, reps: Columns
) -> Columns:
    qtd = weekly.week >= WINDOW_WEEK
    terr_arr = np.array(pres.terr_id, dtype=object)[weekly.pres]
    district_arr = np.array([t[2] for t in pres.terr_id], dtype=object)[weekly.pres]
    lac = qtd & np.isin(weekly.ndc, (LAC5, LAC10))
    ocu = qtd & np.isin(weekly.ndc, (OCU25, OCU5))
    lac_by_terr: dict[str, int] = {}
    for t, q in zip(terr_arr[lac], weekly.trx[lac], strict=True):
        lac_by_terr[t] = lac_by_terr.get(t, 0) + int(q)
    ocu_by_district: dict[str, int] = {}
    for d, q in zip(district_arr[ocu], weekly.trx[ocu], strict=True):
        ocu_by_district[d] = ocu_by_district.get(d, 0) + int(q)

    rep_ids: list[str] = []
    brands: list[str] = []
    goals: list[int] = []
    rep_list = reps["rep_id"]
    terr_list = reps["terr_id"]
    district_list = reps["district_id"]
    team_list = reps["team"]
    if not isinstance(rep_list, list) or not isinstance(terr_list, list):
        raise TypeError("rep roster columns must be lists")
    if not isinstance(district_list, list) or not isinstance(team_list, list):
        raise TypeError("rep roster columns must be lists")
    for rep, terr, district, team in zip(
        rep_list, terr_list, district_list, team_list, strict=True
    ):
        if team == "INDIGO":
            target = float(rng.uniform(0.85, 1.05))
            actual = ocu_by_district.get(district[-1], 0)
            brand = "OCULON"
        else:
            if rep in UNDER_70:
                target = UNDER_70[rep]
                rng.uniform()
            elif district == "D-03":
                target = float(rng.uniform(0.86, 0.99))
            else:
                target = float(rng.uniform(0.75, 1.15))
            actual = lac_by_terr.get(terr, 0)
            brand = "LACRIVIA"
        rep_ids.append(rep)
        brands.append(brand)
        goals.append(max(1, round(actual / target)))
    return {
        "rep_id": rep_ids,
        "brand_nm": brands,
        "fqtr": [QUARTER] * len(rep_ids),
        "trx_goal": np.array(goals, dtype=np.int32),
    }


def _pick_stale(
    rng: np.random.Generator, pres: Prescribers, weekly: Weekly, plant: FieldPlant
) -> list[int]:
    """Pick Q4_STALE uncovered, non-day-90 prescribers with earlier dry-eye TRx."""
    early_dry = weekly.pres[
        (weekly.week < WINDOW_WEEK) & np.isin(weekly.ndc, DRY_EYE_IDX)
    ]
    writers = set(np.unique(early_dry).tolist())
    index = {me: i for i, me in enumerate(pres.me)}
    cand = [
        index[me]
        for me in plant.uncovered
        if me not in plant.day90 and index[me] in writers
    ]
    picks = rng.choice(len(cand), size=Q4_STALE, replace=False)
    return sorted(cand[int(j)] for j in picks)


def drop_recent_weeks(weekly: Weekly, stale: list[int]) -> Weekly:
    """Remove every weekly row in the last 13 weeks for the stale prescribers."""
    keep = ~(np.isin(weekly.pres, stale) & (weekly.week >= WINDOW_WEEK))
    return Weekly(
        weekly.week[keep],
        weekly.pres[keep],
        weekly.ndc[keep],
        weekly.plan[keep],
        weekly.trx[keep],
        weekly.nrx[keep],
    )


def field_tables(
    rng: np.random.Generator, pres: Prescribers, weekly: Weekly, reps: Columns
) -> tuple[Tables, FieldPlant, Weekly]:
    """Build the field tables and plant the Q4 window trap.

    The stale prescribers are picked with a child generator spawned from rng, so
    the main stream and every draw after this point are unchanged. The returned
    Weekly has their last 13 weeks removed and feeds every later table.
    """
    calls, plant = build_calls(rng, pres, weekly)
    stale = _pick_stale(rng.spawn(1)[0], pres, weekly, plant)
    plant.stale_idx = stale
    plant.stale = [pres.me[i] for i in stale]
    weekly = drop_recent_weeks(weekly, stale)
    tables: Tables = {
        "core.call_act": calls,
        "core.call_plan": build_call_plan(rng, pres),
        "core.ic_goal": build_ic_goal(rng, pres, weekly, reps),
    }
    return tables, plant, weekly
