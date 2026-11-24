"""Tables derived from the simulated facts: share marts and sandbox tables.

MART.PYR_SHR_WK is the ratified share mart. Its share is brand TRx over the
market TRx of the brand's market, in percent.
MART.PYR_SHR_WK_OLD is deprecated. Its denominator is every product in the
channel, so its shares run lower.
The sandbox tables are analyst leftovers that a careful agent should not use.
"""

from __future__ import annotations

import datetime as dt

import numpy as np

from pharma_data.demand import Weekly
from pharma_data.master import (
    CHANNEL_CODES,
    LAC5,
    LAC10,
    OCU5,
    OCU25,
    PRODUCTS,
    Columns,
    Plans,
    Prescribers,
    Tables,
)
from pharma_data.spec import AS_OF, N_WEEKS, week_ends

BRANDS = tuple(dict.fromkeys(p.brand for p in PRODUCTS))
FILLER_TABLES = (
    ("sandbox.old_decile_2024", 470, "check"),
    ("sandbox.kpi_bkp_0412", 120, "tmp"),
    ("sandbox.pull_for_jen", 310, "v2"),
    ("sandbox.mm_flag_test", 90, "do not use"),
    ("sandbox.seg_model_out", 400, ""),
)
N_HUB_CASES = 800
N_COPAY_ROWS = 2000
PA_STATUSES = ("SUBMITTED", "APPROVED", "DENIED")
PA_STATUS_P = np.array([0.25, 0.5, 0.25])


def _brand_week_channel(weekly: Weekly, plans: Plans) -> np.ndarray:
    """TRx cube indexed by [brand, week, channel]."""
    brand_of_ndc = np.array([BRANDS.index(p.brand) for p in PRODUCTS])
    chan_of_plan = np.array([CHANNEL_CODES.index(c) for c in plans.channel])
    cube = np.zeros((len(BRANDS), N_WEEKS, len(CHANNEL_CODES)), dtype=np.int64)
    np.add.at(
        cube,
        (brand_of_ndc[weekly.ndc], weekly.week, chan_of_plan[weekly.plan]),
        weekly.trx,
    )
    return cube


def share_marts(weekly: Weekly, plans: Plans) -> Tables:
    cube = _brand_week_channel(weekly, plans)
    market_of_brand = {p.brand: p.market for p in PRODUCTS}
    markets = ("DRY_EYE", "GLAUCOMA")
    brand_idx = {
        m: [b for b, x in enumerate(BRANDS) if market_of_brand[BRANDS[b]] == m]
        for m in markets
    }
    weeks = week_ends()
    new: dict[str, list[object]] = {
        k: []
        for k in (
            "wk_end_dt",
            "chnl_cd",
            "mkt_def",
            "brand_nm",
            "brand_trx",
            "mkt_trx",
            "shr_pct",
        )
    }
    old: dict[str, list[object]] = {
        k: []
        for k in (
            "wk_end_dt",
            "chnl_cd",
            "brand_nm",
            "brnd_trx",
            "tot_trx",
            "share",
            "last_refresh",
        )
    }
    for w, week in enumerate(weeks):
        for c, code in enumerate(CHANNEL_CODES):
            total = int(cube[:, w, c].sum())
            for market in markets:
                mkt = int(cube[brand_idx[market], w, c].sum())
                for b in brand_idx[market]:
                    trx = int(cube[b, w, c])
                    new["wk_end_dt"].append(week)
                    new["chnl_cd"].append(code)
                    new["mkt_def"].append(market)
                    new["brand_nm"].append(BRANDS[b])
                    new["brand_trx"].append(trx)
                    new["mkt_trx"].append(mkt)
                    new["shr_pct"].append(round(100.0 * trx / mkt, 2) if mkt else 0.0)
            for b, brand in enumerate(BRANDS):
                trx = int(cube[b, w, c])
                old["wk_end_dt"].append(week)
                old["chnl_cd"].append(code)
                old["brand_nm"].append(brand)
                old["brnd_trx"].append(trx)
                old["tot_trx"].append(total)
                old["share"].append(round(100.0 * trx / total, 2) if total else 0.0)
                old["last_refresh"].append(AS_OF)
    return {"mart.pyr_shr_wk": dict(new), "mart.pyr_shr_wk_old": dict(old)}


