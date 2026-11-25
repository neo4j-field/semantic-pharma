import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select chnl_cd,count(*) from payer_spine group by 1")
q("select plan_id,count(*),count(distinct covered_lives),min(covered_lives),max(covered_lives) from fmly_map group by 1 having count(distinct covered_lives)>1")
q("select count(distinct plan_id), count(*) from fmly_map")
q("select count(*) from payer_spine s where chnl_cd='C' and plan_id not in (select plan_id from fmly_map)")
q("select count(*), count(distinct clm_id) from clmlns_adj")
q("select adj_stat,count(*) from clmlns_adj where clm_dt between '2026-07-01' and '2026-09-30' group by 1")
q("select min(clm_dt),max(clm_dt) from clmlns_adj")
SQL="""
with lives as (select plan_id, min(covered_lives) lives from fmly_map group by 1),
cl as (select c.plan_id,count(*) paid from clmlns_adj c join product p using(prod_ndc11)
   where p.brand_nm='LACRIVIA' and c.adj_stat='P' and c.clm_dt between date '2026-07-01' and date '2026-09-30' group by 1)
select s.plan_id,s.plan_nm,l.lives,coalesce(cl.paid,0) paid, round(coalesce(cl.paid,0)*10000.0/l.lives,4) rate
from payer_spine s join lives l using(plan_id) left join cl using(plan_id)
where s.chnl_cd='C' order by rate desc
"""
q(SQL)
SQL2="""
with lives as (select plan_id, min(covered_lives) lives from fmly_map group by 1),
cl as (select c.plan_id,count(*) paid from clmlns_adj c join product p using(prod_ndc11)
   where p.brand_nm='LACRIVIA' and c.adj_stat='P' and c.clm_dt between date '2026-07-01' and date '2026-09-30' group by 1)
select sum(coalesce(cl.paid,0)) paid, sum(l.lives) lives, sum(coalesce(cl.paid,0))*10000.0/sum(l.lives) rate
from payer_spine s join lives l using(plan_id) left join cl using(plan_id) where s.chnl_cd='C'
"""
q(SQL2)
# alt: lives from Lacrivia rows only; paid lines where plan chnl differs?
q("select count(*) from clmlns_adj c join payer_spine s using(plan_id) where s.chnl_cd='C' and c.adj_stat='P' and c.clm_dt between '2026-07-01' and '2026-09-30' and c.prod_ndc11 in ('99101010105','99101010110')")
