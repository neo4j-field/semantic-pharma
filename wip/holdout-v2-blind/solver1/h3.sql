WITH plans AS (
  SELECT s.plan_id, s.plan_nm, MAX(f.covered_lives) AS covered_lives
  FROM payer_spine s
  JOIN fmly_map f ON f.plan_id = s.plan_id
  WHERE s.chnl_cd = 'C'
  GROUP BY s.plan_id, s.plan_nm
),
paid AS (
  SELECT c.plan_id, COUNT(*) AS paid_lines
  FROM clmlns_adj c
  JOIN product p ON p.prod_ndc11 = c.prod_ndc11
  WHERE p.brand_nm = 'LACRIVIA'
    AND c.adj_stat = 'P'
    AND c.clm_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
  GROUP BY c.plan_id
)
SELECT pl.plan_id, pl.plan_nm, pl.covered_lives, COALESCE(pd.paid_lines, 0) AS paid_lines,
       ROUND(10000.0 * COALESCE(pd.paid_lines, 0) / pl.covered_lives, 4) AS per_10k
FROM plans pl LEFT JOIN paid pd ON pd.plan_id = pl.plan_id
ORDER BY per_10k DESC;
WITH plans AS (
  SELECT s.plan_id, MAX(f.covered_lives) AS covered_lives
  FROM payer_spine s JOIN fmly_map f ON f.plan_id = s.plan_id
  WHERE s.chnl_cd = 'C' GROUP BY s.plan_id
),
paid AS (
  SELECT COUNT(*) AS paid_lines
  FROM clmlns_adj c JOIN product p ON p.prod_ndc11 = c.prod_ndc11
  JOIN payer_spine s ON s.plan_id = c.plan_id
  WHERE p.brand_nm = 'LACRIVIA' AND c.adj_stat = 'P' AND s.chnl_cd = 'C'
    AND c.clm_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
)
SELECT paid_lines, (SELECT SUM(covered_lives) FROM plans) AS lives,
       ROUND(10000.0 * paid_lines / (SELECT SUM(covered_lives) FROM plans), 4) AS per_10k
FROM paid;
