import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select count(*),count(distinct SHIP_ID),min(SHIP_DT),max(SHIP_DT),min(UNITS),max(UNITS) from whslr_ship")
q("select MATERIAL_ID,count(*) from whslr_ship group by 1 order by 1")
q("select DC_ID,count(*) from whslr_ship group by 1")
q("select count(distinct wk_end_dt) from rxt_wkly where wk_end_dt between date '2026-01-02' and date '2026-03-27'")
q("select count(*) from whslr_ship where DC_ID not in (select DC_ID from dc) or WHSLR_ID not in (select WHSLR_ID from whslr)")
SQL="""
with s as (select MATERIAL_ID fg, sum(UNITS) shipped, count(*) n from whslr_ship where SHIP_DT between date '2025-12-27' and date '2026-03-27' group by 1),
t as (select x.MATERIAL_ID fg, sum(r.trx_qty) trx from rxt_wkly r join material_ndc_xref x on replace(x.NDC,'-','')=r.prod_ndc11
  where r.wk_end_dt between date '2026-01-02' and date '2026-03-27' group by 1)
select s.fg,s.n,s.shipped,t.trx,round(s.shipped*1.0/t.trx,4) ratio, s.shipped<t.trx as fewer from s join t using(fg) order by fg
"""
q(SQL)
