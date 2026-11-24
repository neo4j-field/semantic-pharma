"""UC SQL table functions that mirror the arm N knowledge tools.

Each function takes the same inputs as its arm N tool and returns flat rows.
The BOM walk uses a recursive CTE. A bounded variant unrolls the same walk into
fixed levels, for a warehouse that rejects recursion inside a SQL function.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from pharma_semantic.databricks.common import (
    REF_SCHEMA,
    TABLE_DOCS,
    TABLE_DOCS_FUNCTION,
    TOOLS_SCHEMA,
    CompileError,
    Statement,
    ident,
    sql_str,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.joins import PRODUCT, JoinEdge
from pharma_semantic.databricks.reference_load import imported_table
from pharma_semantic.shared.knowledge import (
    KNOWN_ROLES,
    ROLE_SEPARATOR,
    UNKNOWN_ROLE,
    WarehouseSet,
)
from pharma_semantic.shared.tool_contract import INPUT_WHITESPACE

BOM_PATH = "Supplier to finished goods (multi-level BOM)"
SUBSTITUTE_RULE = "BR-SUB-01"
LEAD_RULE = "BR-LEAD-01"
FAR_FUTURE = "DATE'9999-12-31'"

MATERIAL = "supply_demo.dbo.material"
BOM = "supply_demo.dbo.bom"
SUPPLIER_MATERIAL = "supply_demo.dbo.supplier_material"
XREF = "supply_demo.dbo.material_ndc_xref"


@dataclass(frozen=True)
class FunctionParam:
    name: str
    sql_type: str
    required: bool
    json_type: str
    """The JSON type of the matching arm N input field."""


@dataclass(frozen=True)
class UcFunction:
    name: str
    mirrors: str
    params: tuple[FunctionParam, ...]
    returns: tuple[tuple[str, str], ...]
    comment: str
    body: str

    @property
    def fq_name(self) -> str:
        return f"{TOOLS_SCHEMA}.{self.name}"

    def create_sql(self) -> str:
        params = ",\n".join(
            f"  {p.name} {p.sql_type}" + ("" if p.required else " DEFAULT NULL")
            for p in self.params
        )
        cols = ",\n".join(f"  {ident(n)} {t}" for n, t in self.returns)
        return (
            f"CREATE OR REPLACE FUNCTION {self.fq_name}(\n{params}\n)\n"
            f"RETURNS TABLE (\n{cols}\n)\n"
            f"COMMENT {sql_str(self.comment)}\n"
            f"RETURN\n{self.body}"
        )


def _select(columns: tuple[tuple[str, str], ...], values: dict[str, str]) -> str:
    """A select list in the declared column order. Missing columns are typed nulls."""
    unknown = set(values) - {n for n, _ in columns}
    if unknown:
        raise CompileError(f"unknown output columns {sorted(unknown)}")
    return ",\n    ".join(
        f"{values.get(n, f'CAST(NULL AS {t})')} AS {ident(n)}" for n, t in columns
    )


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
        "trace_supply_exposure",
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
        "get_lead_times",
        (
            FunctionParam("material_id", "STRING", True, "string"),
            FunctionParam("finished_good", "STRING", True, "string"),
        ),
        LEAD_COLUMNS,
        comment,
        body,
    )


_REF_COLUMNS: tuple[tuple[str, str], ...] = (
    ("set_name", "STRING"),
    ("key_value", "STRING"),
    ("row_json", "STRING"),
)


def _table_pattern(tables: list[str]) -> re.Pattern[str]:
    names = sorted(tables, key=len, reverse=True)
    return re.compile("(" + "|".join(re.escape(t) for t in names) + r")\.(\w+)")


def warehouse_set_sql(ws: WarehouseSet, edges: list[JoinEdge], fn: str) -> str:
    """One SELECT that reads a warehouse reference set live."""
    tables = [ws.from_table]
    for ref in ws.fields.values():
        table = ref.rpartition(".")[0]
        if table not in tables:
            tables.append(table)
    alias = {t: f"t{i}" for i, t in enumerate(tables)}
    pattern = _table_pattern(tables)

    def rewrite(sql: str) -> str:
        return pattern.sub(lambda m: f"{alias[m.group(1)]}.{m.group(2).lower()}", sql)

    joins = []
    joined = {ws.from_table}
    for table in tables[1:]:
        cond = None
        if ws.join and f"{table}." in ws.join:
            cond = rewrite(ws.join)
        else:
            for e in edges:
                lt, rt = e.left.rpartition(".")[0], e.right.rpartition(".")[0]
                if {lt, rt} == {table} | ({lt, rt} & joined) and lt != rt:
                    cond = rewrite(f"{e.left} = {e.right}")
                    break
        if cond is None:
            raise CompileError(f"reference set {ws.name}: no join to {table}")
        joins.append(f"LEFT JOIN {uc_table(table)} AS {alias[table]} ON {cond}")
        joined.add(table)
    struct = ", ".join(
        f"{sql_str(out)}, {rewrite(ref)}" for out, ref in ws.fields.items()
    )
    key = rewrite(ws.fields[ws.key])
    join_sql = "".join(f"\n  {j}" for j in joins)
    return (
        f"SELECT DISTINCT {sql_str(ws.name)} AS set_name,\n"
        f"    CAST({key} AS STRING) AS key_value,\n"
        f"    TO_JSON(NAMED_STRUCT({struct})) AS row_json\n"
        f"  FROM {uc_table(ws.from_table)} AS t0{join_sql}\n"
        f"  WHERE {fn}.set_name = {sql_str(ws.name)}\n"
        f"    AND ({fn}.key IS NULL OR LOWER(CAST({key} AS STRING)) = "
        f"LOWER({fn}.key))"
    )


def _reference(ctx: BuildContext, edges: list[JoinEdge]) -> UcFunction:
    fn = "get_reference"
    branches = [
        "SELECT r.set_name, r.key_value, r.row_json\n"
        f"  FROM {REF_SCHEMA}.reference_rows AS r\n"
        f"  WHERE r.set_name = {fn}.set_name\n"
        f"    AND ({fn}.key IS NULL OR LOWER(r.key_value) = LOWER({fn}.key))"
    ]
    branches.extend(warehouse_set_sql(ws, edges, fn) for ws in ctx.kb.warehouse_sets)
    body = (
        "SELECT * FROM (\n  "
        + "\n  UNION ALL\n  ".join(branches)
        + "\n)\nORDER BY set_name, key_value, row_json"
    )
    names = [s.name for s in ctx.kb.imported_sets] + [
        w.name for w in ctx.kb.warehouse_sets
    ]
    comment = (
        "Returns the rows of a reference set "
        "as JSON. The key matches without regard to case. Sets: "
        + ", ".join(names)
        + "."
    )
    return UcFunction(
        fn,
        "get_reference",
        (
            FunctionParam("set_name", "STRING", True, "string"),
            FunctionParam("key", "STRING", False, "string"),
        ),
        _REF_COLUMNS,
        comment,
        body,
    )


POLICY_COLUMNS: tuple[tuple[str, str], ...] = (
    ("decision", "STRING"),
    ("role", "STRING"),
    ("purpose", "STRING"),
    ("purpose_categories", "ARRAY<STRING>"),
    ("finding", "STRING"),
    ("policy", "STRING"),
    ("table_name", "STRING"),
    ("columns", "ARRAY<STRING>"),
    ("text", "STRING"),
    ("source_agreement", "STRING"),
    ("alternative", "STRING"),
)


def _trimmed(expr: str) -> str:
    """``expr`` with ``INPUT_WHITESPACE`` trimmed from both ends, NULL as ''."""
    chars = ", ".join(f"CHR({ord(c)})" for c in INPUT_WHITESPACE)
    return f"TRIM(BOTH CONCAT({chars}) FROM COALESCE({expr}, ''))"


def _policy() -> UcFunction:
    fn = "check_policy"
    role = "rl.role"
    applies = f"ARRAY_CONTAINS(p.applies_to_roles, {role})"
    purpose_ok = (
        "(ARRAY_CONTAINS(p.purposes, 'any') OR ARRAYS_OVERLAP(p.purposes, c.cats))"
    )
    purpose_text = f"LOWER(COALESCE({fn}.purpose, ''))"
    has_cols = "FILTER(p.columns, x -> STARTSWITH(x, CONCAT(rs.source_table, '.')))"
    viol = (
        "'violation', p.id, rs.uc_table, CAST(NULL AS ARRAY<STRING>), p.text, "
        "p.source_agreement, p.alternative"
    )
    # The unknown-role text is the shared one that arm N raises too.
    unknown_role = (
        f"CONCAT({sql_str(UNKNOWN_ROLE)}, {fn}.role, {sql_str(KNOWN_ROLES)}, rl.known)"
    )
    known_roles = (
        f"ARRAY_JOIN(ARRAY_SORT(COLLECT_LIST(r.role)), {sql_str(ROLE_SEPARATOR)})"
    )
    # An input error is raised from the role column, which every result row
    # carries. The checks run in the order arm N runs them.
    error = f"""CASE
        WHEN {_trimmed(f"{fn}.role")} = '' THEN 'missing required input ''role'''
        WHEN {_trimmed(f"{fn}.purpose")} = ''
          THEN 'missing required input ''purpose'''
        WHEN rl.role IS NULL
          THEN {unknown_role}
      END"""
    # Unity Catalog treats an input inside the body as an outer reference, and
    # rejects an aggregate that mixes it with a table column
    # (AGGREGATE_FUNCTION_MIXED_OUTER_LOCAL_REFERENCES). So the role match puts
    # the input in its WHERE and aggregates only the table column, and the known
    # roles list is a separate subquery with no input at all. Each subquery
    # aggregates without GROUP BY, so rl stays one row.
    body = f"""\