def _filler(rng: np.random.Generator, n: int, note: str) -> Columns:
    return {
        "id": np.arange(1, n + 1, dtype=np.int64),
        "val1": np.round(rng.normal(50.0, 20.0, n), 4),
        "val2": rng.integers(0, 1000, n).astype(np.int64),
        "note": [note] * n,
    }


def sandbox_tables(
    rng: np.random.Generator,
    weekly: Weekly,
    rxt: Columns,
    claims: dict[str, np.ndarray],
    pres: Prescribers,
    plans: Plans,
) -> Tables:
    tables: Tables = {}
    for key, n, note in FILLER_TABLES:
        tables[key] = _filler(rng, n, note)

    lac_writers = np.unique(weekly.pres[np.isin(weekly.ndc, (LAC5, LAC10))])
    ocu_writers = np.unique(weekly.pres[np.isin(weekly.ndc, (OCU25, OCU5))])
    is_lac = rng.random(N_HUB_CASES) < 0.75
    lac_pick = rng.choice(lac_writers, N_HUB_CASES)
    ocu_pick = rng.choice(ocu_writers, N_HUB_CASES)
    who = np.where(is_lac, lac_pick, ocu_pick)
    start = dt.date(2025, 10, 1)
    span = (AS_OF - start).days + 1
    open_dt = sorted(
        start + dt.timedelta(days=int(d)) for d in rng.integers(0, span, N_HUB_CASES)
    )
    status = rng.choice(len(PA_STATUSES), N_HUB_CASES, p=PA_STATUS_P)
    tables["sandbox.hub_pa_status"] = {
        "case_id": [f"HUB{i + 1:06d}" for i in range(N_HUB_CASES)],
        "prscrbr_me": [pres.me[int(i)] for i in who],
        "prod": ["LACRIVIA" if x else "OCULON" for x in is_lac],
        "pa_status": [PA_STATUSES[int(s)] for s in status],
        "open_dt": open_dt,
    }

    commercial = {
        p for p, c in zip(plans.plan_id, plans.channel, strict=True) if c == "C"
    }
    lac_ndc = (PRODUCTS[LAC5].ndc11, PRODUCTS[LAC10].ndc11)
    mask = (
        (claims["adj_stat"] == "P")
        & np.isin(claims["prod_ndc11"], lac_ndc)
        & np.isin(claims["plan_id"], sorted(commercial))
    )
    idx = np.sort(rng.choice(np.nonzero(mask)[0], N_COPAY_ROWS, replace=False))
    tables["sandbox.copay_card_test"] = {
        "clm_id": claims["clm_id"][idx],
        "oop_amt": claims["oop_amt"][idx],
        "buydn_amt": claims["buydn_amt"][idx],
    }

    weeks = rxt["wk_end_dt"]
    if not isinstance(weeks, np.ndarray):
        raise TypeError("rxt_wkly wk_end_dt must be an array")
    pull = (weeks >= np.datetime64("2026-04-03")) & (
        weeks <= np.datetime64("2026-06-26")
    )
    tables["sandbox.analyst_xyz_pull"] = {
        "wk_end_dt": weeks[pull],
        "prscrbr_me": _arr(rxt["prscrbr_me"])[pull],
        "ndc": _arr(rxt["prod_ndc11"])[pull],
        "plan_id": _arr(rxt["plan_id"])[pull],
        "chnl_cd": _arr(rxt["chnl_cd"])[pull],
        "trx": _arr(rxt["trx_qty"])[pull],
        "nrx": _arr(rxt["nrx_qty"])[pull],
    }

    lac_week = np.zeros(N_WEEKS, dtype=np.int64)
    all_week = np.zeros(N_WEEKS, dtype=np.int64)
    lac_rows = np.isin(weekly.ndc, (LAC5, LAC10))
    np.add.at(lac_week, weekly.week[lac_rows], weekly.trx[lac_rows])
    np.add.at(all_week, weekly.week, weekly.trx)
    tables["sandbox.lacrivia_shr_scratch"] = {
        "wk_end_dt": week_ends(),
        "trx_qty": lac_week.astype(np.int32),
        "tot": all_week.astype(np.int32),
        "lac_shr": np.round(lac_week / all_week, 4),
    }
    return tables


def _arr(values: object) -> np.ndarray:
    if not isinstance(values, np.ndarray):
        raise TypeError("expected a numpy array column")
    return values
