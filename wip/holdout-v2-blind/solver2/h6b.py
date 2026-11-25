import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select rep_id,prscrbr_me,call_dt,call_typ,count(*),list(call_id) from call_act group by 1,2,3,4 having count(*)>1 order by 1,3")
SQL="""
with d as (select distinct rep_id,prscrbr_me,call_dt,call_typ from call_act where call_dt between date '2026-07-01' and date '2026-09-30')
select r.rep_id,count(*),round(avg(p.decile),4) from d join rep_roster r using(rep_id) join prescriber p using(prscrbr_me) where r.district_id='D-04' group by 1 order by 3 desc
"""
q(SQL)
