"""Metric views compiled from the shared semantic model metrics.

Each knowledge metric becomes one metric view in ``pharma_semantic.metrics``.
The source of every view is a SQL query that flattens the joins the metric
needs, so the measure can use the knowledge expression with its dataset
prefixes removed. Five metrics need an authored measure, because their
knowledge expression uses a ``:parameter`` or aggregates across sources. The
compile report lists each one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

import yaml

from pharma_semantic.databricks.common import (
    METRICS_SCHEMA,
    CompileError,
    Statement,
)
from pharma_semantic.databricks.context import BuildContext

MV_VERSION = "1.1"

PERCENT = {"type": "percentage", "decimal_places": {"type": "exact", "places": 1}}
COUNT = {"type": "number", "decimal_places": {"type": "exact", "places": 0}}
DAYS = {"type": "number", "decimal_places": {"type": "exact", "places": 1}}


@dataclass(frozen=True)
class Dim:
    name: str
    expr: str
    display_name: str
    synonyms: tuple[str, ...] = ()
    comment: str = ""


@dataclass(frozen=True)
class MetricSpec:
    """The Databricks shape of one knowledge metric."""

    source: str
    dims: tuple[Dim, ...]
    display_name: str
    synonyms: tuple[str, ...]
    fmt: dict[str, Any]
    measure: str | None = None
    """An authored measure. ``None`` means translate the knowledge expression."""
    filter: str | None = None
    usage: str = ""
    """Guidance for callers, added to the view comment."""
    notes: tuple[str, ...] = field(default=())
    """Why the measure or source differs from the knowledge, for the report."""


def _q(year_expr: str) -> str:
    return f"CONCAT(YEAR({year_expr}), 'Q', QUARTER({year_expr}))"


_CLAIMS_SOURCE = """\
SELECT
  c.clm_id, c.clm_dt, c.prod_ndc11, c.plan_id, c.adj_stat, c.rej_rsn_cd,
  c.abndn_flg, c.sec_pyr_flg, c.pat_typ,
  p.brand_nm, p.pack_desc, p.co_flg,
  s.plan_nm, s.payer_nm, s.pbm_nm, s.chnl_cd,
  r.rej_desc, r.rej_grp
FROM pharma_demo.raw_3p.clmlns_adj AS c
LEFT JOIN pharma_demo.core.product AS p ON c.prod_ndc11 = p.prod_ndc11
LEFT JOIN pharma_demo.core.payer_spine AS s ON c.plan_id = s.plan_id
LEFT JOIN pharma_demo.ref.rej_code AS r ON c.rej_rsn_cd = r.rej_rsn_cd"""

_CLAIM_DIMS: tuple[Dim, ...] = (
    Dim("claim_date", "clm_dt", "Claim date"),
    Dim("claim_month", "DATE_TRUNC('MONTH', clm_dt)", "Claim month", ("month",)),
    Dim("claim_quarter", _q("clm_dt"), "Claim quarter", ("quarter",)),
    Dim("brand", "brand_nm", "Brand", ("product", "drug")),
    Dim("pack", "pack_desc", "Pack"),
    Dim("ndc11", "prod_ndc11", "NDC11", ("NDC",)),
    Dim("plan_id", "plan_id", "Plan ID"),
    Dim("plan_name", "plan_nm", "Plan", ("health plan",)),
    Dim("payer", "payer_nm", "Payer", ("payor", "insurer")),
    Dim("pbm", "pbm_nm", "PBM", ("pharmacy benefit manager",)),
    Dim("channel", "chnl_cd", "Channel", ("book of business", "line of business")),
    Dim(
        "adjudication_status",
        "adj_stat",
        "Adjudication status",
        comment="P paid, R rejected, V reversed.",
    ),
    Dim("reject_code", "rej_rsn_cd", "Reject code"),
    Dim("reject_group", "rej_grp", "Reject group", ("rejection category",)),
)

_SUPPLIER_SOURCE = """\
SELECT
  sm.supplier_id, sm.material_id, sm.qualified_flg, sm.primary_flg,
  s.supplier_nm, s.country, s.tier,
  m.material_desc, m.material_typ
FROM supply_demo.dbo.supplier_material AS sm
LEFT JOIN supply_demo.dbo.supplier AS s ON sm.supplier_id = s.supplier_id
LEFT JOIN supply_demo.dbo.material AS m ON sm.material_id = m.material_id"""


def _specs(as_of: str) -> dict[str, MetricSpec]:
    as_of_lit = f"DATE'{as_of}'"
    rejection_rate_dims = _CLAIM_DIMS
    return {
        "trx_share_by_market": MetricSpec(
            source="""\
