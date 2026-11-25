"""Claim lines (RAW_3P.CLMLNS_ADJ), its 2025 backup, and patient-level PATHPT_LVL.

Each simulated script becomes a paid claim line. Rejected and reversed lines
are added per paid line. Planted anchors:
- Q2: Lacrivia has the highest rejection rate among company brands, PRIOR_AUTH
  is the top reject group, and "Northstar Health - Commercial" has the highest
  prior-auth rejection rate.
- Q5: rejected-and-not-abandoned Lacrivia lines switch mostly to TEARSOL, then
  CYCLOSPORINE GENERIC, CYCLOMIST and HYDROVA.
- Q9: reversal lines (V) make paid / all lines lower than paid / (paid + rejected).
- Every V line is abandoned. SUBST_NDC11 is set only on R lines with ABNDN_FLG N.
"""

from __future__ import annotations

import numpy as np

from pharma_data.demand import WINDOW_WEEK, Scripts
from pharma_data.master import (
    CHANNEL_CODES,
    CYCGEN,
    CYCLOMIST,
    CYCOS,
    DRY_EYE_IDX,
    GLAUCOMA_IDX,
    HYDROVA,
    LAC5,
    LAC10,
    PRODUCTS,
    REJ_CODES,
    REJ_GROUPS,
    TEARSOL,
    TOP_PA_PLAN,
    Columns,
    Plans,
    Prescribers,
)
from pharma_data.spec import AS_OF, N_WEEKS, week_ends

BKP_END = np.datetime64("2025-12-31")
REVERSAL_P = 0.024
BASE_REJECT = np.array(
    [0.17, 0.17, 0.055, 0.14, 0.14, 0.15, 0.13, 0.16, 0.12, 0.05, 0.04, 0.04]
)
GROUP_P_BRAND = np.array([0.55, 0.22, 0.09, 0.06, 0.04, 0.02, 0.02])
GROUP_P_TOP_PLAN = np.array([0.85, 0.07, 0.03, 0.02, 0.01, 0.01, 0.01])
GROUP_P_GENERIC = np.array([0.05, 0.10, 0.02, 0.28, 0.33, 0.02, 0.20])
ABANDON_P = {"C": 0.22, "D": 0.30, "M": 0.28, "MM": 0.27, "H": 0.25, "X": 0.35}
OOP_MEAN_BRAND = {"C": 45.0, "D": 60.0, "M": 3.0, "MM": 2.0, "H": 40.0, "X": 180.0}
OOP_MEAN_GENERIC = {"C": 10.0, "D": 5.0, "M": 1.0, "MM": 1.0, "H": 8.0, "X": 25.0}
SUBST_P = 0.65
LAC_SWITCH = {TEARSOL: 0.50, CYCGEN: 0.25, CYCLOMIST: 0.15, HYDROVA: 0.10}
CYCOS_SWITCH = {CYCGEN: 0.5, TEARSOL: 0.3, CYCLOMIST: 0.2}
BASE_SHARE = {
    CYCOS: 0.08,
    TEARSOL: 0.25,
    CYCLOMIST: 0.145,
    HYDROVA: 0.10,
    CYCGEN: 0.20,
    LAC5: 0.15,
    LAC10: 0.075,
    3: 0.168,
    4: 0.066,
    8: 0.236,
    9: 0.145,
    11: 0.385,
}


def _switch_table() -> np.ndarray:
    """Row i is the substitute distribution for a rejected product i."""
    n = len(PRODUCTS)
    table = np.zeros((n, n))
    for i in range(n):
        if i in (LAC5, LAC10):
            dist = LAC_SWITCH
        elif i == CYCOS:
            dist = CYCOS_SWITCH
        else:
            pool = DRY_EYE_IDX if i in DRY_EYE_IDX else GLAUCOMA_IDX
            dist = {j: BASE_SHARE[j] for j in pool if j != i}
        for j, p in dist.items():
            table[i, j] = p
        table[i] /= table[i].sum()
    return table