WITH
  rl AS (
    SELECT m.role, k.known
    FROM (
      SELECT MAX(r.role) AS role
      FROM {REF_SCHEMA}.roles AS r
      WHERE UPPER(r.role) = UPPER({_trimmed(f"{fn}.role")})
    ) AS m
    CROSS JOIN (
      SELECT {known_roles} AS known
      FROM {REF_SCHEMA}.roles AS r
    ) AS k
  ),
  checked AS (
    SELECT rl.role, {error} AS error
    FROM rl
  ),
  cats AS (
    SELECT ARRAY_SORT(COLLECT_SET(k.category)) AS cats
    FROM {REF_SCHEMA}.purpose_keywords AS k
    WHERE {purpose_text} RLIKE k.keyword_pattern
      AND (k.context_pattern IS NULL OR {purpose_text} RLIKE k.context_pattern)
  ),
  req AS (
    SELECT EXPLODE({fn}.tables) AS requested
  ),
  resolved AS (
    SELECT r.requested, kt.uc_table, kt.source_table, kt.status
    FROM req AS r
    LEFT JOIN {REF_SCHEMA}.known_tables AS kt ON kt.alias = LOWER(TRIM(r.requested))
  ),
  findings AS (
    SELECT 'summary' AS finding, CAST(NULL AS STRING) AS policy,
      CAST(NULL AS STRING) AS table_name, CAST(NULL AS ARRAY<STRING>) AS columns,
      CONCAT(CAST(SIZE({fn}.tables) AS STRING), ' table(s) requested.') AS text,
      CAST(NULL AS STRING) AS source_agreement, CAST(NULL AS STRING) AS alternative
    UNION ALL
    SELECT 'table_checked', NULL, rs.uc_table, NULL, rs.status, NULL, NULL
    FROM resolved AS rs WHERE rs.uc_table IS NOT NULL
    UNION ALL
    SELECT 'unknown_table', NULL, rs.requested, NULL,
      'Not a contract table.', NULL, NULL
    FROM resolved AS rs WHERE rs.uc_table IS NULL
    UNION ALL
    SELECT {viol}
    FROM resolved AS rs
    JOIN {REF_SCHEMA}.policies AS p
      ON p.effect = 'deny' AND ARRAY_CONTAINS(p.tables, rs.source_table)
    CROSS JOIN cats AS c
    CROSS JOIN rl
    WHERE {applies} AND {purpose_ok}
    UNION ALL
    SELECT {viol}
    FROM resolved AS rs
    JOIN {REF_SCHEMA}.policies AS p
      ON p.effect = 'deny' AND ARRAY_CONTAINS(p.table_status, rs.status)
    CROSS JOIN cats AS c
    CROSS JOIN rl
    WHERE {applies} AND {purpose_ok}
    UNION ALL
    SELECT {viol}
    FROM resolved AS rs
    JOIN {REF_SCHEMA}.policies AS p
      ON p.effect = 'allow_only' AND ARRAY_CONTAINS(p.tables, rs.source_table)
    CROSS JOIN rl
    WHERE NOT ARRAY_CONTAINS(p.permits_roles, {role})
    UNION ALL
    SELECT 'violation', p.id, NULL, NULL, p.text, p.source_agreement, p.alternative
    FROM {REF_SCHEMA}.policies AS p
    CROSS JOIN cats AS c
    CROSS JOIN rl
    WHERE p.effect = 'deny' AND SIZE(p.tables) = 0 AND SIZE(p.table_status) = 0
      AND {applies} AND ARRAYS_OVERLAP(p.purposes, c.cats)
    UNION ALL
    SELECT 'masking', p.id, rs.uc_table,
      TRANSFORM({has_cols}, x -> SUBSTRING_INDEX(x, '.', -1)),
      p.text, p.source_agreement, p.alternative
    FROM resolved AS rs
    JOIN {REF_SCHEMA}.policies AS p
      ON p.effect = 'mask' AND SIZE({has_cols}) > 0
  )
