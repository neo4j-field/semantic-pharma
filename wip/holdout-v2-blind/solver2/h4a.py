import sys; sys.path.insert(0,"/tmp/holdout-v2-blind/solver2")
from common import *
q("select * from material where MATERIAL_ID='RM-241' or MATERIAL_ID like 'FG-1%' or MATERIAL_ID like 'FG-2%'")
q("select * from material_ndc_xref order by 1 limit 100")
q("select count(*), min(eff_from),max(eff_from),min(eff_to),max(eff_to) from bom")
q("select * from bom where CHILD_MATERIAL_ID='RM-241' order by 1")
q("select count(*) from (select PARENT_MATERIAL_ID,CHILD_MATERIAL_ID,count(*) c from bom group by 1,2 having c>1)")
q("select * from bom where PARENT_MATERIAL_ID like 'FG-1%' or parent_material_id like 'FG-2%' order by 1,2")
