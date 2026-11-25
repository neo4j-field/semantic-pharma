import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select b.* from bom b join (select PARENT_MATERIAL_ID p,CHILD_MATERIAL_ID c from bom group by 1,2 having count(*)>1) d on b.PARENT_MATERIAL_ID=d.p and b.CHILD_MATERIAL_ID=d.c order by 1,2,4")
# upward paths from RM-241 on current edges
SQL="""
with recursive cur as (select * from bom where EFF_FROM<=date '2026-09-30' and EFF_TO>=date '2026-09-30'),
up(node,qty,depth,path) as (
  select 'RM-241', 1.0::decimal(30,10), 0, 'RM-241'
  union all
  select c.PARENT_MATERIAL_ID, up.qty*c.QTY_PER, depth+1, c.PARENT_MATERIAL_ID||'>'||up.path
  from up join cur c on c.CHILD_MATERIAL_ID=up.node where depth<15)
select * from up u join material m on m.MATERIAL_ID=u.node where m.MATERIAL_TYP='FG' or node like 'FG-%' order by node, path
"""
q(SQL)
SQL="""
with recursive cur as (select * from bom where EFF_FROM<=date '2026-09-30' and EFF_TO>=date '2026-09-30'),
up(node,qty,depth,path) as (
  select 'RM-241', 1.0::decimal(30,10), 0, 'RM-241'
  union all
  select c.PARENT_MATERIAL_ID, up.qty*c.QTY_PER, depth+1, c.PARENT_MATERIAL_ID||'>'||up.path
  from up join cur c on c.CHILD_MATERIAL_ID=up.node where depth<15)
select max(depth), count(*) from up
"""
q(SQL)
# also all edges (ignoring effective dates) for compare
SQL="""
with recursive cur as (select * from bom),
up(node,qty,depth,path) as (
  select 'RM-241', 1.0::decimal(30,10), 0, 'RM-241'
  union all
  select c.PARENT_MATERIAL_ID, up.qty*c.QTY_PER, depth+1, c.PARENT_MATERIAL_ID||'>'||up.path
  from up join cur c on c.CHILD_MATERIAL_ID=up.node where depth<15)
select node,sum(qty),count(*) from up where node like 'FG-%' group by 1 order by 1
"""
q(SQL)
