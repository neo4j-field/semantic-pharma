import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select count(distinct wk_end_dt) from rxt_wkly where wk_end_dt between '2026-04-03' and '2026-06-26'")
q("select count(distinct wk_end_dt) from rxt_wkly where wk_end_dt between '2026-07-03' and '2026-09-25'")
SQL="""
with t as (
 select tr.district_id,
  sum(case when r.wk_end_dt between date '2026-04-03' and date '2026-06-26' then r.trx_qty else 0 end) as trx_prior,
  sum(case when r.wk_end_dt between date '2026-07-03' and date '2026-09-25' then r.trx_qty else 0 end) as trx_recent
 from rxt_wkly r
 join prescriber p on p.prscrbr_me=r.prscrbr_me
 join territory tr on tr.terr_id=p.terr_id
 where r.prod_ndc11='99101020205'
 group by 1)
select district_id,trx_prior,trx_recent,round(100.0*(trx_recent-trx_prior)/trx_prior,2) as pct_change from t order by district_id
"""
q(SQL)
q("select sum(trx_qty) from rxt_wkly where prod_ndc11='99101020205' and wk_end_dt between '2026-04-03' and '2026-06-26'")
q("select sum(trx_qty) from rxt_wkly where prod_ndc11='99101020205' and wk_end_dt between '2026-07-03' and '2026-09-25'")
# sanity: chnl
q("select chnl_cd,count(*) from rxt_wkly where prod_ndc11='99101020205' group by 1")
