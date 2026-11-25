SELECT * FROM bom WHERE child_material_id IN ('SEMI-044','SEMI-045','SEMI-071','FILL-1001','FILL-1002','FILL-1003','FILL-2001','FILL-2002','RM-241') ORDER BY child_material_id, parent_material_id;
SELECT * FROM bom WHERE parent_material_id IN ('FG-1001','FG-1002','FG-1003','FG-2001','FG-2002') ORDER BY 1,2;
SELECT * FROM bom WHERE parent_material_id IN ('SEMI-044','SEMI-045','SEMI-071','FILL-1001','FILL-1002','FILL-1003','FILL-2001','FILL-2002') ORDER BY 1,2;
SELECT * FROM bom_flat_legacy WHERE component_material_id='RM-241' LIMIT 20;
SELECT r.prod_ndc11, x.material_id, SUM(r.trx_qty) trx26 FROM rxt_wkly r JOIN material_ndc_xref x ON replace(x.ndc,'-','') = r.prod_ndc11 WHERE r.wk_end_dt BETWEEN DATE '2026-04-03' AND DATE '2026-09-25' GROUP BY all ORDER BY 2;
