SELECT count(*), count(distinct call_id), min(call_dt), max(call_dt) FROM call_act;
SELECT count(*) FROM (SELECT call_id, count(*) c FROM call_act GROUP BY 1 HAVING c>1);
SELECT count(*) FROM (SELECT rep_id, prscrbr_me, call_dt, call_typ, count(*) c FROM call_act GROUP BY all HAVING c>1);
SELECT count(*) FROM (SELECT distinct * FROM call_act);
SELECT count(*) FROM call_act c LEFT JOIN prescriber p USING (prscrbr_me) WHERE p.prscrbr_me IS NULL;
SELECT count(*) FROM call_act c LEFT JOIN rep_roster r USING (rep_id) WHERE r.rep_id IS NULL;
SELECT count(*) - count(decile), min(decile), max(decile) FROM prescriber;
SELECT call_typ, count(*) FROM call_act GROUP BY 1;
SELECT count(*)-count(call_id) n_id, count(*)-count(rep_id) n_rep, count(*)-count(prscrbr_me) n_me, count(*)-count(call_dt) n_dt FROM call_act;
