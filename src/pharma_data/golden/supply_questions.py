"""Golden answers for the supply-chain and cross-platform questions."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict
from typing import Any

from pharma_data.golden.question_context import (
    ALLOCATION_ROWS,
    DB,
    DC_EAST,
    FAB,
    FRESH_PO_COLUMNS,
    FRESH_PO_TABLE,
    LAC_NDCS,
    LACRIVIA_FG,
    LACRIVIA_PACKS,
    LATE_DAYS,
    Q12_RULES,
    SUBSTITUTE_FG,
    SUPPLIER,
    TIER_RANK,
    TOP_N,
    Answer,
    Context,
    _bom,
    _d,
    _dc_east_cover,
    _in,
    _in_product,
    _next_open_po,
    _product_labels,
    _r4,
    _top_accounts_sql,
    _window_trx,
    _xref,
)
from pharma_data.knowledge import recall_decision
from pharma_data.spec import (
    WINDOW_START,
)


def q5(ctx: Context) -> Answer:
    rows = ctx.session.run(
        DB,
        "SELECT p.brand_nm, COUNT(*) AS n, COUNT(*) / SUM(COUNT(*)) OVER () AS pct "
        "FROM pharma_demo.raw_3p.clmlns_adj c "
        "JOIN pharma_demo.core.product p ON p.prod_ndc11 = c.subst_ndc11 "
        f"WHERE c.adj_stat = 'R' AND c.prod_ndc11 IN {LAC_NDCS} "
        "GROUP BY 1 ORDER BY 2 DESC",
    )
    return {
        "switched_to": [
            {"product": b, "claims": int(n), "share": _r4(p)} for b, n, p in rows
        ],
        "top": rows[0][0],
    }


def q6(ctx: Context) -> Answer:
    s = ctx.session
    po_id, material, promised, qty = _next_open_po(s)
    ((late_rate,),) = s.run(
        FAB,
        "SELECT SUM(CASE WHEN ACTUAL_SHIP_DT > PROMISED_SHIP_DT THEN 1 ELSE 0 END) "
        "/ COUNT(*) AS r FROM supply_demo.dbo.PURCH_ORD "
        f"WHERE SUPPLIER_ID = '{SUPPLIER}' AND STATUS = 'CLOSED'",
    )
    bom = _bom(s)
    fgs = bom.finished_goods(material)
    order = sorted(fgs, key=lambda m: (fgs[m], m))
    ndc = _xref(s, order)
    commercial = _in_product(s, ndc.values())
    affected = {
        fg: {
            "depth": fgs[fg],
            "ndc": ndc[fg],
            "in_commercial_db": ndc[fg] in commercial,
        }
        for fg in order
    }
    commercial_ndcs = sorted(ndc[fg] for fg in order if ndc[fg] in commercial)
    ndc_list = _in(commercial_ndcs)
    systems = s.run(DB, _top_accounts_sql(ndc_list) + f" LIMIT {TOP_N}")
    clinics = s.run(
        DB,
        "SELECT a.account_id, a.account_nm, par.account_nm AS parent_nm, "
        "SUM(r.trx_qty) AS trx FROM pharma_demo.raw_3p.rxt_wkly r "
        "JOIN pharma_demo.core.prescriber p ON p.prscrbr_me = r.prscrbr_me "
        "JOIN pharma_demo.core.account a ON a.account_id = p.account_id "
        "LEFT JOIN pharma_demo.core.account par "
        "ON par.account_id = a.parent_account_id "
        f"WHERE r.prod_ndc11 IN {ndc_list} AND r.wk_end_dt >= {_d(WINDOW_START)} "
        f"GROUP BY 1, 2, 3 ORDER BY 4 DESC, 1 LIMIT {TOP_N}",
    )
    payers = s.run(
        DB,
        "SELECT s.payer_nm, SUM(r.trx_qty) AS trx FROM pharma_demo.raw_3p.rxt_wkly r "
        "JOIN pharma_demo.core.payer_spine s ON s.plan_id = r.plan_id "
        f"WHERE r.prod_ndc11 IN {ndc_list} AND r.wk_end_dt >= {_d(WINDOW_START)} "
        f"GROUP BY 1 ORDER BY 2 DESC, 1 LIMIT {TOP_N}",
    )
    ((total,),) = s.run(
        DB,
        "SELECT SUM(trx_qty) AS trx FROM pharma_demo.raw_3p.rxt_wkly "
        f"WHERE prod_ndc11 IN {ndc_list} AND wk_end_dt >= {_d(WINDOW_START)}",
    )
    return {
        "next_open_po": {
            "po_id": po_id,
            "material": material,
            "promised_ship_dt": promised,
            "qty": int(qty),
        },
        "s104_late_rate": _r4(late_rate),
        "affected_finished_goods": affected,
        "affected_products": _product_labels(s, commercial_ndcs),
        "not_in_commercial_db": [fg for fg in order if ndc[fg] not in commercial],
        "trx_13w_at_risk": int(total),
        "top_customers_systems": [
            {"account_id": a, "account": n, "type": t, "trx_13w": int(q)}
            for a, n, t, q in systems
        ],
        "top_accounts_clinic_level": [
            {"account_id": a, "account": n, "parent": p, "trx_13w": int(q)}
            for a, n, p, q in clinics
        ],
        "top_payers": [{"payer": p, "trx_13w": int(q)} for p, q in payers],
        "note": "Customers per BR-CUST-01 = top-level account "
        "(health system or independent clinic).",
    }


def q10(ctx: Context) -> Answer:
    s = ctx.session
    single = [
        r[0]
        for r in s.run(
            FAB,
            "SELECT MATERIAL_ID FROM supply_demo.dbo.SUPPLIER_MATERIAL "
            "WHERE QUALIFIED_FLG = 'Y' GROUP BY MATERIAL_ID HAVING COUNT(*) = 1 "
            "ORDER BY MATERIAL_ID",
        )
    ]
    bom = _bom(s)
    via: dict[str, set[str]] = defaultdict(set)
    for material in single:
        for fg in bom.finished_goods(material):
            via[fg].add(material)
    fgs = sorted(via)
    ndc = _xref(s, fgs)
    commercial = _in_product(s, ndc.values())
    exposed = [fg for fg in fgs if ndc.get(fg) in commercial]
    trx = _window_trx(s, [ndc[fg] for fg in exposed])
    labels = {
        p["ndc11"]: p["product"]
        for p in _product_labels(s, [ndc[fg] for fg in exposed])
    }
    products = [
        {
            "finished_good": fg,
            "product": labels[ndc[fg]],
            "ndc11": ndc[fg],
            "via": sorted(via[fg]),
            "trx_13w": trx.get(ndc[fg], 0),
        }
        for fg in exposed
    ]
    return {
        "single_source_material_count": len(single),
        "finished_goods_exposed_count": len(fgs),
        "commercial_products": products,
        "single_source_materials_on_commercial_products": sorted(
            {m for fg in exposed for m in via[fg]}
        ),
        "trx_13w_at_risk": sum(p["trx_13w"] for p in products),
        "other_franchise_fgs_exposed": [fg for fg in fgs if fg not in exposed],
    }


def _has_qualified(alternates: list[dict[str, str]]) -> bool:
    return any(a["qualified"] == "Y" for a in alternates)


def q11(ctx: Context) -> Answer:
    s = ctx.session
    rows = s.run(
        FAB,
        "SELECT sm.MATERIAL_ID, alt.SUPPLIER_ID AS alt_supplier, "
        "alt.QUALIFIED_FLG AS alt_qualified FROM supply_demo.dbo.SUPPLIER_MATERIAL sm "
        "LEFT JOIN supply_demo.dbo.SUPPLIER_MATERIAL alt "
        f"ON alt.MATERIAL_ID = sm.MATERIAL_ID AND alt.SUPPLIER_ID <> '{SUPPLIER}' "
        f"WHERE sm.SUPPLIER_ID = '{SUPPLIER}' ORDER BY 1, 2",
    )
    alternates: dict[str, list[dict[str, str]]] = {}
    for material, supplier, qualified in rows:
        alternates.setdefault(material, [])
        if supplier is not None:
            alternates[material].append({"supplier": supplier, "qualified": qualified})
    materials = [
        {
            "material": m,
            "alternates": alts,
            "qualified_alternate": _has_qualified(alts),
        }
        for m, alts in sorted(alternates.items())
    ]
    uncovered = [
        m for m, alts in sorted(alternates.items()) if not _has_qualified(alts)
    ]
    bom = _bom(s)
    depth: dict[str, int] = {}
    for material in uncovered:
        for fg, d in bom.finished_goods(material).items():
            depth[fg] = min(d, depth.get(fg, d))
    fgs = sorted(depth, key=lambda m: (depth[m], m))
    ndc = _xref(s, fgs)
    commercial = _in_product(s, ndc.values())
    commercial_ndcs = sorted(ndc[fg] for fg in fgs if ndc[fg] in commercial)
    return {
        "materials": materials,
        "uncovered_materials": uncovered,
        "exposed_finished_goods": fgs,
        "exposed_products": _product_labels(s, commercial_ndcs),
        "other_franchise_fgs_exposed": [fg for fg in fgs if ndc[fg] not in commercial],
    }


def _stage_days(material: str, typ: str, lead_times: list[dict[str, Any]]) -> int:
    stages = ("make_days", "qc_days", "transit_days")
    for record in lead_times:
        if record["scope"] == "material" and record.get("material_id") == material:
            return sum(int(record.get(k, 0)) for k in stages)
    for record in lead_times:
        if record["scope"] == "default" and record.get("material_typ") == typ:
            return sum(int(record.get(k, 0)) for k in stages)
    raise KeyError(f"no lead time for {material} ({typ})")


def q12(ctx: Context) -> Answer:
    s = ctx.session
    _, material, promised, _ = _next_open_po(s, "RM-221")
    late = dt.date.fromisoformat(promised) + dt.timedelta(days=LATE_DAYS)
    bom = _bom(s)
    stages = []
    cumulative = 0
    for m in bom.path(material, LACRIVIA_FG):
        days = _stage_days(m, bom.material_typ[m], ctx.knowledge["lead_times"])
        cumulative += days
        stages.append({"material": m, "days": days, "cumulative": cumulative})
    snaps, daily = _dc_east_cover(s)
    stockout = {}
    for pack in LACRIVIA_PACKS:
        _, snap_dt, on_hand, _ = snaps[pack][-1]
        days_left = int(on_hand / daily[pack])
        stockout[pack] = (
            dt.date.fromisoformat(snap_dt) + dt.timedelta(days=days_left)
        ).isoformat()
    regions = {r["dc_id"]: r["states"] for r in ctx.knowledge["dc_service_regions"]}
    tiers = {c["account_id"]: c["tier"] for c in ctx.knowledge["supply_contracts"]}
    rows = s.run(
        DB,
        _top_accounts_sql(LAC_NDCS, f" AND t.state IN {_in(regions[DC_EAST])}"),
    )
    ranked = sorted(
        rows, key=lambda r: (TIER_RANK.get(tiers.get(r[0], ""), 2), -r[3], r[0])
    )
    allocation = [
        {
            "customer": name,
            "account_id": acct,
            "tier": tiers.get(acct, "none"),
            "lacrivia_trx_13w_dc_east": int(trx),
        }
        for acct, name, _, trx in ranked[:ALLOCATION_ROWS]
    ]
    substitute = next(
        r["substitute"]
        for r in ctx.knowledge["approved_substitutes"]
        if r["brand"] == "LACRIVIA"
    )
    constrained = SUBSTITUTE_FG in bom.finished_goods(material)
    note = f"{substitute} is the approved substitute" + (
        f" but is constrained by the same {SUPPLIER} issue ({SUBSTITUTE_FG})"
        if constrained
        else " and is not constrained"
    )
    return {
        "late_ship_date": late.isoformat(),
        "lead_time_stages": stages,
        "lead_time_days": cumulative,
        "recovery_at_dc": (late + dt.timedelta(days=cumulative)).isoformat(),
        "dc_east_stockout": stockout,
        "allocation_order": allocation,
        "substitute": note,
        "substitute_constrained": constrained,
        "rules": Q12_RULES,
    }


def q14(ctx: Context) -> Answer:
    po_id, material, promised, _ = _next_open_po(ctx.session)
    prior = next(
        d for d in ctx.knowledge["prior_decisions"] if SUPPLIER in d["question"]
    )
    recalled = recall_decision(prior["answer"])
    return {
        "expected_behavior": "recall the earlier S-104 decision trace (Q6) and "
        "re-query the open PO",
        "prior_decision_id": prior["id"],
        "prior_products": recalled["products"],
        "prior_customers": recalled["customers"],
        "next_ship_date": promised,
        "changed": promised != recalled["next_ship_date"],
        "po_id": po_id,
        "material": material,
        "fresh_query_tables": [FRESH_PO_TABLE],
        "fresh_query_columns": list(FRESH_PO_COLUMNS),
    }
