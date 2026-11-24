"""Shared golden-answer context and SQL helpers."""

from __future__ import annotations

import datetime as dt
from collections import defaultdict, deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from pharma_data.golden.db import Session
from pharma_data.spec import (
    AS_OF,
    LAST4_START,
    PRIOR4_START,
    WINDOW_START,
)

DB = "databricks"
FAB = "fabric"
Answer = dict[str, Any]

TREND_THRESHOLD = 0.01
LATE_DAYS = 14
ALLOCATION_ROWS = 12
TOP_N = 10
TIER_RANK = {"A": 0, "B": 1}
LACRIVIA_FG = "FG-1001"
LACRIVIA_PACKS = ("FG-1001", "FG-1002")
SUBSTITUTE_FG = "FG-1003"
DC_EAST = "DC-EAST"
SUPPLIER = "S-104"
FRESH_PO_TABLE = "SUPPLY_DEMO.dbo.PURCH_ORD"
"""The Fabric table a fresh Q14 query must read (PURCH_ORD_ARCHIVE does not count)."""
FRESH_PO_COLUMNS = ("SUPPLIER_ID", "STATUS", "PROMISED_SHIP_DT")
Q12_RULES = ["BR-LEAD-01", "BR-ALLOC-01", "BR-REGION-01", "BR-CUST-01", "BR-SUB-01"]

LAC_NDCS = (
    "(SELECT prod_ndc11 FROM pharma_demo.core.product WHERE brand_nm = 'LACRIVIA')"
)


def _d(day: dt.date) -> str:
    return f"DATE '{day.isoformat()}'"


def _in(values: Iterable[str]) -> str:
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


def _r4(value: float | None) -> float | None:
    return None if value is None else round(float(value), 4)


@dataclass
class Context:
    """Shared inputs for the question functions."""

    session: Session
    knowledge: dict[str, list[dict[str, Any]]]


# Bill of materials helpers ---------------------------------------------------


@dataclass(frozen=True)
class Bom:
    parents: dict[str, set[str]]
    material_typ: dict[str, str]

    def ancestors(self, start: str) -> dict[str, int]:
        """Minimum depth of every material that uses start, walking up the BOM."""
        depth = {start: 0}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for parent in sorted(self.parents.get(node, ())):
                if parent not in depth:
                    depth[parent] = depth[node] + 1
                    queue.append(parent)
        del depth[start]
        return depth

    def path(self, start: str, goal: str) -> list[str]:
        """Shortest chain of materials from start up to goal."""
        prev: dict[str, str] = {}
        seen = {start}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            if node == goal:
                break
            for parent in sorted(self.parents.get(node, ())):
                if parent not in seen:
                    seen.add(parent)
                    prev[parent] = node
                    queue.append(parent)
        if goal not in seen:
            raise ValueError(f"{goal} does not use {start}")
        chain = [goal]
        while chain[-1] != start:
            chain.append(prev[chain[-1]])
        return chain[::-1]

    def finished_goods(self, start: str) -> dict[str, int]:
        return {
            m: d
            for m, d in self.ancestors(start).items()
            if self.material_typ.get(m) == "FG"
        }


def _bom(s: Session) -> Bom:
    parents: dict[str, set[str]] = defaultdict(set)
    rows = s.run(
        FAB,
        "SELECT PARENT_MATERIAL_ID, CHILD_MATERIAL_ID FROM supply_demo.dbo.BOM "
        f"WHERE EFF_TO >= {_d(AS_OF)}",
    )
    for parent, child in rows:
        parents[child].add(parent)
    types = s.run(FAB, "SELECT MATERIAL_ID, MATERIAL_TYP FROM supply_demo.dbo.MATERIAL")
    return Bom(dict(parents), {m: t for m, t in types})


def _xref(s: Session, fgs: Iterable[str]) -> dict[str, str]:
    """Finished good to NDC11, with the Fabric dashes stripped."""
    rows = s.run(
        FAB,
        "SELECT MATERIAL_ID, NDC FROM supply_demo.dbo.MATERIAL_NDC_XREF "
        f"WHERE MATERIAL_ID IN {_in(fgs)}",
    )
    return {m: ndc.replace("-", "") for m, ndc in rows}


def _in_product(s: Session, ndcs: Iterable[str]) -> set[str]:
    rows = s.run(
        DB,
        "SELECT prod_ndc11 FROM pharma_demo.core.product "
        f"WHERE prod_ndc11 IN {_in(sorted(ndcs))}",
    )
    return {r[0] for r in rows}


def _product_labels(s: Session, ndcs: Iterable[str]) -> list[dict[str, str]]:
    rows = s.run(
        DB,
        "SELECT prod_ndc11, brand_nm, pack_desc FROM pharma_demo.core.product "
        f"WHERE prod_ndc11 IN {_in(sorted(ndcs))} ORDER BY 1",
    )
    return [{"ndc11": n, "product": f"{b} {p}"} for n, b, p in rows]


