"""Databricks supply chain trace and lead-time functions."""

from __future__ import annotations

from pharma_semantic.databricks.common import (
    sql_str,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.joins import PRODUCT
from pharma_semantic.databricks.reference_load import imported_table

from .function_definition import (
    FunctionParam,
    UcFunction,
    _select,
)

BOM_PATH = "Supplier to finished goods (multi-level BOM)"
SUBSTITUTE_RULE = "BR-SUB-01"
LEAD_RULE = "BR-LEAD-01"
FAR_FUTURE = "DATE'9999-12-31'"

MATERIAL = "supply_demo.dbo.material"
BOM = "supply_demo.dbo.bom"
SUPPLIER_MATERIAL = "supply_demo.dbo.supplier_material"
XREF = "supply_demo.dbo.material_ndc_xref"


def _valid(as_of: str, alias: str = "b") -> str:
    return (
        f"{alias}.eff_from <= DATE'{as_of}' "
        f"AND COALESCE({alias}.eff_to, {FAR_FUTURE}) >= DATE'{as_of}'"
    )


def _step(prev: str, as_of: str, depth: str) -> str:
    return (
        f"SELECT w.start_material, b.parent_material_id AS material, "
        f"{depth} AS depth,\n"
        "      CONCAT(w.path, ARRAY(b.parent_material_id)) AS path\n"
        f"    FROM {prev} AS w\n"
        f"    JOIN {MATERIAL} AS wm ON wm.material_id = w.material\n"
        f"    JOIN {BOM} AS b ON b.child_material_id = w.material\n"
        "    WHERE wm.material_typ <> 'FG'\n"
        f"      AND {_valid(as_of)}\n"
        "      AND NOT ARRAY_CONTAINS(w.path, b.parent_material_id)"
    )


def walk_ctes(as_of: str, max_depth: int, recursive: bool) -> str:
    """CTEs that end in ``walk(start_material, material, depth, path)``.

    The walk climbs current BOM edges from each row of a ``start`` CTE up to the
    finished goods. It stops at an FG, at a cycle, or at ``max_depth`` levels.
    """
    base = (
        "SELECT s.start_material, s.material, 0 AS depth, ARRAY(s.material) AS path\n"
        "    FROM start AS s"
    )
    if recursive:
        step = (
            _step("walk", as_of, "w.depth + 1") + f"\n      AND w.depth < {max_depth}"
        )
        return (
            "walk (start_material, material, depth, path) "
            f"MAX RECURSION LEVEL {max_depth + 1} AS (\n"
            f"    {base}\n    UNION ALL\n    {step}\n  )"
        )
    levels = [f"lvl0 AS (\n    {base}\n  )"]
    for k in range(1, max_depth + 1):
        levels.append(f"lvl{k} AS (\n    {_step(f'lvl{k - 1}', as_of, str(k))}\n  )")
    union = "\n    UNION ALL ".join(
        f"SELECT * FROM lvl{k}" for k in range(max_depth + 1)
    )
    return ",\n  ".join(levels) + f",\n  walk AS (\n    {union}\n  )"


def _with(recursive: bool) -> str:
    return "WITH RECURSIVE" if recursive else "WITH"


TRACE_COLUMNS: tuple[tuple[str, str], ...] = (
    ("row_type", "STRING"),
    ("supplier", "STRING"),
    ("material_filter", "STRING"),
    ("material", "STRING"),
    ("name", "STRING"),
    ("qualified", "STRING"),
    ("single_source", "BOOLEAN"),
    ("alternates", "STRING"),
    ("finished_good", "STRING"),
    ("product", "STRING"),
    ("brand", "STRING"),
    ("ndc_dashed", "STRING"),
    ("ndc11", "STRING"),
    ("in_commercial_db", "BOOLEAN"),
    ("via_material", "STRING"),
    ("depth", "INT"),
    ("example_path", "ARRAY<STRING>"),
    ("substitute", "STRING"),
    ("condition", "STRING"),
    ("substitute_also_constrained", "BOOLEAN"),
    ("rule", "STRING"),
    ("former_parent", "STRING"),
    ("ended", "DATE"),
)


def _trace(ctx: BuildContext, max_depth: int, recursive: bool, name: str) -> UcFunction:
    fn = name
    subs = imported_table(ctx, "approved_substitutes")
    common = {
        "supplier": f"{fn}.supplier_id",
        "material_filter": f"{fn}.material_id",
    }
    starting = _select(
        TRACE_COLUMNS,
        {
            **common,
            "row_type": "'starting_material'",
            "material": "st.material",
            "name": "m.material_desc",
            "qualified": "st.qualified_flg",
            "single_source": "COALESCE(q.n_qualified, 0) <= 1",
            "alternates": "COALESCE(a.alternates, '[]')",
        },
    )
    finished = _select(
        TRACE_COLUMNS,
        {
            **common,
            "row_type": "'finished_good'",
            "finished_good": "f.finished_good",
            "product": "f.product",
            "brand": "f.brand",
            "ndc_dashed": "f.ndc_dashed",
            "ndc11": "f.ndc11",
            "in_commercial_db": "f.in_commercial_db",
            "via_material": "f.via_material",
            "depth": "f.depth",
            "example_path": "f.example_path",
        },
    )
    single = _select(
        TRACE_COLUMNS,
        {
            **common,
            "row_type": "'single_source_downstream'",
            "material": "d.material",
            "name": "d.name",
            "single_source": "TRUE",
        },
    )
    substitute = _select(
        TRACE_COLUMNS,
        {
            **common,
            "row_type": "'substitute_check'",
            "brand": "ab.brand",
            "substitute": "sub.substitute",
            "condition": "sub.`condition`",
            "substitute_also_constrained": "ab2.brand IS NOT NULL",
            "rule": sql_str(SUBSTITUTE_RULE),
        },
    )
    expired = _select(
        TRACE_COLUMNS,
        {
            **common,
            "row_type": "'expired_edge'",
            "material": "e.material",
            "former_parent": "e.former_parent",
            "ended": "e.ended",
        },
    )
    body = f"""\
{_with(recursive)}
  src AS (
    SELECT sm.supplier_id, sm.material_id, sm.qualified_flg
    FROM {SUPPLIER_MATERIAL} AS sm
  ),
  qual AS (
    SELECT src.material_id,
      COUNT(DISTINCT CASE WHEN src.qualified_flg = 'Y' THEN src.supplier_id END)
        AS n_qualified
    FROM src
    GROUP BY src.material_id
  ),
  start AS (
    SELECT src.material_id AS start_material, src.material_id AS material,
      src.qualified_flg
    FROM src
    WHERE src.supplier_id = {fn}.supplier_id
      AND ({fn}.material_id IS NULL OR src.material_id = {fn}.material_id)
  ),
  alt AS (
    SELECT o.material_id,
      TO_JSON(ARRAY_SORT(COLLECT_LIST(
        NAMED_STRUCT('supplier', o.supplier_id, 'qualified', o.qualified_flg)
      ))) AS alternates
    FROM src AS o
    WHERE o.supplier_id <> {fn}.supplier_id
    GROUP BY o.material_id
  ),
  {walk_ctes(ctx.as_of, max_depth, recursive)},
  fg AS (
    SELECT w.material AS finished_good, MIN(w.depth) AS depth,
      MIN_BY(w.path, w.depth) AS example_path,
      MIN_BY(w.start_material, w.depth) AS via_material
    FROM walk AS w
    JOIN {MATERIAL} AS m ON m.material_id = w.material
    WHERE m.material_typ = 'FG'
    GROUP BY w.material
  ),
  fg_detail AS (
    SELECT f.finished_good, f.depth, f.example_path, f.via_material,
      m.material_desc AS product, x.ndc AS ndc_dashed,
      REPLACE(x.ndc, '-', '') AS ndc11, p.brand_nm AS brand,
      p.prod_ndc11 IS NOT NULL AS in_commercial_db
    FROM fg AS f
    JOIN {MATERIAL} AS m ON m.material_id = f.finished_good
    LEFT JOIN {XREF} AS x ON x.material_id = f.finished_good
    LEFT JOIN {PRODUCT} AS p ON p.prod_ndc11 = REPLACE(x.ndc, '-', '')
  ),
  downstream AS (
    SELECT DISTINCT w.material, m.material_desc AS name
    FROM walk AS w
    JOIN {MATERIAL} AS m ON m.material_id = w.material
    JOIN qual AS q ON q.material_id = w.material
    WHERE m.material_typ <> 'FG' AND q.n_qualified <= 1
  ),
  affected AS (
    SELECT DISTINCT fd.brand FROM fg_detail AS fd WHERE fd.brand IS NOT NULL
  ),
  expired AS (
    SELECT DISTINCT b.parent_material_id AS former_parent,
      b.child_material_id AS material, CAST(b.eff_to AS DATE) AS ended
    FROM walk AS w
    JOIN {BOM} AS b ON b.child_material_id = w.material
    WHERE b.eff_to < DATE'{ctx.as_of}'
  )
SELECT * FROM (
  SELECT
    {starting}
  FROM start AS st
  LEFT JOIN {MATERIAL} AS m ON m.material_id = st.material
  LEFT JOIN qual AS q ON q.material_id = st.material
  LEFT JOIN alt AS a ON a.material_id = st.material
  UNION ALL
  SELECT
    {finished}
  FROM fg_detail AS f
  UNION ALL
  SELECT
    {single}
  FROM downstream AS d
  UNION ALL
  SELECT
    {substitute}
  FROM affected AS ab
  JOIN {subs} AS sub ON UPPER(sub.brand) = UPPER(ab.brand)
  LEFT JOIN affected AS ab2 ON UPPER(ab2.brand) = UPPER(sub.substitute)
  WHERE sub.substitute IS NOT NULL
  UNION ALL
  SELECT
    {expired}
  FROM expired AS e
)
ORDER BY row_type, material, finished_good, brand, former_parent"""
    comment = (
        "Walks current BOM edges "
        f"from a supplier's materials up to the finished goods, valid on {ctx.as_of}, "
        f"up to {max_depth} levels. Each row has a row_type: starting_material, "
        "finished_good, single_source_downstream, substitute_check or expired_edge."
    )
    return UcFunction(
        name,
        (
            FunctionParam("supplier_id", "STRING", True, "string"),
            FunctionParam("material_id", "STRING", False, "string"),
        ),
        TRACE_COLUMNS,
        comment,
        body,
    )


LEAD_COLUMNS: tuple[tuple[str, str], ...] = (
    ("from_material", "STRING"),
    ("to_finished_good", "STRING"),
    ("step", "INT"),
    ("material", "STRING"),
    ("name", "STRING"),
    ("type", "STRING"),
    ("transit_days", "BIGINT"),
    ("make_days", "BIGINT"),
    ("qc_days", "BIGINT"),
    ("note", "STRING"),
    ("source", "STRING"),
    ("stage_days", "BIGINT"),
    ("cumulative_days", "BIGINT"),
    ("total_days_from_arrival_to_dc", "BIGINT"),
    ("rule", "STRING"),
)


def _source_name(ctx: BuildContext, set_name: str) -> str:
    spec = next(s for s in ctx.kb.imported_sets if s.name == set_name)
    return spec.source.split(" (", 1)[0]


def _lead_times(
    ctx: BuildContext, max_depth: int, recursive: bool, name: str
) -> UcFunction:
    fn = name
    lt = imported_table(ctx, "lead_times")
    body = f"""\
{_with(recursive)}
  start AS (
    SELECT {fn}.material_id AS start_material, {fn}.material_id AS material
  ),
  {walk_ctes(ctx.as_of, max_depth, recursive)},
  best AS (
    SELECT MIN_BY(w.path, w.depth) AS path
    FROM walk AS w
    WHERE w.material = {fn}.finished_good
    HAVING COUNT(*) > 0
  ),
  stages AS (
    SELECT POSEXPLODE(best.path) AS (step, material) FROM best
  ),
  detail AS (
    SELECT s.step, s.material, m.material_desc AS name, m.material_typ AS type,
      CAST(IF(o.material_id IS NULL, d.transit_days, o.transit_days) AS BIGINT)
        AS transit_days,
      CAST(IF(o.material_id IS NULL, d.make_days, o.make_days) AS BIGINT)
        AS make_days,
      CAST(IF(o.material_id IS NULL, d.qc_days, o.qc_days) AS BIGINT) AS qc_days,
      IF(o.material_id IS NULL, d.note, o.note) AS note
    FROM stages AS s
    LEFT JOIN {MATERIAL} AS m ON m.material_id = s.material
    LEFT JOIN {lt} AS o ON o.material_id = s.material
    LEFT JOIN {lt} AS d
      ON d.material_id IS NULL AND d.material_typ = m.material_typ
  ),
  staged AS (
    SELECT detail.*,
      COALESCE(transit_days, 0) + COALESCE(make_days, 0) + COALESCE(qc_days, 0)
        AS stage_days
    FROM detail
  )
SELECT
  {fn}.material_id AS from_material,
  {fn}.finished_good AS to_finished_good,
  CAST(staged.step AS INT) AS step, staged.material, staged.name, staged.type,
  staged.transit_days, staged.make_days, staged.qc_days, staged.note,
  {sql_str(_source_name(ctx, "lead_times"))} AS source,
  staged.stage_days,
  SUM(staged.stage_days) OVER (ORDER BY staged.step) AS cumulative_days,
  SUM(staged.stage_days) OVER () AS total_days_from_arrival_to_dc,
  {sql_str(LEAD_RULE)} AS rule
FROM staged
ORDER BY step"""
    comment = (
        "Returns one row per stage on the "
        "shortest current BOM path from the material to the finished good. "
        "Material overrides win over material type defaults. "
        f"The rule is {LEAD_RULE}."
    )
    return UcFunction(
        name,
        (
            FunctionParam("material_id", "STRING", True, "string"),
            FunctionParam("finished_good", "STRING", True, "string"),
        ),
        LEAD_COLUMNS,
        comment,
        body,
    )
