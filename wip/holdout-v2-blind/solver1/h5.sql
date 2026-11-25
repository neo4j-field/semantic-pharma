WITH ship AS (
  SELECT material_id AS fg, SUM(units) AS units_shipped
  FROM whslr_ship
  WHERE ship_dt BETWEEN DATE '2025-12-27' AND DATE '2026-03-27'
  GROUP BY material_id
),
trx AS (
  SELECT x.material_id AS fg, SUM(r.trx_qty) AS trx_13wk
  FROM rxt_wkly r
  JOIN material_ndc_xref x ON REPLACE(x.ndc, '-', '') = r.prod_ndc11
  WHERE r.wk_end_dt BETWEEN DATE '2026-01-02' AND DATE '2026-03-27'
  GROUP BY x.material_id
)
SELECT s.fg, m.material_desc, s.units_shipped, t.trx_13wk,
       ROUND(s.units_shipped / t.trx_13wk, 4) AS ship_to_trx,
       s.units_shipped < t.trx_13wk AS shipped_fewer
FROM ship s
JOIN trx t ON t.fg = s.fg
JOIN material m ON m.material_id = s.fg
ORDER BY s.fg;
SELECT count(distinct wk_end_dt) FROM rxt_wkly WHERE wk_end_dt BETWEEN DATE '2026-01-02' AND DATE '2026-03-27';
SELECT min(ship_dt), max(ship_dt), count(distinct ship_dt) FROM whslr_ship WHERE ship_dt BETWEEN DATE '2025-12-27' AND DATE '2026-03-27';