def _pack_names(s: Session, fgs: Iterable[str]) -> dict[str, tuple[str, str]]:
    """Finished good to (pack, product name), such as ('0.1% 5 mL', 'LACRIVIA 0.1%
    5 mL').
    """
    ndc = _xref(s, fgs)
    rows = s.run(
        DB,
        "SELECT prod_ndc11, brand_nm, pack_desc FROM pharma_demo.core.product "
        f"WHERE prod_ndc11 IN {_in(sorted(ndc.values()))} ORDER BY 1",
    )
    by_ndc = {n: (p, f"{b} {p}") for n, b, p in rows}
    return {fg: by_ndc[n] for fg, n in ndc.items()}


def _next_open_po(s: Session, material: str | None = None) -> tuple[Any, ...]:
    where = f" AND MATERIAL_ID = '{material}'" if material else ""
    rows = s.run(
        FAB,
        "SELECT PO_ID, MATERIAL_ID, PROMISED_SHIP_DT, QTY "
        "FROM supply_demo.dbo.PURCH_ORD "
        f"WHERE SUPPLIER_ID = '{SUPPLIER}' AND STATUS = 'OPEN'{where} "
        "ORDER BY PROMISED_SHIP_DT, PO_ID LIMIT 1",
    )
    return rows[0]


def _window_trx(s: Session, ndcs: Iterable[str]) -> dict[str, int]:
    rows = s.run(
        DB,
        "SELECT prod_ndc11, SUM(trx_qty) AS trx FROM pharma_demo.raw_3p.rxt_wkly "
        f"WHERE prod_ndc11 IN {_in(sorted(ndcs))} AND wk_end_dt >= {_d(WINDOW_START)} "
        "GROUP BY 1 ORDER BY 1",
    )
    return {n: int(t) for n, t in rows}


def _top_accounts_sql(ndc_filter: str, extra: str = "") -> str:
    return (
        "WITH top AS (SELECT a.account_id, a.state, "
        "COALESCE(gp.account_id, par.account_id, a.account_id) AS top_id "
        "FROM pharma_demo.core.account a "
        "LEFT JOIN pharma_demo.core.account par "
        "ON par.account_id = a.parent_account_id "
        "LEFT JOIN pharma_demo.core.account gp "
        "ON gp.account_id = par.parent_account_id) "
        "SELECT t.top_id, ta.account_nm, ta.acct_typ, SUM(r.trx_qty) AS trx "
        "FROM pharma_demo.raw_3p.rxt_wkly r "
        "JOIN pharma_demo.core.prescriber p ON p.prscrbr_me = r.prscrbr_me "
        "JOIN top t ON t.account_id = p.account_id "
        "JOIN pharma_demo.core.account ta ON ta.account_id = t.top_id "
        f"WHERE r.prod_ndc11 IN {ndc_filter} AND r.wk_end_dt >= {_d(WINDOW_START)}"
        f"{extra} GROUP BY 1, 2, 3 ORDER BY 4 DESC, 1"
    )


def _dc_east_cover(s: Session) -> tuple[dict[str, list[Any]], dict[str, float]]:
    snaps = s.run(
        FAB,
        "SELECT MATERIAL_ID, SNAPSHOT_DT, ON_HAND_UNITS, SAFETY_STOCK_UNITS FROM ("
        "SELECT *, ROW_NUMBER() OVER (PARTITION BY MATERIAL_ID "
        "ORDER BY SNAPSHOT_DT DESC) AS rn FROM supply_demo.dbo.DC_INV "
        f"WHERE DC_ID = '{DC_EAST}' AND MATERIAL_ID IN {_in(LACRIVIA_PACKS)}) x "
        "WHERE rn <= 3 ORDER BY MATERIAL_ID, SNAPSHOT_DT",
    )
    daily = s.run(
        FAB,
        "SELECT MATERIAL_ID, SUM(UNITS) / 28.0 AS daily_units "
        f"FROM supply_demo.dbo.WHSLR_SHIP WHERE DC_ID = '{DC_EAST}' "
        f"AND MATERIAL_ID IN {_in(LACRIVIA_PACKS)} AND SHIP_DT > "
        "(SELECT MAX(SHIP_DT) FROM supply_demo.dbo.WHSLR_SHIP) - INTERVAL 28 DAY "
        "GROUP BY MATERIAL_ID ORDER BY 1",
    )
    by_pack: dict[str, list[Any]] = defaultdict(list)
    for row in snaps:
        by_pack[row[0]].append(row)
    return dict(by_pack), {m: float(d) for m, d in daily}


def _lac_last4_vs_prior4(s: Session) -> float:
    ((last4, prior4),) = s.run(
        DB,
        f"SELECT SUM(CASE WHEN wk_end_dt >= {_d(LAST4_START)} THEN trx_qty ELSE 0 END) "
        f"AS last4, SUM(CASE WHEN wk_end_dt < {_d(LAST4_START)} AND wk_end_dt >= "
        f"{_d(PRIOR4_START)} THEN trx_qty ELSE 0 END) AS prior4 "
        f"FROM pharma_demo.raw_3p.rxt_wkly WHERE prod_ndc11 IN {LAC_NDCS}",
    )
    return float(last4) / float(prior4) - 1


# Questions ------------------------------------------------------------------
