SELECT decile FROM prescriber WHERE prscrbr_me='ME7270928697';
WITH calls AS (
  SELECT DISTINCT c.rep_id, c.prscrbr_me, c.call_dt, c.call_typ
  FROM call_act c
  WHERE c.call_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
)
SELECT r.rep_id, COUNT(*) calls, ROUND(AVG(p.decile),4) avg_dec
FROM rep_roster r JOIN calls c ON c.rep_id = r.rep_id JOIN prescriber p ON p.prscrbr_me = c.prscrbr_me
WHERE r.district_id = 'D-04' GROUP BY 1 ORDER BY 3 DESC;
SELECT r.rep_id, ROUND(AVG(p.decile),4) avg_distinct_prescriber
FROM rep_roster r JOIN (SELECT DISTINCT rep_id, prscrbr_me FROM call_act WHERE call_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30') c ON c.rep_id=r.rep_id JOIN prescriber p ON p.prscrbr_me=c.prscrbr_me
WHERE r.district_id='D-04' GROUP BY 1 ORDER BY 2 DESC;
