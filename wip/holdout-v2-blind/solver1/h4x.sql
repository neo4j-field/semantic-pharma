SELECT * FROM material WHERE material_id = 'RM-241';
SELECT * FROM bom WHERE child_material_id='RM-241' ORDER BY parent_material_id, eff_from;
SELECT eff_to, count(*) FROM bom WHERE eff_to <> DATE '9999-12-31' GROUP BY 1 ORDER BY 1 DESC LIMIT 10;
SELECT eff_from, count(*) FROM bom GROUP BY 1 ORDER BY 1 DESC LIMIT 10;
SELECT count(*) FROM bom WHERE eff_to BETWEEN DATE '2026-09-25' AND DATE '2026-10-10' OR eff_from BETWEEN DATE '2026-09-25' AND DATE '2026-10-10';
SELECT count(*), count(distinct parent_material_id||'|'||child_material_id||'|'||eff_from) FROM bom;
SELECT count(*) FROM (SELECT parent_material_id, child_material_id, count(*) c FROM bom WHERE eff_from <= DATE '2026-09-30' AND eff_to >= DATE '2026-09-30' GROUP BY all HAVING c>1);
