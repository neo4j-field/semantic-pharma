SELECT brand_nm, fqtr, count(*), count(distinct rep_id), sum(trx_goal) FROM ic_goal GROUP BY all;
SELECT g.*, r.team, r.terr_id, r.district_id FROM ic_goal g JOIN rep_roster r USING (rep_id) WHERE r.district_id='D-05' ORDER BY rep_id;
WITH base AS (
  SELECT p.terr_id, SUM(r.trx_qty) AS baseline
  FROM rxt_wkly r
  JOIN prescriber p ON p.prscrbr_me = r.prscrbr_me
  JOIN product pr ON pr.prod_ndc11 = r.prod_ndc11
  WHERE pr.brand_nm = 'LACRIVIA'
    AND r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-06-26'
  GROUP BY p.terr_id
)
SELECT rr.rep_id, rr.rep_nm, rr.team, rr.terr_id, g.trx_goal, b.baseline,
       ROUND(g.trx_goal / b.baseline - 1, 4) AS stretch,
       ROUND(100.0 * (g.trx_goal / b.baseline - 1), 2) AS stretch_pct
FROM rep_roster rr
JOIN ic_goal g ON g.rep_id = rr.rep_id AND g.brand_nm = 'LACRIVIA' AND g.fqtr = '2026Q3'
JOIN base b ON b.terr_id = rr.terr_id
WHERE rr.district_id = 'D-05' AND rr.team IN ('TEAL','CORAL')
ORDER BY stretch DESC;
