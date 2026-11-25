import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select * from rep_roster where district_id='D-05' order by rep_id")
q("select brand_nm,fqtr,count(*),count(distinct rep_id) from ic_goal group by 1,2")
q("select g.* , r.team,r.terr_id from ic_goal g join rep_roster r using(rep_id) where r.district_id='D-05' order by rep_id")
SQL="""
with base as (
 select p.terr_id, sum(r.trx_qty) base_trx
 from rxt_wkly r join prescriber p using(prscrbr_me)
 join product pr on pr.prod_ndc11=r.prod_ndc11
 where pr.brand_nm='LACRIVIA' and r.wk_end_dt between date '2026-04-03' and date '2026-06-26'
 group by 1)
select r.rep_id,r.rep_nm,r.team,r.terr_id,g.trx_goal,b.base_trx,
  round(g.trx_goal*1.0/b.base_trx-1,4) as stretch, round(100*(g.trx_goal*1.0/b.base_trx-1),2) pct
from rep_roster r join ic_goal g on g.rep_id=r.rep_id and g.brand_nm='LACRIVIA' and g.fqtr='2026Q3'
join base b on b.terr_id=r.terr_id
where r.district_id='D-05' and r.team in ('TEAL','CORAL')
order by stretch desc
"""
q(SQL)
q("select count(*) from prescriber where terr_id in ('T051','T052','T053','T054')")