SELECT
  CASE
    WHEN MAX(CASE WHEN f.finding = 'violation' THEN 1 ELSE 0 END) OVER () = 1
      THEN 'deny'
    WHEN MAX(CASE WHEN f.finding = 'unknown_table' THEN 1 ELSE 0 END) OVER () = 1
      THEN 'unknown'
    ELSE 'allow'
  END AS decision,
  CASE WHEN ck.error IS NOT NULL THEN raise_error(ck.error) ELSE ck.role END AS role,
  {fn}.purpose AS purpose, c.cats AS purpose_categories,
  f.finding, f.policy, f.table_name, f.columns, f.text, f.source_agreement,
  f.alternative
FROM findings AS f
CROSS JOIN cats AS c
CROSS JOIN checked AS ck
ORDER BY f.finding, f.policy, f.table_name"""
    comment = (
        "Checks tables against the data-use "
        "policies for a role and a stated purpose. Every row carries the decision: "
        "deny when a policy is violated, else unknown when a table is not a "
        "contract table, else allow. Findings are summary, table_checked, "
        "unknown_table, violation or masking. The check is advisory."
    )
    return UcFunction(
        fn,
        "check_policy",
        (
            FunctionParam("tables", "ARRAY<STRING>", True, "array"),
            FunctionParam("role", "STRING", True, "string"),
            FunctionParam("purpose", "STRING", True, "string"),
        ),
        POLICY_COLUMNS,
        comment,
        body,
    )


DOC_COLUMNS: tuple[tuple[str, str], ...] = (
    ("column_name", "STRING"),
    ("comment", "STRING"),
)


def docs_function() -> UcFunction:
    """The table docs lookup that ``uc_describe`` calls. It mirrors no arm N tool.

    The roles may execute it but hold no SELECT on the ref schema. A SQL function
    reads its tables with its owner's rights, so the roles see only the docs.
    """
    fn = TABLE_DOCS_FUNCTION.rsplit(".", 1)[1]
    body = (
        "SELECT d.column_name, d.comment\n"
        f"  FROM {TABLE_DOCS} AS d\n"
        f"  WHERE LOWER(d.uc_table) = LOWER({fn}.object_name)\n"
        "ORDER BY d.column_name NULLS FIRST"
    )
    comment = (
        "Table and column descriptions of a ratified table by its full UC name. A "
        "row with a null column_name is the table description. uc_describe uses "
        "them for a foreign catalog table, which cannot hold UC comments."
    )
    out = UcFunction(
        fn,
        "uc_describe",
        (FunctionParam("object_name", "STRING", True, "string"),),
        DOC_COLUMNS,
        comment,
        body,
    )
    if out.fq_name != TABLE_DOCS_FUNCTION:
        raise CompileError(f"docs function {out.fq_name} is not {TABLE_DOCS_FUNCTION}")
    return out


def bom_max_depth(ctx: BuildContext) -> int:
    path = next((p for p in ctx.kb.join_paths if p.name == BOM_PATH), None)
    if path is None or path.max_depth is None:
        raise CompileError(f"join path {BOM_PATH!r} needs a max_depth")
    return path.max_depth


def compile_functions(ctx: BuildContext, edges: list[JoinEdge]) -> list[UcFunction]:
    """The four mirrored functions, with the recursive BOM walk."""
    depth = bom_max_depth(ctx)
    return [
        _trace(ctx, depth, True, "trace_supply_exposure"),
        _lead_times(ctx, depth, True, "get_lead_times"),
        _reference(ctx, edges),
        _policy(),
    ]


def compile_bounded(ctx: BuildContext) -> list[UcFunction]:
    """Fallback trace and lead time functions with a fixed-depth BOM walk.

    They replace the recursive ones under the same names when the warehouse
    rejects a recursive CTE inside a SQL function.
    """
    depth = bom_max_depth(ctx)
    return [
        _trace(ctx, depth, False, "trace_supply_exposure"),
        _lead_times(ctx, depth, False, "get_lead_times"),
    ]


def function_statements(functions: list[UcFunction], section: str) -> list[Statement]:
    return [Statement(section, f.create_sql()) for f in functions]


__all__ = [
    "UcFunction",
    "compile_bounded",
    "compile_functions",
    "docs_function",
    "function_statements",
    "uc_column",
    "walk_ctes",
    "warehouse_set_sql",
]
