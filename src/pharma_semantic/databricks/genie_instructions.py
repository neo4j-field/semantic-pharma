"""Text instructions and policy guidance for the Genie space."""

from __future__ import annotations

from collections.abc import Iterable

from pharma_semantic.databricks.common import (
    CompileError,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.functions import UcFunction
from pharma_semantic.databricks.metric_views import MetricView
from pharma_semantic.databricks.uc_metadata import (
    concept_text,
    policy_text,
    table_policies,
)
from pharma_semantic.shared.knowledge import metric_guidance, policy_columns

PRIOR_DECISIONS = "prior_decisions"
"""The reference set of earlier answers, read with get_reference."""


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
        "Join paths",
        *(
            f"- {j.name}: {j.description}"
            for j in sorted(kb.join_paths, key=lambda j: j.name)
        ),
        "",
        "Concept relationships",
        *sorted(f"- {r.source} {r.type} {r.target}." for r in kb.concept_relationships),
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
