"""Script-level demand simulation and the weekly TRx table RAW_3P.RXT_WKLY.

Each simulated script has a week, a prescriber, a product and a plan. The plan
sets the channel. Planted trends: Lacrivia share rises in Commercial and falls in
Medicare Part D over the last 13 weeks; the market grows slowly all year.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pharma_data.master import (
    CHANNEL_CODES,
    DRY_EYE_IDX,
    GLAUCOMA_IDX,
    PRODUCTS,
    Columns,
    Plans,
    Prescribers,
)
from pharma_data.spec import N_WEEKS, week_ends

WINDOW_WEEK = 39  # index of week ending 2026-07-03
GROWTH_PER_WEEK = 0.004

# Dry-eye shares of everything except Lacrivia, in DRY_EYE_IDX order after LAC.
_DRY_OTHERS = np.array([0.08, 0.25, 0.145, 0.10, 0.20])
_GLAUCOMA_SHARES = np.array([0.168, 0.066, 0.236, 0.145, 0.385])


@dataclass
class Scripts:
    week: np.ndarray
    pres: np.ndarray
    ndc: np.ndarray
    plan: np.ndarray


@dataclass
class Weekly:
    """Aggregated RXT_WKLY rows as index arrays."""

    week: np.ndarray
    pres: np.ndarray
    ndc: np.ndarray
    plan: np.ndarray
    trx: np.ndarray
    nrx: np.ndarray


def lacrivia_share(channel: str, week: int) -> float:
    ramp = max(0, week - WINDOW_WEEK) / (N_WEEKS - 1 - WINDOW_WEEK)
    if channel == "C":
        return 0.235 + 0.055 * ramp
    if channel == "D":
        return 0.2225 - 0.042 * ramp
    return 0.22


def _dry_eye_probs(share: float) -> np.ndarray:
    others = _DRY_OTHERS / _DRY_OTHERS.sum() * (1.0 - share)
    return np.concatenate([[share * 2 / 3, share / 3], others])


def simulate_scripts(
    rng: np.random.Generator, pres: Prescribers, plans: Plans
) -> Scripts:
    n_pres = len(pres.me)
    growth = 1.0 + GROWTH_PER_WEEK * np.arange(N_WEEKS)
    counts = rng.poisson(pres.volume[:, None] * growth[None, :]).ravel()
    cell_pres = np.repeat(np.arange(n_pres), N_WEEKS)
    cell_week = np.tile(np.arange(N_WEEKS), n_pres)
    s_pres = np.repeat(cell_pres, counts)
    s_week = np.repeat(cell_week, counts)
    n = len(s_pres)

    is_dry = rng.random(n) < pres.dry_share[s_pres]
    plan_idx = rng.choice(len(plans.plan_id), size=n, p=plans.weight)
    chan_of_plan = np.array([CHANNEL_CODES.index(c) for c in plans.channel])
    s_chan = chan_of_plan[plan_idx]

    dry_cum = np.zeros((len(CHANNEL_CODES), N_WEEKS, len(DRY_EYE_IDX)))
    for c, code in enumerate(CHANNEL_CODES):
        for w in range(N_WEEKS):
            dry_cum[c, w] = np.cumsum(_dry_eye_probs(lacrivia_share(code, w)))
    gl_cum = np.cumsum(_GLAUCOMA_SHARES / _GLAUCOMA_SHARES.sum())

    u = rng.random(n)
    dry_pos = (u[:, None] > dry_cum[s_chan, s_week]).sum(axis=1)
    dry_pos = np.minimum(dry_pos, len(DRY_EYE_IDX) - 1)
    gl_pos = np.minimum(
        (u[:, None] > gl_cum[None, :]).sum(axis=1), len(GLAUCOMA_IDX) - 1
    )
    ndc = np.where(
        is_dry, np.array(DRY_EYE_IDX)[dry_pos], np.array(GLAUCOMA_IDX)[gl_pos]
    )
    return Scripts(s_week, s_pres, ndc.astype(np.int64), plan_idx.astype(np.int64))


def aggregate(rng: np.random.Generator, scripts: Scripts, n_pres: int) -> Weekly:
    n_prod = len(PRODUCTS)
    n_plan = int(scripts.plan.max()) + 1
    key = ((scripts.week * n_pres + scripts.pres) * n_prod + scripts.ndc) * 64
    key = key + scripts.plan
    uniq, trx = np.unique(key, return_counts=True)
    plan = uniq % 64
    rest = uniq // 64
    ndc = rest % n_prod
    rest = rest // n_prod
    pres = rest % n_pres
    week = rest // n_pres
    if plan.max() >= n_plan:
        raise ValueError("plan index decode overflow")
    nrx = rng.binomial(trx, 0.3)
    return Weekly(week, pres, ndc, plan, trx, nrx)


def rxt_table(weekly: Weekly, pres: Prescribers, plans: Plans) -> Columns:
    weeks = np.array(week_ends(), dtype="datetime64[D]")
    plan_ids = np.array(plans.plan_id, dtype=object)
    chan = np.array(plans.channel, dtype=object)
    return {
        "wk_end_dt": weeks[weekly.week],
        "prscrbr_me": np.array(pres.me, dtype=object)[weekly.pres],
        "prod_ndc11": np.array([p.ndc11 for p in PRODUCTS], dtype=object)[weekly.ndc],
        "plan_id": plan_ids[weekly.plan],
        "chnl_cd": chan[weekly.plan],
        "trx_qty": weekly.trx.astype(np.int32),
        "nrx_qty": weekly.nrx.astype(np.int32),
    }
