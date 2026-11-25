import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select * from bom where (PARENT_MATERIAL_ID in ('FILL-1001','FILL-1002','FILL-1003','FILL-2001','FILL-2002') and CHILD_MATERIAL_ID like 'SEMI%') or (PARENT_MATERIAL_ID like 'SEMI-0%' and CHILD_MATERIAL_ID='RM-241') order by 1")
SQL="""
with recursive cur as (select * from bom where EFF_FROM<=date '2026-09-30' and EFF_TO>=date '2026-09-30'),
up(node,qty,depth,path) as (
  select 'RM-241', 1.0::double, 0, 'RM-241'
  union all
  select c.PARENT_MATERIAL_ID, up.qty*c.QTY_PER::double, depth+1, c.PARENT_MATERIAL_ID||'>'||up.path
  from up join cur c on c.CHILD_MATERIAL_ID=up.node where depth<15),
per_fg as (select node fg, sum(qty) per_unit from up where node like 'FG-%' group by 1),
trx as (select x.MATERIAL_ID fg, sum(r.trx_qty) trx
  from rxt_wkly r join material_ndc_xref x on replace(x.NDC,'-','')=r.prod_ndc11
  where r.wk_end_dt between date '2026-04-03' and date '2026-09-25' group by 1)
select f.fg, t.trx, f.per_unit, t.trx*f.per_unit req, sum(t.trx*f.per_unit) over () total
from per_fg f left join trx t using(fg) order by req desc
"""
q(SQL)
q("select count(distinct wk_end_dt) from rxt_wkly where wk_end_dt between date '2026-04-03' and date '2026-09-25'")
q("select r.prod_ndc11, sum(trx_qty) from rxt_wkly r where wk_end_dt between date '2026-04-03' and date '2026-09-25' group by 1 order by 1")
