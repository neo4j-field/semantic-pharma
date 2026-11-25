WITH rx AS (
  SELECT t.district_id,
         SUM(CASE WHEN r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-06-26' THEN r.trx_qty ELSE 0 END) AS trx_q2,
         SUM(CASE WHEN r.wk_end_dt BETWEEN DATE '2026-07-03' AND DATE '2026-09-25' THEN r.trx_qty ELSE 0 END) AS trx_q3
  FROM rxt_wkly r
  JOIN prescriber p ON p.prscrbr_me = r.prscrbr_me
  JOIN territory t ON t.terr_id = p.terr_id
  WHERE r.prod_ndc11 = '99101020205'
  GROUP BY t.district_id
)
SELECT district_id, trx_q2, trx_q3, trx_q3 - trx_q2 AS diff,
       ROUND(100.0 * (trx_q3 - trx_q2) / trx_q2, 2) AS pct_change
FROM rx ORDER BY pct_change DESC;
SELECT count(distinct wk_end_dt) FROM rxt_wkly WHERE wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-06-26';
SELECT count(distinct wk_end_dt) FROM rxt_wkly WHERE wk_end_dt BETWEEN DATE '2026-07-03' AND DATE '2026-09-25';
SELECT SUM(trx_qty) FROM rxt_wkly WHERE prod_ndc11='99101020205' AND wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-09-25';
