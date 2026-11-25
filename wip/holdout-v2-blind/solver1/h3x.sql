SELECT count(*), count(distinct clm_id), min(clm_dt), max(clm_dt) FROM clmlns_adj;
SELECT adj_stat, count(*) FROM clmlns_adj GROUP BY 1;
SELECT plan_id, count(*) n, count(distinct covered_lives) nl, min(covered_lives), max(covered_lives), count(*)-count(covered_lives) nulls FROM fmly_map WHERE plan_id IN (SELECT plan_id FROM payer_spine WHERE chnl_cd='C') GROUP BY 1 ORDER BY 1;
SELECT * FROM payer_spine WHERE chnl_cd='C' ORDER BY plan_id;
SELECT count(*), count(distinct plan_id||prod_ndc11) FROM fmly_map;
SELECT plan_id FROM payer_spine WHERE plan_id NOT IN (SELECT plan_id FROM fmly_map);
SELECT count(*) FROM clmlns_adj c LEFT JOIN payer_spine s USING(plan_id) WHERE s.plan_id IS NULL;
