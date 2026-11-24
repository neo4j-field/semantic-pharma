"""Build every table and knowledge file from one seeded numpy Generator.

The call order below is fixed. Changing it changes every random draw after it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from pharma_data.claims import build_claims, build_pathpt, claims_backup
from pharma_data.demand import Weekly, aggregate, rxt_table, simulate_scripts
from pharma_data.derived import sandbox_tables, share_marts
from pharma_data.field import FieldPlant, field_tables
from pharma_data.knowledge import Record, build_knowledge
from pharma_data.master import (
    CYCOS,
    LAC5,
    LAC10,
    OCU5,
    OCU25,
    STATE_REGION,
    Geography,
    Prescribers,
    Tables,
    build_accounts,
    build_fmly_map,
    build_payers,
    build_prescribers,
    build_territories_and_reps,
    product_tables,
    ref_tables,
)
from pharma_data.spec import N_WEEKS, SPECS
from pharma_data.supply import DCS, SupplyPlant, build_supply
from pharma_data.writer import write_all

FG_PRODUCT = {
    "FG-1001": LAC5,
    "FG-1002": LAC10,
    "FG-1003": CYCOS,
    "FG-2001": OCU25,
    "FG-2002": OCU5,
}


@dataclass
class Generated:
    tables: Tables
    knowledge: dict[str, list[Record]]
    field: FieldPlant
    supply: SupplyPlant


def regional_demand(
    weekly: Weekly, pres: Prescribers, geo: Geography
) -> dict[tuple[str, str], np.ndarray]:
    """Weekly TRx per DC and commercial FG, by the prescriber's account state."""
    region_of_pres = np.array(
        [STATE_REGION[geo.state[int(a)]] for a in pres.account_idx], dtype=object
    )
    regions = region_of_pres[weekly.pres]
    out: dict[tuple[str, str], np.ndarray] = {}
    for dc_id, _, region in DCS:
        for fg, ndc in FG_PRODUCT.items():
            mask = (regions == region) & (weekly.ndc == ndc)
            series = np.zeros(N_WEEKS, dtype=np.int64)
            np.add.at(series, weekly.week[mask], weekly.trx[mask])
            out[(dc_id, fg)] = series
    return out


def build(seed: int) -> Generated:
    rng = np.random.default_rng(seed)
    tables: Tables = {}
    tables |= product_tables()
    tables |= ref_tables()
    tables |= build_territories_and_reps(rng)
    tables["core.account"], geo = build_accounts(rng)
    tables["core.prescriber"], pres = build_prescribers(rng, geo)
    tables["core.payer_spine"], plans = build_payers(rng)
    tables["raw_3p.fmly_map"] = build_fmly_map(rng, plans)

    scripts = simulate_scripts(rng, pres, plans)
    weekly = aggregate(rng, scripts, len(pres.me))
    roster = tables["core.rep_roster"]
    field_t, field_plant, weekly = field_tables(rng, pres, weekly, roster)
    tables |= field_t
    rxt = rxt_table(weekly, pres, plans)
    tables["raw_3p.rxt_wkly"] = rxt

    claims = build_claims(rng, scripts, plans)
    tables["raw_3p.clmlns_adj"] = dict(claims)
    tables["raw_3p.clmlns_adj_bkp_2025"] = claims_backup(claims)
    tables["raw_3p.pathpt_lvl"] = build_pathpt(
        rng, scripts, pres, plans, field_plant.stale_idx
    )

    supply_t, supply_plant = build_supply(rng, regional_demand(weekly, pres, geo))
    tables |= supply_t
    tables |= share_marts(weekly, plans)
    tables |= sandbox_tables(rng, weekly, rxt, claims, pres, plans)

    if set(tables) != set(SPECS):
        raise ValueError(
            f"table set mismatch: extra {sorted(set(tables) - set(SPECS))}, "
            f"missing {sorted(set(SPECS) - set(tables))}"
        )
    knowledge = build_knowledge(weekly, pres, geo, supply_plant.next_po_id)
    return Generated(tables, knowledge, field_plant, supply_plant)


def generate(seed: int, out: Path) -> dict[str, object]:
    """Generate the data set for seed and write it under out."""
    gen = build(seed)
    return write_all(gen.tables, gen.knowledge, seed, out)