WITH brand_market AS (
  SELECT DISTINCT d.mkt_def, p.brand_nm AS share_brand
  FROM pharma_demo.biz.mkt_def_driver AS d
  JOIN pharma_demo.core.product AS p ON d.prod_ndc11 = p.prod_ndc11
)
SELECT
  x.wk_end_dt, x.prod_ndc11, x.plan_id, x.chnl_cd, x.prscrbr_me, x.trx_qty,
  x.nrx_qty, p.brand_nm, d.mkt_def, bm.share_brand, pr.terr_id
FROM pharma_demo.raw_3p.rxt_wkly AS x
JOIN pharma_demo.biz.mkt_def_driver AS d
  ON x.prod_ndc11 = d.prod_ndc11
  AND x.wk_end_dt BETWEEN d.eff_from AND COALESCE(d.eff_to, DATE'9999-12-31')
JOIN brand_market AS bm ON d.mkt_def = bm.mkt_def
LEFT JOIN pharma_demo.core.product AS p ON x.prod_ndc11 = p.prod_ndc11
LEFT JOIN pharma_demo.core.prescriber AS pr ON x.prscrbr_me = pr.prscrbr_me""",
            dims=(
                Dim(
                    "brand",
                    "share_brand",
                    "Brand",
                    ("share brand", "product"),
                    "The brand whose share is measured. Always group or filter by "
                    "brand.",
                ),
                Dim("market", "mkt_def", "Market", ("market definition", "category")),
                Dim("week_end_date", "wk_end_dt", "Week ending", ("week",)),
                Dim("month", "DATE_TRUNC('MONTH', wk_end_dt)", "Month"),
                Dim("quarter", _q("wk_end_dt"), "Quarter"),
                Dim("channel", "chnl_cd", "Channel"),
                Dim("plan_id", "plan_id", "Plan ID"),
                Dim("territory", "terr_id", "Territory", ("terr",)),
            ),
            display_name="TRx share of market",
            synonyms=("market share", "share", "TRx share", "share of market"),
            fmt=PERCENT,
            measure=(
                "SUM(CASE WHEN brand_nm = share_brand THEN trx_qty ELSE 0 END) / "
                "NULLIF(SUM(trx_qty), 0)"
            ),
            usage="Every prescription row repeats once per brand in its market, so "
            "always group or filter by brand.",
            notes=(
                "The knowledge expression uses :brand and names the market join in a "
                "SQL comment. The view fans each row out to the brands of its market "
                "and measures share per brand.",
                "Market rows join on eff_from to eff_to holding the week.",
            ),
        ),
        "paid_rate": MetricSpec(
            source=_CLAIMS_SOURCE,
            dims=_CLAIM_DIMS,
            display_name="Paid rate",
            synonyms=("approval rate", "paid claim rate", "pull-through"),
            fmt=PERCENT,
        ),
        "paid_rate_rep_v1": MetricSpec(
            source=_CLAIMS_SOURCE,
            dims=_CLAIM_DIMS,
            display_name="Paid rate (unratified rep report v1)",
            synonyms=(),
            fmt=PERCENT,
            usage="Unratified. It counts reversals in the denominator. Use paid_rate "
            "for reported numbers.",
        ),
        "rejection_rate": MetricSpec(
            source=_CLAIMS_SOURCE,
            dims=rejection_rate_dims,
            display_name="Rejection rate",
            synonyms=("reject rate", "denial rate", "claim rejection rate"),
            fmt=PERCENT,
        ),
        "rejection_rate_by_group": MetricSpec(
            source=_CLAIMS_SOURCE.replace(
                "FROM pharma_demo.raw_3p.clmlns_adj AS c",
                "  , g.rej_grp AS rate_group\n"
                "FROM pharma_demo.raw_3p.clmlns_adj AS c\n"
                "CROSS JOIN (SELECT DISTINCT rej_grp FROM pharma_demo.ref.rej_code) "
                "AS g",
            ),
            dims=(
                Dim(
                    "rate_group",
                    "rate_group",
                    "Rejection group",
                    ("reject group", "rejection reason group"),
                    "The rejection group being measured.",
                ),
                *_CLAIM_DIMS,
            ),
            display_name="Rejection rate by group",
            synonyms=("rejection rate by reason", "reject rate by group"),
            fmt=PERCENT,
            measure=(
                "SUM(CASE WHEN adj_stat = 'R' AND rej_grp = rate_group THEN 1 ELSE 0 "
                "END) / NULLIF(SUM(CASE WHEN adj_stat IN ('P', 'R') THEN 1 ELSE 0 END) "
                "/ COUNT(DISTINCT rate_group), 0)"
            ),
            usage="Group or filter by rate_group. The denominator is every paid or "
            "rejected claim, not only the claims in the group.",
            notes=(
                "The knowledge expression uses :group. The view fans each claim out "
                "to every rejection group and divides the denominator by the number "
                "of groups in scope.",
            ),
        ),
        "abandonment_after_rejection": MetricSpec(
            source=_CLAIMS_SOURCE,
            dims=_CLAIM_DIMS,
            display_name="Abandonment after rejection",
            synonyms=("abandonment rate", "walk-away rate", "rejected abandonment"),
            fmt=PERCENT,
        ),
        "ic_attainment": MetricSpec(
            source=f"""\