def _draw_rows(rng: np.random.Generator, probs: np.ndarray) -> np.ndarray:
    """Draw one category per row from a matrix of row probabilities."""
    cum = np.cumsum(probs, axis=1)
    u = rng.random(len(probs))
    drawn: np.ndarray = np.minimum((u[:, None] > cum).sum(axis=1), probs.shape[1] - 1)
    return drawn


def build_claims(
    rng: np.random.Generator, scripts: Scripts, plans: Plans
) -> dict[str, np.ndarray]:
    weeks = np.array(week_ends(), dtype="datetime64[D]")
    paid_date = weeks[scripts.week] - rng.integers(0, 7, len(scripts.week))
    last = np.nonzero(
        (scripts.week == N_WEEKS - 1) & (rng.random(len(scripts.week)) < 5 / 7)
    )[0]
    extra_date = np.datetime64("2026-09-26") + rng.integers(0, 5, len(last))
    ndc = np.concatenate([scripts.ndc, scripts.ndc[last]])
    plan = np.concatenate([scripts.plan, scripts.plan[last]])
    date = np.concatenate([paid_date, extra_date])
    if date.max() > np.datetime64(AS_OF):
        raise ValueError("claim date beyond as-of")
    n = len(ndc)

    chan_of_plan = np.array([CHANNEL_CODES.index(c) for c in plans.channel])
    plan_mult = rng.lognormal(0.0, 0.25, len(plans.plan_id))
    top_plan = plans.plan_nm.index(TOP_PA_PLAN)
    plan_mult[top_plan] = 1.0
    plan_mult[np.array(plans.channel) == "X"] = 0.3
    r = BASE_REJECT[ndc] * plan_mult[plan]
    is_lac = np.isin(ndc, (LAC5, LAC10))
    r = np.where(is_lac & (plan == top_plan), r * 2.0, r)
    r = np.minimum(r, 0.45)
    rho = r / (1.0 - r)
    rej_src = np.nonzero(rng.random(n) < rho)[0]
    rev_src = np.nonzero(rng.random(n) < REVERSAL_P)[0]

    n_r = len(rej_src)
    r_ndc = ndc[rej_src]
    r_plan = plan[rej_src]
    generic = np.array([p.brand.endswith("GENERIC") for p in PRODUCTS])
    gp = np.where(generic[r_ndc, None], GROUP_P_GENERIC, GROUP_P_BRAND)
    top = (r_plan == top_plan) & np.isin(r_ndc, (LAC5, LAC10))
    gp = np.where(top[:, None], GROUP_P_TOP_PLAN, gp)
    group = _draw_rows(rng, gp)
    codes_by_group = [[c for c, _, g in REJ_CODES if g == grp] for grp in REJ_GROUPS]
    rej_cd = np.array(
        [codes_by_group[g][int(rng.integers(len(codes_by_group[g])))] for g in group],
        dtype=object,
    )
    r_chan = np.array(CHANNEL_CODES, dtype=object)[chan_of_plan[r_plan]]
    ab_p = np.array([ABANDON_P[c] for c in r_chan])
    r_abandon = rng.random(n_r) < ab_p
    has_subst = (~r_abandon) & (rng.random(n_r) < SUBST_P)
    subst_idx = _draw_rows(rng, _switch_table()[r_ndc])
    ndc_str = np.array([p.ndc11 for p in PRODUCTS], dtype=object)
    subst = np.where(has_subst, ndc_str[subst_idx], None)

    stat = np.concatenate(
        [
            np.full(n, "P", dtype=object),
            np.full(n_r, "R", dtype=object),
            np.full(len(rev_src), "V", dtype=object),
        ]
    )
    all_ndc = np.concatenate([ndc, r_ndc, ndc[rev_src]])
    all_plan = np.concatenate([plan, r_plan, plan[rev_src]])
    all_date = np.concatenate([date, date[rej_src], date[rev_src]])
    all_rej = np.concatenate(
        [np.full(n, None, dtype=object), rej_cd, np.full(len(rev_src), None)]
    )
    all_subst = np.concatenate(
        [np.full(n, None, dtype=object), subst, np.full(len(rev_src), None)]
    )
    all_abandon = np.concatenate(
        [
            np.full(n, "N", dtype=object),
            np.where(r_abandon, "Y", "N").astype(object),
            np.full(len(rev_src), "Y", dtype=object),
        ]
    )
    total = len(stat)
    chan = np.array(CHANNEL_CODES, dtype=object)[chan_of_plan[all_plan]]
    brand_mean = np.array([OOP_MEAN_BRAND[c] for c in chan])
    gen_mean = np.array([OOP_MEAN_GENERIC[c] for c in chan])
    mean = np.where(generic[all_ndc], gen_mean, brand_mean)
    oop = np.round(rng.gamma(4.0, mean / 4.0), 2)
    oop = np.where(stat == "P", oop, 0.0)
    company = np.array([p.co_flg == "Y" for p in PRODUCTS])
    card = company[all_ndc] & np.isin(chan, ("C", "H")) & (stat == "P")
    buydn = np.where(card, np.round(oop * rng.uniform(0.5, 0.9, total), 2), 0.0)
    sec = np.where(rng.random(total) < 0.08, "Y", "N").astype(object)
    pat = np.where(rng.random(total) < 0.3, "N", "C").astype(object)

    order = np.lexsort((rng.random(total), all_date))
    plan_ids = np.array(plans.plan_id, dtype=object)
    return {
        "clm_id": np.array([f"C{k + 1:08d}" for k in range(total)], dtype=object),
        "clm_dt": all_date[order],
        "prod_ndc11": ndc_str[all_ndc][order],
        "plan_id": plan_ids[all_plan][order],
        "adj_stat": stat[order],
        "rej_rsn_cd": all_rej[order],
        "subst_ndc11": all_subst[order],
        "oop_amt": oop[order],
        "buydn_amt": buydn[order],
        "sec_pyr_flg": sec[order],
        "pat_typ": pat[order],
        "abndn_flg": all_abandon[order],
    }


