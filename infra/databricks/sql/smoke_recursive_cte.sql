-- Hypothesis check for Open 4: a recursive BOM walk with validity dates runs on the
-- chosen Databricks SQL warehouse. Recursive CTEs need DBR 17.0+ or Databricks SQL.
-- The default recursion limit is 100 levels and 1,000,000 result rows.
-- The edges are inline, so the check needs no loaded data.
-- Expected rows on 2026-01-01: BULK-01 depth 1, API-01 depth 2, RM-221 depth 3.
-- EXC-01 is excluded because its edge expired on 2023-12-31.
WITH RECURSIVE
edges (parent_material_id, child_material_id, qty_per, eff_from, eff_to) AS (
    VALUES
        ('FG-1001', 'BULK-01', CAST(1.0 AS DOUBLE), DATE'2020-01-01', DATE'9999-12-31'),
        ('BULK-01', 'API-01', CAST(0.5 AS DOUBLE), DATE'2020-01-01', DATE'9999-12-31'),
        ('BULK-01', 'EXC-01', CAST(0.25 AS DOUBLE), DATE'2020-01-01', DATE'2023-12-31'),
        ('API-01', 'RM-221', CAST(2.0 AS DOUBLE), DATE'2020-01-01', DATE'9999-12-31')
),
walk (root_material_id, material_id, depth, qty) MAX RECURSION LEVEL 20 AS (
    SELECT parent_material_id, child_material_id, 1, qty_per
    FROM edges
    WHERE parent_material_id = 'FG-1001'
      AND DATE'2026-01-01' BETWEEN eff_from AND eff_to
    UNION ALL
    SELECT w.root_material_id, e.child_material_id, w.depth + 1, w.qty * e.qty_per
    FROM walk AS w
    JOIN edges AS e ON e.parent_material_id = w.material_id
    WHERE DATE'2026-01-01' BETWEEN e.eff_from AND e.eff_to
)
SELECT root_material_id, material_id, depth, qty
FROM walk
ORDER BY depth, material_id;
