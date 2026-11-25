WITH calls AS (
  SELECT DISTINCT c.call_id, c.rep_id, c.prscrbr_me
  FROM call_act c
  WHERE c.call_dt BETWEEN DATE '2026-07-01' AND DATE '2026-09-30'
)
SELECT r.rep_id, r.rep_nm, r.team, r.terr_id,
       COUNT(c.call_id) AS calls,
       COUNT(DISTINCT c.prscrbr_me) AS prescribers_called,
       ROUND(AVG(p.decile), 4) AS call_weighted_avg_decile
FROM rep_roster r
LEFT JOIN calls c ON c.rep_id = r.rep_id
LEFT JOIN prescriber p ON p.prscrbr_me = c.prscrbr_me
WHERE r.district_id = 'D-04'
GROUP BY r.rep_id, r.rep_nm, r.team, r.terr_id
ORDER BY call_weighted_avg_decile DESC NULLS LAST;
