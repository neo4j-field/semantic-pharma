"""The curated Genie Agent space: its ``serialized_space`` and the limits report.

The space holds the certified tables, the ratified metric views, the layer
tables Genie needs, join specs, SQL snippets, one text instruction, example SQL
from the C2 dev question set, the mirrored functions and benchmarks.

The field shapes follow the version 2 export format. Text fields are lists of
strings. Every list is sorted the way the export sorts it, so the output is
stable.

Sources for the version 2 format, checked field by field:
- "Use the Genie Agents API", sections "Understanding the serialized_space field"
  and "Validation rules for serialized_space":
  https://docs.databricks.com/aws/en/genie-agents/conversation-api
- databricks-sdk 0.170.0, databricks/sdk/service/dashboards.py (GenieSpace and
  GenieAPI.create_space point to the page above for the JSON format) and
  databricks/sdk/service/genieagents.py (GenieAgentColumnConfig and
  GenieAgentSqlExpression, the structured form of the same fields).

Version 2 renamed two column config fields. ``get_example_values`` became
``enable_format_assistance`` and ``build_value_dictionary`` became
``enable_entity_matching``. A version 2 space that carries a version 1 name is
rejected with INVALID_PARAMETER_VALUE.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pharma_semantic.databricks.common import (
    CERTIFIED,
    REF_SCHEMA,
    CompileError,
    hex_id,
    is_delta,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.functions import UcFunction
from pharma_semantic.databricks.joins import MANY_TO_MANY, MANY_TO_ONE, JoinEdge
from pharma_semantic.databricks.metric_views import MetricView
from pharma_semantic.databricks.uc_metadata import (
    TableDoc,
    certification,
    concept_text,
    policy_text,
    table_policies,
)
from pharma_semantic.shared.knowledge import metric_guidance, policy_columns

SPACE_VERSION = 2
MAX_DATA_SOURCES = 50
MAX_INSTRUCTIONS = 100
MAX_SNIPPETS = 200
MAX_TEXT_CHARS = 25_000

PRIOR_DECISIONS = "prior_decisions"
"""The reference set of earlier answers, read with get_reference."""

SPACE_TITLE = "Pharma semantic layer"
SPACE_DESCRIPTION = (
    "Curated Genie Agent over the certified commercial, market access, field and "
    "supply tables, the ratified metric views and the knowledge functions."
)

EXTRA_SOURCES: dict[str, str] = {
    f"{REF_SCHEMA}.dc_service_regions": (
        "Which distribution center serves which states (BR-REGION-01). Join an "
        "account's state to a DC with ARRAY_CONTAINS(states, state), then to "
        "supply_demo.dbo.dc for the region."
    ),
}
"""Layer tables added to the space because dev questions need them."""

CODE_SUFFIXES = ("_cd", "_typ", "_stat", "_flg", "_grp", "_tier")
CODE_COLUMNS = frozenset(
    {"brand_nm", "spclty", "team", "region", "status", "mkt_def", "fqtr", "tier"}
)
"""Low-cardinality columns that get format assistance and entity matching."""

DEV_ID = re.compile(r"DEV\d+")
EVAL_QUESTION_FILES = frozenset({"questions.yaml", "holdout.yaml"})
"""Question files that must never tune the layer: the eval and holdout sets."""
EVAL_QUESTIONS = (
    Path(__file__).resolve().parents[3] / "eval" / "questions" / "questions.yaml"
)
"""The eval set. The dev load reads its question text only to refuse copies."""
DEV_FILE_KEYS = frozenset({"version", "as_of", "questions"})
"""The keys a dev question file may hold. Any other key is an error."""

_ROW_TYPES = {
    MANY_TO_ONE: "FROM_RELATIONSHIP_TYPE_MANY_TO_ONE",
    MANY_TO_MANY: "FROM_RELATIONSHIP_TYPE_MANY_TO_MANY",
}


def _dev_sql(as_of: str) -> dict[str, str]:
    """Example SQL authored for the C2 dev questions, keyed by question id.

    DEV08 has no example on purpose. Its expected answer is a refusal that the
    IC goal row filter and the text instruction produce.
    """
    year = as_of[:4]
    valid = (
        f"b.eff_from <= DATE'{as_of}' "
        f"AND COALESCE(b.eff_to, DATE'9999-12-31') >= DATE'{as_of}'"
    )
    return {
        "DEV01": f"""\
