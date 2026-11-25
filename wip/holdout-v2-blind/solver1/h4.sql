WITH RECURSIVE cur AS (
  SELECT parent_material_id AS parent, child_material_id AS child, CAST(qty_per AS DECIMAL(38,12)) AS qty
  FROM bom
  WHERE eff_from <= DATE '2026-09-30' AND eff_to >= DATE '2026-09-30'
),
up AS (
  SELECT parent AS anc, qty AS qty_path, 1 AS depth
  FROM cur WHERE child = 'RM-241'
  UNION ALL
  SELECT c.parent, CAST(u.qty_path * c.qty AS DECIMAL(38,12)), u.depth + 1
  FROM up u JOIN cur c ON c.child = u.anc
  WHERE u.depth < 15
),
fg_qty AS (
  SELECT u.anc AS fg, SUM(u.qty_path) AS rm241_per_fg, COUNT(*) AS n_paths
  FROM up u JOIN material m ON m.material_id = u.anc
  WHERE m.material_typ = 'FG'
  GROUP BY u.anc
),
trx AS (
  SELECT x.material_id AS fg, SUM(r.trx_qty) AS trx_26wk
  FROM rxt_wkly r
  JOIN material_ndc_xref x ON REPLACE(x.ndc, '-', '') = r.prod_ndc11
  WHERE r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-09-25'
  GROUP BY x.material_id
)
SELECT f.fg, f.n_paths, f.rm241_per_fg, COALESCE(t.trx_26wk, 0) AS trx_26wk,
       f.rm241_per_fg * COALESCE(t.trx_26wk, 0) AS rm241_required,
       SUM(f.rm241_per_fg * COALESCE(t.trx_26wk, 0)) OVER () AS total_required
FROM fg_qty f LEFT JOIN trx t ON t.fg = f.fg
ORDER BY rm241_required DESC;
