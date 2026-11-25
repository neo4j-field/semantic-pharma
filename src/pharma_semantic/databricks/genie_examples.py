"""Dev-set example SQL and benchmark options for Genie."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pharma_semantic.databricks.common import (
    REF_SCHEMA,
    CompileError,
)
from pharma_semantic.shared.question_file import (
    QuestionFileError,
    question_key,
    read_question_file,
)

DEV_ID = re.compile(r"DEV\d+")
EVAL_QUESTION_FILES = frozenset({"questions.yaml", "holdout.yaml"})
"""Question files that must never tune the layer: the eval and holdout sets."""
EVAL_QUESTIONS = (
    Path(__file__).resolve().parents[3] / "eval" / "questions" / "questions.yaml"
)
"""The eval set. The dev load reads its question text only to refuse copies."""
DEV_FILE_KEYS = frozenset({"version", "as_of", "questions"})
"""The keys a dev question file may hold. Any other key is an error."""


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


def _squashed(text: str) -> str:
    """The question key with no spaces, so S104 and S-104 compare equal."""
    return question_key(text).replace(" ", "")


def _read_pairs(
    path: Path, kind: str, keys: frozenset[str] | None = None
) -> list[tuple[str, str]]:
    """The file's ``(id, question)`` pairs, read by the shared question reader."""
    try:
        read = read_question_file(path, kind, keys)
    except QuestionFileError as exc:
        raise CompileError(str(exc)) from exc
    return [(entry.id, entry.question) for entry in read.entries]


def load_dev_questions(
    path: Path, *, eval_questions: Path = EVAL_QUESTIONS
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
    if path.name in EVAL_QUESTION_FILES:
        raise CompileError(
            f"{path} is an eval question file. --dev-questions takes the dev set, "
            "eval/questions/dev.yaml."
        )
    pairs = _read_pairs(path, "dev questions", DEV_FILE_KEYS)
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
        (_squashed(text), qid)
        for qid, text in _read_pairs(eval_questions, "eval questions")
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