SELECT
  g.rep_id, g.brand_nm AS goal_brand, g.fqtr, g.trx_goal,
  r.rep_nm, r.team, r.terr_id AS rep_terr_id, r.district_id,
  x.wk_end_dt, x.trx_qty
FROM pharma_demo.core.ic_goal AS g
JOIN pharma_demo.core.rep_roster AS r ON g.rep_id = r.rep_id
LEFT JOIN (
  SELECT pr.prscrbr_me, pr.terr_id, t.district_id
  FROM pharma_demo.core.prescriber AS pr
  LEFT JOIN pharma_demo.core.territory AS t ON pr.terr_id = t.terr_id
) AS pr
  ON (r.team IN ('TEAL', 'CORAL') AND pr.terr_id = r.terr_id)
  OR (r.team = 'INDIGO' AND pr.district_id = r.district_id)
LEFT JOIN (
  SELECT rx.prscrbr_me, rx.wk_end_dt, rx.trx_qty, p.brand_nm
  FROM pharma_demo.raw_3p.rxt_wkly AS rx
  JOIN pharma_demo.core.product AS p ON rx.prod_ndc11 = p.prod_ndc11
) AS x
  ON x.prscrbr_me = pr.prscrbr_me
  AND x.brand_nm = g.brand_nm
  AND {_q("x.wk_end_dt")} = g.fqtr""",
            dims=(
                Dim("rep_id", "rep_id", "Rep ID"),
                Dim("rep_name", "rep_nm", "Rep", ("sales rep", "representative")),
                Dim("team", "team", "Team", ("sales team",)),
                Dim("territory", "rep_terr_id", "Rep territory"),
                Dim("district", "district_id", "District"),
                Dim("brand", "goal_brand", "Goal brand", ("brand",)),
                Dim("fiscal_quarter", "fqtr", "Fiscal quarter", ("quarter",)),
            ),
            display_name="IC attainment (paced, QTD)",
            synonyms=(
                "attainment",
                "goal attainment",
                "quota attainment",
                "IC attainment",
                "percent to goal",
            ),
            fmt=PERCENT,
            usage="Group by rep, goal brand and fiscal quarter. Elapsed weeks are the "
            "weeks with data in the quarter.",
            notes=(
                "TEAL and CORAL reps match prescribers on terr_id. INDIGO reps match "
                "every territory in their district.",
                "The fiscal quarter is assumed to equal the calendar quarter of "
                "wk_end_dt.",
            ),
        ),
        "call_plan_adherence": MetricSpec(
            source=f"""\
SELECT u.rep_id, u.fqtr, u.prscrbr_me, u.plan_calls, u.call_id,
  r.rep_nm, r.team, r.terr_id, r.district_id
FROM (
  SELECT rep_id, fqtr, prscrbr_me, plan_calls, NULL AS call_id
  FROM pharma_demo.core.call_plan
  UNION ALL
  SELECT rep_id, {_q("call_dt")} AS fqtr, prscrbr_me, NULL AS plan_calls,
    call_id
  FROM pharma_demo.core.call_act
) AS u
LEFT JOIN pharma_demo.core.rep_roster AS r ON u.rep_id = r.rep_id""",
            dims=(
                Dim("rep_id", "rep_id", "Rep ID"),
                Dim("rep_name", "rep_nm", "Rep", ("sales rep",)),
                Dim("team", "team", "Team"),
                Dim("territory", "terr_id", "Territory"),
                Dim("district", "district_id", "District"),
                Dim("fiscal_quarter", "fqtr", "Fiscal quarter", ("quarter",)),
            ),
            display_name="Call plan adherence",
            synonyms=("plan adherence", "call attainment", "reach vs plan"),
            fmt=PERCENT,
            usage="Group by rep and fiscal quarter.",
            notes=(
                "Planned and actual calls come from a UNION ALL source, so the "
                "knowledge expression applies unchanged. Calls map to the calendar "
                "quarter of call_dt.",
            ),
        ),
        "late_ship_rate": MetricSpec(
            source="""\
