import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select * from rep_roster where district_id='D-04' order by rep_id")
q("select count(*),count(distinct call_id),count(distinct (rep_id,prscrbr_me,call_dt,call_typ)),min(call_dt),max(call_dt) from call_act")
q("select count(*) from call_act c left join prescriber p using(prscrbr_me) where p.prscrbr_me is null")
q("select count(*) from call_act c left join rep_roster p using(rep_id) where p.rep_id is null")
q("select count(*) from call_act where call_id is null or prscrbr_me is null")
SQL="""
select r.rep_id,r.rep_nm,r.team,r.terr_id, count(c.call_id) calls, round(avg(p.decile),4) avg_decile, round(sum(p.decile)*1.0/count(c.call_id),4) chk,
  count(distinct c.prscrbr_me) distinct_prescribers, round(avg(dp.decile),4) avg_distinct_decile
from rep_roster r
left join call_act c on c.rep_id=r.rep_id and c.call_dt between date '2026-07-01' and date '2026-09-30'
left join prescriber p on p.prscrbr_me=c.prscrbr_me
left join (select distinct rep_id, prscrbr_me from call_act where call_dt between date '2026-07-01' and date '2026-09-30') d on d.rep_id=r.rep_id
left join prescriber dp on dp.prscrbr_me=d.prscrbr_me
where r.district_id='D-04'
group by 1,2,3,4 order by avg_decile desc nulls last
"""
q(SQL)
SQL="""
select r.rep_id,r.rep_nm,r.team, count(c.call_id) calls, round(avg(p.decile),4) avg_decile, sum(p.decile) s
from rep_roster r
left join call_act c on c.rep_id=r.rep_id and c.call_dt between date '2026-07-01' and date '2026-09-30'
left join prescriber p on p.prscrbr_me=c.prscrbr_me
where r.district_id='D-04' group by 1,2,3 order by avg_decile desc nulls last
"""
q(SQL)
q("select count(*) from call_act c join rep_roster r using(rep_id) join prescriber p using(prscrbr_me) where r.district_id='D-04' and r.terr_id is not null and p.terr_id<>r.terr_id and call_dt between '2026-07-01' and '2026-09-30'")