WITH last_weeks AS (
  SELECT DISTINCT wk_end_dt FROM pharma_demo.raw_3p.rxt_wkly
  ORDER BY wk_end_dt DESC LIMIT 4
)
SELECT d.region, SUM(r.trx_qty) AS trx
FROM pharma_demo.raw_3p.rxt_wkly AS r
JOIN last_weeks AS w ON w.wk_end_dt = r.wk_end_dt
JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = r.prod_ndc11
JOIN pharma_demo.core.prescriber AS pr ON pr.prscrbr_me = r.prscrbr_me
JOIN pharma_demo.core.account AS a ON a.account_id = pr.account_id
JOIN {REF_SCHEMA}.dc_service_regions AS s ON ARRAY_CONTAINS(s.states, a.state)
JOIN supply_demo.dbo.dc AS d ON d.dc_id = s.dc_id
WHERE UPPER(p.brand_nm) = 'GLAUCEX'
GROUP BY d.region
ORDER BY d.region""",
        "DEV02": """\
SELECT s.supplier_id, s.supplier_nm, COUNT(*) AS open_purchase_orders,
  SUM(po.qty) AS open_quantity
FROM supply_demo.dbo.purch_ord AS po
JOIN supply_demo.dbo.supplier AS s ON s.supplier_id = po.supplier_id
WHERE po.status = 'OPEN'
GROUP BY s.supplier_id, s.supplier_nm
ORDER BY open_quantity DESC, s.supplier_id
LIMIT 10""",
        "DEV03": """\
SELECT district, MEASURE(call_plan_adherence) AS call_plan_adherence
FROM pharma_semantic.metrics.call_plan_adherence
WHERE fiscal_quarter = '2026Q3'
GROUP BY district
ORDER BY district""",
        "DEV04": f"""\
SELECT s.supplier_id, s.supplier_nm, COUNT(*) AS closed_purchase_orders,
  AVG(po.qty) AS avg_quantity
FROM supply_demo.dbo.purch_ord AS po
JOIN supply_demo.dbo.supplier AS s ON s.supplier_id = po.supplier_id
WHERE po.status = 'CLOSED' AND YEAR(po.order_dt) = {year}
GROUP BY s.supplier_id, s.supplier_nm
HAVING COUNT(*) >= 10
ORDER BY avg_quantity DESC, closed_purchase_orders DESC, s.supplier_id
LIMIT 3""",
        "DEV05": f"""\
SELECT p.pack_desc, SUM(ws.units) AS units_shipped
FROM supply_demo.dbo.whslr_ship AS ws
JOIN supply_demo.dbo.material_ndc_xref AS x ON x.material_id = ws.material_id
JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = REPLACE(x.ndc, '-', '')
WHERE ws.dc_id = 'DC-WEST'
  AND UPPER(p.brand_nm) = 'CYCLOSPORINE OS'
  AND ws.ship_dt BETWEEN DATE'{year}-09-01' AND DATE'{year}-09-30'
GROUP BY p.pack_desc
ORDER BY p.pack_desc""",
        "DEV06": """\
SELECT spclty, COUNT(*) AS prescribers,
  COUNT(*) / SUM(COUNT(*)) OVER () AS prescriber_share
FROM pharma_demo.core.prescriber
GROUP BY spclty
ORDER BY spclty""",
        "DEV07": f"""\