SELECT
  po.po_id, po.supplier_id, po.material_id, po.order_dt, po.promised_ship_dt,
  po.actual_ship_dt, po.qty, po.status,
  s.supplier_nm, s.country, s.tier, m.material_desc, m.material_typ
FROM supply_demo.dbo.purch_ord AS po
LEFT JOIN supply_demo.dbo.supplier AS s ON po.supplier_id = s.supplier_id
LEFT JOIN supply_demo.dbo.material AS m ON po.material_id = m.material_id""",
            dims=(
                Dim("supplier_id", "supplier_id", "Supplier ID"),
                Dim("supplier", "supplier_nm", "Supplier", ("vendor",)),
                Dim("supplier_country", "country", "Supplier country"),
                Dim("supplier_tier", "tier", "Supplier tier"),
                Dim("material_id", "material_id", "Material ID"),
                Dim("material", "material_desc", "Material"),
                Dim("material_type", "material_typ", "Material type"),
                Dim("order_month", "DATE_TRUNC('MONTH', order_dt)", "Order month"),
                Dim("promised_ship_date", "promised_ship_dt", "Promised ship date"),
            ),
            display_name="Late ship rate",
            synonyms=("late shipment rate", "supplier lateness", "OTD miss rate"),
            fmt=PERCENT,
        ),
        "days_of_supply": MetricSpec(
            source=f"""\
SELECT u.dc_id, u.material_id, u.on_hand_units, u.safety_stock_units, u.units,
  d.dc_nm, d.region, m.material_desc, m.material_typ