def claims_backup(claims: dict[str, np.ndarray]) -> Columns:
    mask = claims["clm_dt"] <= BKP_END
    return {k: v[mask] for k, v in claims.items()}


def build_pathpt(
    rng: np.random.Generator,
    scripts: Scripts,
    pres: Prescribers,
    plans: Plans,
    stale: list[int],
) -> Columns:
    """Patient-level rows. Stale prescribers lose their last 13 weeks.

    The rows are dropped after every draw, so the stream matches a run without
    stale prescribers.
    """
    weeks = np.array(week_ends(), dtype="datetime64[D]")
    keep = np.nonzero(rng.random(len(scripts.week)) < 0.47)[0]
    date = weeks[scripts.week[keep]] - rng.integers(0, 7, len(keep))
    p_idx = scripts.pres[keep]
    ndc = scripts.ndc[keep]
    pat = p_idx * 80 + rng.integers(0, 80, len(keep)) + 1
    company = np.array([p.co_flg == "Y" for p in PRODUCTS])
    ab_p = np.where(company[ndc], 0.07, 0.05)
    abandon = np.where(rng.random(len(keep)) < ab_p, "Y", "N").astype(object)
    live = ~(np.isin(p_idx, stale) & (scripts.week[keep] >= WINDOW_WEEK))
    keep, date, p_idx, ndc = keep[live], date[live], p_idx[live], ndc[live]
    pat, abandon = pat[live], abandon[live]
    order = np.lexsort((pat, date))
    return {
        "pat_key": np.array([f"PT{x:06d}" for x in pat], dtype=object)[order],
        "clm_dt": date[order],
        "prod_ndc11": np.array([p.ndc11 for p in PRODUCTS], dtype=object)[ndc][order],
        "prscrbr_me": np.array(pres.me, dtype=object)[p_idx][order],
        "plan_id": np.array(plans.plan_id, dtype=object)[scripts.plan[keep]][order],
        "abndn_flg": abandon[order],
    }