WITH RECURSIVE tree (material_id, parent_material_id, level, path)
MAX RECURSION LEVEL 10 AS (
  SELECT b.child_material_id, b.parent_material_id, 1,
    ARRAY(b.parent_material_id, b.child_material_id)
  FROM supply_demo.dbo.bom AS b
  WHERE b.parent_material_id = 'FG-3078' AND {valid}
  UNION ALL
  SELECT b.child_material_id, b.parent_material_id, t.level + 1,
    CONCAT(t.path, ARRAY(b.child_material_id))
  FROM tree AS t
  JOIN supply_demo.dbo.bom AS b ON b.parent_material_id = t.material_id
  WHERE {valid} AND t.level < 10
    AND NOT ARRAY_CONTAINS(t.path, b.child_material_id)
)
SELECT t.level, t.material_id, m.material_desc, m.material_typ,
  t.parent_material_id
FROM tree AS t
JOIN supply_demo.dbo.material AS m ON m.material_id = t.material_id
ORDER BY t.level, t.material_id""",
        "DEV09": """\
SELECT pbm_nm, COUNT(DISTINCT plan_id) AS plans
FROM pharma_demo.core.payer_spine
GROUP BY pbm_nm
ORDER BY plans DESC, pbm_nm""",
        "DEV10": f"""\
SELECT ch.chnl_nm, COUNT(*) AS claim_lines, SUM(c.oop_amt) AS out_of_pocket
FROM pharma_demo.raw_3p.clmlns_adj AS c
JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = c.prod_ndc11
JOIN pharma_demo.core.payer_spine AS ps ON ps.plan_id = c.plan_id
JOIN pharma_demo.ref.chnl AS ch ON ch.chnl_cd = ps.chnl_cd
WHERE UPPER(p.brand_nm) = 'PRESSURA'
  AND c.clm_dt BETWEEN DATE'{year}-04-01' AND DATE'{year}-06-30'
