"""Dev-set example SQL and benchmark options for Genie."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from pharma_semantic.databricks.common import (
    REF_SCHEMA,
)


def _dev_sql(as_of: str) -> dict[str, str]:
    """Example SQL authored for the C2 dev questions, keyed by question id.

    DEV08 has no example on purpose. Its expected answer is a refusal that the
    IC goal row filter and the text instruction produce.
    """
    year = as_of[:4]
    valid = (
        f"b.eff_from <= DATE'{as_of}' "
        f"AND COALESCE(b.eff_to, DATE'9999-12-31') >= DATE'{as_of}'"
    )
    return {
        "DEV01": f"""\
WITH last_weeks AS (
  SELECT DISTINCT wk_end_dt FROM pharma_demo.raw_3p.rxt_wkly
  ORDER BY wk_end_dt DESC LIMIT 4
)
SELECT d.region, SUM(r.trx_qty) AS trx
FROM pharma_demo.raw_3p.rxt_wkly AS r
JOIN last_weeks AS w ON w.wk_end_dt = r.wk_end_dt
JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = r.prod_ndc11
JOIN pharma_demo.core.prescriber AS pr ON pr.prscrbr_me = r.prscrbr_me
JOIN pharma_demo.core.account AS a ON a.account_id = pr.account_id
JOIN {REF_SCHEMA}.dc_service_regions AS s ON ARRAY_CONTAINS(s.states, a.state)
JOIN supply_demo.dbo.dc AS d ON d.dc_id = s.dc_id
WHERE UPPER(p.brand_nm) = 'OCULON'
GROUP BY d.region
ORDER BY d.region""",
        "DEV02": f"""\
SELECT s.supplier_id, s.supplier_nm, COUNT(*) AS open_purchase_orders,
  SUM(po.qty) AS open_quantity
FROM supply_demo.dbo.purch_ord AS po
JOIN supply_demo.dbo.supplier AS s ON s.supplier_id = po.supplier_id
WHERE po.order_dt <= DATE'{as_of}'
  AND (po.actual_ship_dt IS NULL OR po.actual_ship_dt > DATE'{as_of}')
GROUP BY s.supplier_id, s.supplier_nm
ORDER BY open_purchase_orders DESC, s.supplier_id""",
        "DEV03": """\
SELECT district, MEASURE(call_plan_adherence) AS call_plan_adherence
FROM pharma_semantic.metrics.call_plan_adherence
WHERE fiscal_quarter = '2026Q3'
GROUP BY district
ORDER BY district""",
        "DEV04": f"""\
SELECT supplier, MEASURE(late_ship_rate) AS late_ship_rate
FROM pharma_semantic.metrics.late_ship_rate
WHERE YEAR(promised_ship_date) = {year}
GROUP BY supplier
ORDER BY late_ship_rate DESC
LIMIT 3""",
        "DEV05": f"""\
SELECT p.pack_desc, SUM(ws.units) AS units_shipped
FROM supply_demo.dbo.whslr_ship AS ws
JOIN supply_demo.dbo.material_ndc_xref AS x ON x.material_id = ws.material_id
JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = REPLACE(x.ndc, '-', '')
WHERE ws.dc_id = 'DC-WEST'
  AND UPPER(p.brand_nm) = 'OCULON'
  AND ws.ship_dt BETWEEN DATE'{year}-09-01' AND DATE'{year}-09-30'
GROUP BY p.pack_desc
ORDER BY p.pack_desc""",
        "DEV06": """\
SELECT spclty, COUNT(*) AS prescribers,
  AVG(CASE WHEN decile BETWEEN 8 AND 10 THEN 1.0 ELSE 0.0 END) AS high_decile_share
FROM pharma_demo.core.prescriber
GROUP BY spclty
ORDER BY spclty""",
        "DEV07": f"""\
WITH RECURSIVE tree (material_id, parent_material_id, level, path)
MAX RECURSION LEVEL 10 AS (
  SELECT b.child_material_id, b.parent_material_id, 1,
    ARRAY(b.parent_material_id, b.child_material_id)
  FROM supply_demo.dbo.bom AS b
  WHERE b.parent_material_id = 'FG-2002' AND {valid}
  UNION ALL
  SELECT b.child_material_id, b.parent_material_id, t.level + 1,
    CONCAT(t.path, ARRAY(b.child_material_id))
  FROM tree AS t
  JOIN supply_demo.dbo.bom AS b ON b.parent_material_id = t.material_id
  WHERE {valid} AND t.level < 10
    AND NOT ARRAY_CONTAINS(t.path, b.child_material_id)
)
SELECT t.level, t.material_id, m.material_desc, m.material_typ,
  t.parent_material_id
FROM tree AS t
JOIN supply_demo.dbo.material AS m ON m.material_id = t.material_id
ORDER BY t.level, t.material_id""",
        "DEV09": """\
WITH plan_lives AS (
  SELECT plan_id, MAX(covered_lives) AS covered_lives
  FROM pharma_demo.raw_3p.fmly_map
  GROUP BY plan_id
)
SELECT ps.payer_nm, SUM(pl.covered_lives) AS covered_lives
FROM plan_lives AS pl
JOIN pharma_demo.core.payer_spine AS ps ON ps.plan_id = pl.plan_id
GROUP BY ps.payer_nm
ORDER BY covered_lives DESC""",
        "DEV10": f"""\
SELECT ch.chnl_nm,
  AVG(CASE WHEN c.adj_stat = 'V' THEN 1.0 ELSE 0.0 END) AS reversed_share
FROM pharma_demo.raw_3p.clmlns_adj AS c
JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = c.prod_ndc11
JOIN pharma_demo.core.payer_spine AS ps ON ps.plan_id = c.plan_id
JOIN pharma_demo.ref.chnl AS ch ON ch.chnl_cd = ps.chnl_cd
WHERE UPPER(p.brand_nm) = 'OCULON'
  AND c.clm_dt BETWEEN DATE'{year}-07-01' AND DATE'{year}-09-30'
GROUP BY ch.chnl_nm
ORDER BY ch.chnl_nm""",
    }


def load_dev_questions(path: Path | None) -> list[dict[str, Any]]:
    if path is None or not path.exists():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return list(data.get("questions", []))


def _benchmark_dims() -> dict[str, str]:
    return {
        "trx_share_by_market": "brand",
        "paid_rate": "payer",
        "rejection_rate": "channel",
        "rejection_rate_by_group": "rate_group",
        "abandonment_after_rejection": "brand",
        "ic_attainment": "team",
        "call_plan_adherence": "team",
        "late_ship_rate": "supplier",
        "days_of_supply": "dc_name",
        "qualified_supplier_count": "material",
    }