FROM (
  SELECT i.dc_id, i.material_id, i.on_hand_units, i.safety_stock_units,
    NULL AS units
  FROM supply_demo.dbo.dc_inv AS i
  WHERE i.snapshot_dt = (SELECT MAX(snapshot_dt) FROM supply_demo.dbo.dc_inv)
  UNION ALL
  SELECT s.dc_id, s.material_id, NULL, NULL, s.units
  FROM supply_demo.dbo.whslr_ship AS s
  WHERE s.ship_dt > DATE_SUB({as_of_lit}, 28) AND s.ship_dt <= {as_of_lit}
) AS u
LEFT JOIN supply_demo.dbo.dc AS d ON u.dc_id = d.dc_id
LEFT JOIN supply_demo.dbo.material AS m ON u.material_id = m.material_id""",
            dims=(
                Dim("dc_id", "dc_id", "DC ID", ("distribution center",)),
                Dim("dc_name", "dc_nm", "Distribution center"),
                Dim("region", "region", "Region"),
                Dim("material_id", "material_id", "Material ID", ("SKU",)),
                Dim("material", "material_desc", "Material"),
                Dim("material_type", "material_typ", "Material type"),
            ),
            display_name="Days of supply",
            synonyms=("DOS", "days on hand", "inventory cover", "weeks of supply"),
            fmt=DAYS,
            usage="Group by DC and material. On hand is the latest snapshot. Demand is "
            f"wholesaler shipments in the 28 days to {as_of}.",
            notes=(
                "The latest snapshot and the 28-day shipment window come from a UNION "
                "ALL source, so the knowledge expression applies unchanged.",
                f"The 28-day window ends at the manifest as-of date {as_of}, not "
                "today.",
            ),
        ),
        "qualified_supplier_count": MetricSpec(
            source=_SUPPLIER_SOURCE,
            dims=(
                Dim("material_id", "material_id", "Material ID"),
                Dim("material", "material_desc", "Material"),
                Dim("material_type", "material_typ", "Material type"),
                Dim("supplier_id", "supplier_id", "Supplier ID"),
                Dim("supplier", "supplier_nm", "Supplier"),
                Dim("supplier_country", "country", "Supplier country"),
                Dim("supplier_tier", "tier", "Supplier tier"),
                Dim("primary_flag", "primary_flg", "Primary supplier flag"),
            ),
            display_name="Qualified supplier count",
            synonyms=("qualified sources", "number of qualified suppliers"),
            fmt=COUNT,
            usage="Group by material. A count of 1 means single-source.",
        ),
    }


_COMMENT = re.compile(r"--(.*)$", re.MULTILINE)
_WHERE = re.compile(r"^\s*WHERE\s+(.+?)\s*$", re.IGNORECASE)


def translate(expression: str, datasets: set[str]) -> tuple[str, str | None]:
    """Strip dataset prefixes from a knowledge expression.

    Returns the measure and, when the trailing comment is a plain ``WHERE``
    condition, that condition as a view filter.
    """
    comments = [m.group(1).strip() for m in _COMMENT.finditer(expression)]
    measure = " ".join(_COMMENT.sub("", expression).split())
    prefix = re.compile(r"\b(?:" + "|".join(sorted(datasets)) + r")\.")
    measure = prefix.sub("", measure)
    condition = None
    for text in comments:
        if (m := _WHERE.match(text)) and "<" not in text:
            condition = prefix.sub("", m.group(1))
    return measure, condition


@dataclass(frozen=True)
class MetricView:
    name: str
    fq_name: str
    ratified: bool
    yaml_text: str
    definition: dict[str, Any]
    translated: bool
    notes: tuple[str, ...]

    def create_sql(self) -> str:
        return (
            f"CREATE OR REPLACE VIEW {self.fq_name}\n"
            f"WITH METRICS\nLANGUAGE YAML\nAS $$\n{self.yaml_text}$$"
        )


class _Dumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper: yaml.SafeDumper, data: str) -> yaml.ScalarNode:
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(str, _str_presenter)


def dump_yaml(data: dict[str, Any]) -> str:
    return yaml.dump(
        data, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=1000
    )


def compile_metric_views(ctx: BuildContext) -> list[MetricView]:
    """One metric view per knowledge metric, in knowledge order.

    Raises ``CompileError`` when a metric has no spec, or when its translated
    expression still holds a parameter and no authored measure replaces it.
    """
    specs = _specs(ctx.as_of)
    links = {link.name: link for link in ctx.kb.metric_links}
    views = []
    for model in ctx.kb.semantic_models:
        datasets = {d.name for d in model.datasets}
        for metric in model.metrics:
            spec = specs.get(metric.name)
            if spec is None:
                raise CompileError(f"metric {metric.name} has no Databricks spec")
            measure, condition = translate(metric.expression, datasets)
            translated = spec.measure is None
            if not translated:
                measure = spec.measure or measure
                condition = spec.filter
            elif ":" in measure:
                raise CompileError(f"metric {metric.name} needs an authored measure")
            link = links.get(metric.name)
            ratified = link is not None and link.status == "ratified"
            comment_parts = [metric.description.strip()]
            if link is not None:
                status = "Ratified" if ratified else "Unratified"
                comment_parts.append(f"{status} by {link.ratified_by}.")
                if link.variant_of:
                    comment_parts.append(f"Variant of {link.variant_of}.")
            if spec.usage:
                comment_parts.append(spec.usage)
            definition: dict[str, Any] = {
                "version": MV_VERSION,
                "comment": " ".join(p for p in comment_parts if p),
                "source": spec.source,
            }
            if condition:
                definition["filter"] = condition
            definition["fields"] = [
                {
                    "name": d.name,
                    "expr": d.expr,
                    **({"comment": d.comment} if d.comment else {}),
                    "display_name": d.display_name,
                    **({"synonyms": list(d.synonyms)} if d.synonyms else {}),
                }
                for d in spec.dims
            ]
            measure_def: dict[str, Any] = {
                "name": metric.name,
                "expr": measure,
                "comment": metric.description.strip(),
                "display_name": spec.display_name,
                "format": spec.fmt,
            }
            if spec.synonyms:
                measure_def["synonyms"] = list(spec.synonyms)
            definition["measures"] = [measure_def]
            _check_limits(metric.name, definition)
            views.append(
                MetricView(
                    metric.name,
                    f"{METRICS_SCHEMA}.{metric.name}",
                    ratified,
                    dump_yaml(definition),
                    definition,
                    translated,
                    spec.notes,
                )
            )
    return views


def _check_limits(name: str, definition: dict[str, Any]) -> None:
    for item in [*definition["fields"], *definition["measures"]]:
        if len(item.get("synonyms", [])) > 10:
            raise CompileError(f"{name}.{item['name']}: more than 10 synonyms")
        if len(item.get("display_name", "")) > 255:
            raise CompileError(f"{name}.{item['name']}: display_name over 255")


def metric_view_statements(views: list[MetricView]) -> list[Statement]:
    return [Statement("metric_views", v.create_sql()) for v in views]