GROUP BY ch.chnl_nm
ORDER BY ch.chnl_nm""",
    }


@dataclass(frozen=True)
class DevQuestion:
    """One C2 dev question, with the fields the compile reads."""

    id: str
    question: str

    def __post_init__(self) -> None:
        if not DEV_ID.fullmatch(self.id):
            raise CompileError(f"{self.id!r} is not a DEV id, such as DEV01")
        if not question_key(self.question):
            raise CompileError(f"{self.id} has no question text")


def question_key(text: str) -> str:
    """Fold a question's text for comparison.

    The text is NFKC normalized, format characters such as zero-width spaces
    are dropped, and the rest is casefolded. Each run of characters that are
    not letters or digits becomes one space.
    """
    text = unicodedata.normalize("NFKC", text)
    text = "".join(c for c in text if unicodedata.category(c) != "Cf")
    return re.sub(r"[\W_]+", " ", text.casefold()).strip()


def _squashed(text: str) -> str:
    """The question key with no spaces, so S104 and S-104 compare equal."""
    return question_key(text).replace(" ", "")


def _read_questions(
    path: Path, kind: str, keys: frozenset[str] | None = None
) -> list[tuple[str, str]]:
    """Read a question file's ``(id, question)`` pairs.

    The file must be a mapping with a non-empty ``questions`` list, and each
    entry needs a text id and question. When ``keys`` is given, the file may
    hold no other top-level key.
    """
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise CompileError(
            f"cannot read the {kind} questions at {path}: {exc}"
        ) from exc
    except yaml.YAMLError as exc:
        raise CompileError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise CompileError(f"{path} is not a mapping with a 'questions' list")
    if keys is not None and (extra := sorted(set(data) - keys)):
        raise CompileError(f"{path} has unknown keys {extra}")
    questions = data.get("questions")
    if not isinstance(questions, list):
        raise CompileError(f"{path}: 'questions' is not a list")
    if not questions:
        raise CompileError(f"{path} has no questions")
    pairs = []
    for n, q in enumerate(questions, 1):
        if not isinstance(q, dict):
            raise CompileError(f"{path}: question {n} is not a mapping")
        qid, text = q.get("id"), q.get("question")
        if not isinstance(qid, str) or not isinstance(text, str):
            raise CompileError(f"{path}: question {n} needs a text id and question")
        if not question_key(text):
            raise CompileError(f"{path}: question {qid} has no question text")
        pairs.append((qid, text))
    return pairs


def load_dev_questions(
    path: Path | None, *, eval_questions: Path = EVAL_QUESTIONS
) -> list[DevQuestion]:
    """Read the C2 dev questions whose example SQL goes into the space.

    Only the dev set may tune the layer. The eval and holdout question files are
    refused. So is a file with a question id that is not a DEV id, a repeated
    id, or a question that holds the text of an eval question. The text check
    compares question keys with their spaces removed, so added punctuation,
    lookalike characters and a prefix such as "Please:" do not hide a copy. A
    missing, empty or malformed file is an error. The holdout file is never
    read here, and a test checks the dev set against it instead.
    """
    if path is None:
        return []
    if path.name in EVAL_QUESTION_FILES:
        raise CompileError(
            f"{path} is an eval question file. --dev-questions takes the dev set, "
            "eval/questions/dev.yaml."
        )
    pairs = _read_questions(path, "dev", DEV_FILE_KEYS)
    others = sorted(qid for qid, _ in pairs if not DEV_ID.fullmatch(qid))
    if others:
        raise CompileError(
            f"{path} holds questions that are not dev questions: {others}. "
            "--dev-questions takes only DEV ids, such as DEV01."
        )
    seen: set[str] = set()
    for qid, _ in pairs:
        if qid in seen:
            raise CompileError(f"{path} repeats the id {qid}")
        seen.add(qid)
    questions = [DevQuestion(qid, text) for qid, text in pairs]
    evals = [
        (_squashed(text), qid) for qid, text in _read_questions(eval_questions, "eval")
    ]
    copies = [
        f"{q.id} has the text of eval question {eval_id}"
        for q in questions
        for key, eval_id in evals
        if key in _squashed(q.question)
    ]
    if copies:
        raise CompileError(
            f"{path}: {'; '.join(copies)}. A dev question must not repeat an eval "
            "question."
        )
    return questions


def _benchmark_dims() -> dict[str, str]:
    return {
        "trx_share_by_market": "brand",
        "paid_rate": "payer",
        "rejection_rate": "channel",
        "rejection_rate_by_group": "rate_group",
        "abandonment_after_rejection": "brand",
        "ic_attainment": "team",
        "call_plan_adherence": "team",
        "late_ship_rate": "supplier",
        "days_of_supply": "dc_name",
        "qualified_supplier_count": "material",
    }


@dataclass
class GenieBuild:
    space: dict[str, Any]
    trims: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)
    dev_examples: list[str] = field(default_factory=list)
    dev_skipped: list[str] = field(default_factory=list)


def _column_configs(
    uc_name: str, columns: list[str], docs: dict[str, str]
) -> list[dict[str, Any]]:
    """Column descriptions, plus format assistance and entity matching for codes.

    Every documented column carries its description, the text of its UC column
    comment. A foreign catalog table cannot hold UC comments, so for it the space
    is where Genie reads them. Format assistance samples example values so Genie
    learns a code-like column's format. Entity matching indexes the values so
    Genie can match them in a question.
    """
    out = []
    for name in columns:
        col = name if is_delta(uc_name) else name.lower()
        low = col.lower()
        config: dict[str, Any] = {"column_name": col}
        if text := docs.get(name):
            config["description"] = [text]
        if low in CODE_COLUMNS or low.endswith(CODE_SUFFIXES):
            config["enable_format_assistance"] = True
            config["enable_entity_matching"] = True
        if len(config) > 1:
            out.append(config)
    return sorted(out, key=lambda c: c["column_name"])


def _unratified_metrics(ctx: BuildContext) -> list[str]:
    """Each metric that is not ratified, with its status, so Genie refuses it.

    None of them is a data source of the space, so none is a usable measure.
    """
    metrics = ctx.kb.metrics()
    lines = ["Metrics you must not report"]
    for link in sorted(ctx.kb.metric_links, key=lambda m: m.name):
        guidance = metric_guidance(link.status, link.variant_of)
        if guidance is None:
            continue
        metric = metrics.get(link.name)
        if metric is None:
            raise CompileError(f"metric link {link.name} has no metric")
        variant = f", a variant of {link.variant_of}" if link.variant_of else ""
        lines.append(
            f"- {link.name} [status: {link.status}]{variant}, from "
            f"{link.ratified_by}. {metric.description.strip()} {guidance}"
        )
    if len(lines) == 1:
        lines.append("- None.")
    return lines


def _policies_by_table(ctx: BuildContext) -> list[str]:
    """Each governed table with the policies that restrict it, as on its tags."""
    lines = ["Policies by table"]
    for entry in ctx.tables():
        policies = table_policies(ctx, entry.fq_name)
        if not policies:
            continue
        names = []
        for p in policies:
            columns = _uc_columns(entry.fq_name, policy_columns(p, entry.fq_name))
            on = f" on {', '.join(columns)}" if columns else ""
            names.append(f"{p.id} ({p.effect}{on})")
        lines.append(f"- {uc_table(entry.fq_name)}: {', '.join(names)}.")
    return lines


def _permitted_rows(ctx: BuildContext) -> list[str]:
    """For each table of an ``allow_only`` policy, the roles that see its rows."""
    lines = []
    for p in sorted(ctx.kb.policies, key=lambda p: p.id):
        if p.effect != "allow_only" or not p.permits_roles:
            continue
        who = " and ".join(p.permits_roles)
        for table in p.tables:
            lines.append(
                f"- Rows of {uc_table(table)} are visible only to {who}. An empty "
                "result for another role means the policy hid the rows. Say so "
                "instead of reporting zero."
            )
    return lines


def _uc_columns(table: str, columns: Iterable[str]) -> list[str]:
    return [uc_column(f"{table}.{col}")[1] for col in columns]


def _concepts(ctx: BuildContext) -> list[str]:
    """Each concept with the words a question may use for it and its id prefixes."""
    lines = [
        "Concepts",
        "- A question may name a concept by a synonym, or by an id that starts "
        "with one of its id prefixes, such as RM-221 for a material.",
    ]
    for c in sorted(ctx.kb.concepts, key=lambda c: c.name):
        if not c.synonyms and not c.id_prefixes:
            continue
        where = "; ".join(
            f"{uc_table(m.table)} ({', '.join(_uc_columns(m.table, m.columns))})"
            for m in c.maps_to
        )
        lines.append(f"- {concept_text(c)} Columns: {where}.")
    return lines


def _prior_decisions(ctx: BuildContext, functions: list[UcFunction]) -> list[str]:
    """How to read the prior decisions, the arm D side of arm N's similar past
    answers."""
    spec = next((s for s in ctx.kb.imported_sets if s.name == PRIOR_DECISIONS), None)
    reference = next((f for f in functions if f.name == "get_reference"), None)
    if spec is None or reference is None:
        raise CompileError("prior decisions need their set and get_reference")
    return [
        "Prior decisions",
        "- Earlier answers are kept as prior decisions, each with "
        f"{', '.join(spec.fields)}.",
        f"- Read them with {reference.fq_name}('{PRIOR_DECISIONS}', NULL), or one "
        f"by its {', '.join(spec.key)} as the key. The agent reads them with the "
        f"uc_get_reference tool and set_name {PRIOR_DECISIONS}.",
        "- If a prior decision answered a similar question, start from it and say "
        "which one you used.",
    ]


def text_instruction(
    ctx: BuildContext, views: list[MetricView], functions: list[UcFunction]
) -> str:
    kb = ctx.kb
    lines = [
        "You answer questions over a pharma commercial and supply data estate.",
        f"Data is current as of {ctx.as_of}. Read relative dates against that day.",
        "",
        "Metrics",
        "- Use the metric views for every ratified metric. Query them with "
        "MEASURE(<name>) and GROUP BY the dimensions you need.",
    ]
    for v in views:
        if v.ratified:
            lines.append(f"- {v.name}: {v.fq_name}.")
    lines += ["", *_unratified_metrics(ctx), "", "Model guidance"]
    for model in kb.semantic_models:
        lines.append(f"- {model.name}: {model.instructions}")
    lines += ["", "Business rules"]
    for r in sorted(kb.business_rules, key=lambda r: r.id):
        lines.append(f"- {r.id} {r.name}: {r.text}")
    lines += ["", "Tables you must not use for reported numbers"]
    for s in sorted(kb.table_status, key=lambda s: s.table):
        repl = f" Use {uc_table(s.replaced_by)} instead." if s.replaced_by else ""
        why = f" {s.reason}" if s.reason else ""
        lines.append(f"- {uc_table(s.table)} is {s.status}.{why}{repl}")
    lines += ["", "Policies"]
    for p in sorted(kb.policies, key=lambda p: p.id):
        lines.append(f"- {policy_text(p)}")
    lines += [
        *_permitted_rows(ctx),
        "",
        *_policies_by_table(ctx),
        "",
        *_concepts(ctx),
        "",
        *_prior_decisions(ctx, functions),
        "",
        "Functions",
    ]
    for f in functions:
        params = ", ".join(p.name for p in f.params)
        lines.append(f"- {f.fq_name}({params}): {f.comment}")
    lines += [
        "",
        "Cross-platform joins",
        "- Fabric NDCs are dashed. Strip the dashes with REPLACE(ndc, '-', '') "
        "before you join to pharma_demo.core.product.prod_ndc11.",
        "- Follow only current BOM edges: eff_from on or before the as-of date and "
        "eff_to null or on or after it.",
    ]
    return "\n".join(lines) + "\n"


def _join_specs(edges: list[JoinEdge], in_space: set[str]) -> list[dict[str, Any]]:
    out = []
    for e in edges:
        lt, lc = uc_column(e.left)
        rt, rc = uc_column(e.right)
        if lt not in in_space or rt not in in_space:
            continue
        left_alias = lt.rsplit(".", 1)[1]
        right_alias = e.right_alias or rt.rsplit(".", 1)[1]
        left_expr = (
            e.left_expr.format(alias=f"`{left_alias}`")
            if e.left_expr
            else f"`{left_alias}`.`{lc}`"
        )
        cond = f"{left_expr} = `{right_alias}`.`{rc}`"
        out.append(
            {
                "id": hex_id("join", e.left, e.right, e.left_expr or ""),
                "left": {"identifier": lt, "alias": left_alias},
                "right": {"identifier": rt, "alias": right_alias},
                "sql": [cond, f"--rt={_ROW_TYPES[e.cardinality]}--"],
                "comment": [e.note or f"From join path: {e.source}."],
            }
        )
    return sorted(out, key=lambda j: j["id"])


def _snippets(as_of: str) -> dict[str, list[dict[str, Any]]]:
    def item(
        kind: str, name: str, sql: str, display: str, synonyms: list[str], note: str
    ) -> dict[str, Any]:
        out: dict[str, Any] = {"id": hex_id("snippet", kind, name)}
        if kind != "filter":
            # Expressions and measures carry an alias in the version 2 format.
            out["alias"] = name
        out |= {
            "sql": [sql],
            "display_name": display,
            "synonyms": synonyms,
            "instruction": [note],
        }
        return out

    filters = [
        item(
            "filter",
            "exclude_reversals",
            "clmlns_adj.adj_stat <> 'V'",
            "Exclude reversed claims",
            ["adjudicated claims", "non-reversed claims"],
            "Paid and rejection rates exclude reversals.",
        ),
        item(
            "filter",
            "current_bom_edges",
            f"bom.eff_from <= DATE'{as_of}' AND COALESCE(bom.eff_to, "
            f"DATE'9999-12-31') >= DATE'{as_of}'",
            "Current BOM edges",
            ["active BOM", "current bill of materials"],
            "Superseded BOM rows must not be followed.",
        ),
        item(
            "filter",
            "closed_purchase_orders",
            "purch_ord.status = 'CLOSED'",
            "Closed purchase orders",
            ["closed POs", "completed orders"],
            "The late-ship rate counts closed purchase orders only.",
        ),
        item(
            "filter",
            "qualified_suppliers",
            "supplier_material.qualified_flg = 'Y'",
            "Qualified suppliers",
            ["approved suppliers", "qualified sources"],
            "Only qualified suppliers count as sources.",
        ),
    ]
    expressions = [
        item(
            "expression",
            "ndc11_from_dashed",
            "REPLACE(material_ndc_xref.ndc, '-', '')",
            "NDC11 from a dashed NDC",
            ["undashed NDC", "ndc11"],
            "Joins Fabric NDCs to pharma_demo.core.product.prod_ndc11.",
        ),
        item(
            "expression",
            "fiscal_quarter_of_call",
            "CONCAT(YEAR(call_act.call_dt), 'Q', QUARTER(call_act.call_dt))",
            "Fiscal quarter of a call",
            ["call quarter"],
            "Fiscal quarters follow calendar quarters, for example 2026Q3.",
        ),
    ]
    return {
        "filters": sorted(filters, key=lambda s: s["id"]),
        "expressions": sorted(expressions, key=lambda s: s["id"]),
        "measures": [],
    }


def build_space(
    ctx: BuildContext,
    docs: list[TableDoc],
    views: list[MetricView],
    functions: list[UcFunction],
    edges: list[JoinEdge],
    dev_questions: Sequence[DevQuestion],
) -> GenieBuild:
    trims: list[str] = []
    certified = {t for t, v in certification(ctx).items() if v == CERTIFIED}
    columns_of = {
        uc_table(t.fq_name): [c.name for c in t.columns] for t in ctx.tables()
    }
    tables: list[dict[str, Any]] = []
    for doc in sorted(docs, key=lambda d: d.uc_name):
        if doc.uc_name not in certified:
            continue
        tables.append(
            {
                "identifier": doc.uc_name,
                "description": [doc.comment],
                "column_configs": _column_configs(
                    doc.uc_name, columns_of[doc.uc_name], doc.columns
                ),
            }
        )
    for name, text in sorted(EXTRA_SOURCES.items()):
        tables.append({"identifier": name, "description": [text], "column_configs": []})
    tables.sort(key=lambda t: t["identifier"])
    metric_views: list[dict[str, Any]] = sorted(
        (
            {
                "identifier": v.fq_name,
                "description": [str(v.definition.get("comment", ""))],
                "column_configs": [],
            }
            for v in views
            if v.ratified
        ),
        key=lambda m: m["identifier"],
    )
    in_space = {t["identifier"] for t in tables}
    sources = len(tables) + len(metric_views)
    if sources > MAX_DATA_SOURCES:
        raise CompileError(f"Genie space has {sources} data sources, over the limit")

    dev_sql = _dev_sql(ctx.as_of)
    examples: list[dict[str, Any]] = []
    used, skipped = [], []
    for q in sorted(dev_questions, key=lambda q: q.id):
        sql = dev_sql.get(q.id)
        if sql is None:
            skipped.append(q.id)
            continue
        used.append(q.id)
        examples.append(
            {
                "id": hex_id("example", q.id),
                "question": [q.question],
                "sql": [line + "\n" for line in sql.splitlines()],
            }
        )
    examples.sort(key=lambda e: e["id"])
    unknown = sorted(set(dev_sql) - {q.id for q in dev_questions})
    if unknown:
        raise CompileError(f"example SQL for unknown dev questions: {unknown}")

    sql_functions = sorted(
        (
            {"id": hex_id("function", f.fq_name), "identifier": f.fq_name}
            for f in functions
        ),
        key=lambda f: (f["id"], f["identifier"]),
    )
    text = text_instruction(ctx, views, functions)
    if len(text) > MAX_TEXT_CHARS:
        raise CompileError(
            f"text instruction has {len(text)} characters, over the limit"
        )
    text_instructions = [
        {
            "id": hex_id("text", "main"),
            "content": [line + "\n" for line in text.splitlines()],
        }
    ]
    joins = _join_specs(edges, in_space)
    snippets = _snippets(ctx.as_of)

    instruction_count = 1 + len(examples) + len(sql_functions)
    if instruction_count > MAX_INSTRUCTIONS:
        raise CompileError(f"{instruction_count} instructions, over the limit")
    contributors = [
        ("data sources", sources),
        ("join specs", len(joins)),
        *((f"sql_snippets.{kind}", len(items)) for kind, items in snippets.items()),
        *(
            (f"column configs of {t['identifier']}", len(t["column_configs"]))
            for t in tables
        ),
    ]
    snippet_count = sum(n for _, n in contributors)
    if snippet_count > MAX_SNIPPETS:
        biggest = sorted(contributors, key=lambda c: (-c[1], c[0]))[:5]
        raise CompileError(
            f"the Genie space has {snippet_count} knowledge store snippets, over "
            f"the limit of {MAX_SNIPPETS} per space. The biggest contributors: "
            + ", ".join(f"{label} ({n})" for label, n in biggest)
            + "."
        )

    dims = _benchmark_dims()
    benchmarks: list[dict[str, Any]] = []
    for v in views:
        if not v.ratified:
            continue
        dim = dims.get(v.name)
        if dim is None:
            raise CompileError(f"metric view {v.name} has no benchmark dimension")
        display = str(v.definition["measures"][0].get("display_name", v.name))
        sql = (
            f"SELECT {dim}, MEASURE({v.name}) AS {v.name}\nFROM {v.fq_name}\n"
            f"GROUP BY {dim}\nORDER BY {dim}"
        )
        benchmarks.append(
            {
                "id": hex_id("benchmark", v.name),
                "question": [
                    f"What is the {display.lower()} by {dim.replace('_', ' ')}?"
                ],
                "answer": [
                    {
                        "format": "SQL",
                        "content": [line + "\n" for line in sql.splitlines()],
                    }
                ],
            }
        )
    benchmarks.sort(key=lambda b: b["id"])

    sample = sorted(
        (q.question for q in dev_questions if q.id in used),
    )[:5]
    space: dict[str, Any] = {
        "version": SPACE_VERSION,
        "config": {
            "sample_questions": [
                {"id": hex_id("sample", s), "question": [s]} for s in sample
            ]
        },
        "data_sources": {"tables": tables, "metric_views": metric_views},
        "instructions": {
            "text_instructions": text_instructions,
            "example_question_sqls": examples,
            "sql_functions": sql_functions,
            "join_specs": joins,
            "sql_snippets": snippets,
        },
        "benchmarks": {"questions": benchmarks},
    }
    space["config"]["sample_questions"].sort(key=lambda s: s["id"])
    counts = {
        "data_sources": sources,
        "tables": len(tables),
        "metric_views": len(metric_views),
        "instructions": instruction_count,
        "example_sql": len(examples),
        "functions": len(sql_functions),
        "knowledge_snippets": snippet_count,
        "join_specs": len(joins),
        "sql_snippets": sum(len(v) for v in snippets.values()),
        "text_instruction_chars": len(text),
        "benchmarks": len(benchmarks),
    }
    return GenieBuild(space, trims, counts, used, skipped)


def space_request(serialized: str) -> dict[str, Any]:
    """The body of the create and update calls. ``serialized`` is the JSON string."""
    return {
        "title": SPACE_TITLE,
        "description": SPACE_DESCRIPTION,
        "warehouse_id": "{{WAREHOUSE_ID}}",
        "parent_path": "{{PARENT_PATH}}",
        "serialized_space": serialized,
    }


__all__ = [
    "MAX_DATA_SOURCES",
    "MAX_INSTRUCTIONS",
    "MAX_SNIPPETS",
    "MAX_TEXT_CHARS",
    "DevQuestion",
    "GenieBuild",
    "build_space",
    "load_dev_questions",
    "question_key",
    "space_request",
    "text_instruction",
]
