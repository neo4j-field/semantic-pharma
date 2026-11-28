"""Compile the shared knowledge into the committed Databricks artifacts.

The output is deterministic: no timestamps, sorted keys and stable ids. Running
``pharma-dbx compile`` twice on the same inputs writes the same bytes.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pharma_semantic.databricks import (
    functions,
    genie,
    governance,
    joins,
    metric_views,
    pages,
    reference_load,
    uc_metadata,
)
from pharma_semantic.databricks.artifacts import SqlFile, write_sql_artifact, write_text
from pharma_semantic.databricks.artifacts import dump_json as dump_json
from pharma_semantic.databricks.common import (
    CERTIFIED,
    LAYER_CATALOG,
    ApiCall,
    Statement,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.snapshot import layer_snapshot
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

METADATA_SECTIONS = (
    "uc_comments",
    "constraints",
    "certification",
    "policy_tags",
    "governance_direct",
    "governance_abac",
    "tag_policies",
    "domain_tags",
)
"""Sections deploy re-applies on every run: the ones a data reload can wipe, and
``tag_policies``, the governed tags that the ``domain_tags`` statements use. A
governed tag must exist before a ``SET TAG`` uses its key."""

GOVERNANCE_VARIANTS = {"governance_direct": "direct", "governance_abac": "abac"}


def _certification(
    ctx: BuildContext, views: list[metric_views.MetricView]
) -> list[Statement]:
    out = uc_metadata.certification_statements(ctx)
    out.extend(
        uc_metadata.tag_statement("VIEW", v.fq_name, CERTIFIED)
        for v in views
        if v.ratified
    )
    return out


def _step(item: Statement | ApiCall, phase: str) -> dict[str, Any]:
    if isinstance(item, Statement):
        step: dict[str, Any] = {"kind": "sql", "section": item.section, "sql": item.sql}
    else:
        step = {
            "kind": "api",
            "section": item.section,
            "method": item.method,
            "path": item.path,
            "body": item.body,
        }
        if item.update_method:
            step["update_method"] = item.update_method
            step["update_path"] = item.update_path
    step["phase"] = phase
    if variant := GOVERNANCE_VARIANTS.get(item.section):
        step["variant"] = variant
    return step


@dataclass(frozen=True)
class _Layer:
    """One compile in memory: the deploy plan and the parts its files hold."""

    plan: dict[str, Any]
    sql_files: list[SqlFile]
    views: list[metric_views.MetricView]
    space: genie.GenieBuild
    physical_space: dict[str, Any]
    space_request: dict[str, Any]
    domain_list: list[dict[str, Any]]
    page_list: list[dict[str, Any]]
    uc_dump: dict[str, Any]
    counts: dict[str, int]


def _layer(ctx: BuildContext, dev_questions_path: Path, names: ResourceNames) -> _Layer:
    def physical_statement(statement: Statement) -> Statement:
        # Governance renders catalog names before adding group literals.
        if statement.section.startswith("governance"):
            return statement
        return Statement(statement.section, names.physical(statement.sql))

    edges = joins.join_edges(ctx.kb, ctx.catalog)
    comments, docs = uc_metadata.comment_statements(ctx)
    constraints, constraint_dump = uc_metadata.constraint_statements(ctx, edges)
    views = metric_views.compile_metric_views(ctx)
    certification = _certification(ctx, views)
    policy_tags = uc_metadata.policy_tag_statements(ctx)
    gov_functions = governance.function_statements(names)
    gov_direct = governance.direct_statements(names)
    gov_abac = governance.abac_statements(names)
    gov_abac_tag = governance.abac_tag_policy(ctx, names)
    schemas = reference_load.schema_statements()
    loads = reference_load.load_statements(ctx)
    fns = functions.compile_functions(ctx, edges)
    domain_list = pages.domains(ctx, views, names)
    page_list = pages.pages(ctx, views, names)
    domain_tags = pages.domain_tag_statements(domain_list)
    mv_statements = metric_views.metric_view_statements(views)
    fn_statements = functions.function_statements(
        [*fns, functions.docs_function()], "functions"
    )

    dev_questions = genie.load_dev_questions(dev_questions_path)
    space = genie.build_space(ctx, docs, views, fns, edges, dev_questions)
    physical_space = json.loads(names.physical(dump_json(space.space)))
    for sources in physical_space["data_sources"].values():
        sources.sort(key=lambda source: source["identifier"])
    serialized = json.dumps(physical_space, sort_keys=True, separators=(",", ":"))

    sql_files = [
        SqlFile(
            "00_schemas.sql", f"Layer schemas in the {LAYER_CATALOG} catalog.", schemas
        ),
        SqlFile("10_uc_comments.sql", "Table and column comments.", comments),
        SqlFile(
            "20_constraints.sql",
            "Informational PK and FK constraints on Delta tables.",
            constraints,
        ),
        SqlFile("30_certification.sql", "Certification tags.", certification),
        SqlFile(
            "31_policy_tags.sql",
            "Policy tags on each governed table and column.",
            policy_tags,
        ),
        SqlFile(
            "40_governance.sql",
            "Governance functions, then masks and row filters set on each table.",
            gov_functions + gov_direct,
        ),
        SqlFile(
            "41_governance_abac.sql",
            "ABAC variant. Run 40_governance.sql functions first. Needs governed tags.",
            gov_abac,
        ),
        SqlFile(
            "50_reference_load.sql",
            "Reference sets, policies, memory and table docs.",
            loads,
        ),
        SqlFile(
            "60_functions.sql",
            "Certified query functions, tool functions and the table docs lookup.",
            fn_statements,
        ),
        SqlFile("70_metric_views.sql", "Metric views.", mv_statements),
        SqlFile("80_domain_tags.sql", "Domain membership tags.", domain_tags),
    ]
    physical_files = [
        SqlFile(
            sql_file.name,
            names.physical(sql_file.title),
            [physical_statement(statement) for statement in sql_file.statements],
        )
        for sql_file in sql_files
    ]
    space_request = genie.space_request(serialized, title=names.genie_title)

    uc_dump = {
        "tables": [asdict(d) for d in docs],
        "constraints": constraint_dump,
        "certification": {
            **uc_metadata.certification(ctx),
            **{v.fq_name: CERTIFIED for v in views if v.ratified},
        },
        "policy_tags": uc_metadata.policy_tags(ctx),
        "table_status": uc_metadata.table_status_dump(ctx),
        "governance": [asdict(c) for c in governance.controls(ctx)],
        "functions": [
            {
                "name": f.fq_name,
                "params": [asdict(p) for p in f.params],
                "returns": [list(r) for r in f.returns],
                "comment": f.comment,
            }
            for f in fns
        ],
        "domains": [
            {k: d[k] for k in ("name", "tag_key", "tables", "metric_views")}
            for d in domain_list
        ],
    }

    tag_policies = pages.tag_policy_calls(domain_list)
    genie_calls = [
        ApiCall(
            "genie",
            "POST",
            "/api/2.0/genie/spaces",
            space_request,
            update_method="PATCH",
            update_path="/api/2.0/genie/spaces/{{GENIE_SPACE_ID}}",
        )
    ]
    build: list[tuple[str, list[Statement | ApiCall]]] = [
        ("build", [*schemas, *loads, *gov_functions, *fn_statements, *mv_statements]),
        (
            "metadata",
            [
                *comments,
                *constraints,
                *certification,
                *policy_tags,
                *gov_direct,
                gov_abac_tag,
                *gov_abac,
                *tag_policies,
                *domain_tags,
            ],
        ),
        (
            "knowledge",
            [
                *pages.domain_calls(domain_list),
                *pages.page_calls(page_list),
                *genie_calls,
            ],
        ),
    ]
    steps = []
    for phase, items in build:
        for item in items:
            if isinstance(item, Statement):
                step = _step(physical_statement(item), phase)
            else:
                step = _step(item, phase)
                if item.section != "genie":
                    step = json.loads(names.physical(dump_json(step)))
            steps.append(step)
    plan: dict[str, Any] = {
        "catalog_prerequisite": names.semantic_catalog,
        "metadata_sections": list(METADATA_SECTIONS),
        "steps": steps,
    }
    if names.compiled_settings() != DEFAULT_NAMES.compiled_settings():
        plan["resource_names"] = names.compiled_settings()
    if names.semantic_catalog != LAYER_CATALOG:
        plan["metadata_scope"] = names.semantic_catalog
    counts = {
        "comment_statements": len(comments),
        "constraint_statements": len(constraints),
        "certification_tags": len(certification),
        "policy_tags": len(policy_tags),
        "metric_views": len(views),
        "functions": len(fns),
        "reference_statements": len(loads),
        "tag_policies": len(tag_policies),
        "domains": len(domain_list),
        "pages": len(page_list),
        "plan_steps": len(steps),
    }
    return _Layer(
        plan,
        physical_files,
        views,
        space,
        physical_space,
        space_request,
        domain_list,
        page_list,
        uc_dump,
        counts,
    )


def build_plan(
    ctx: BuildContext,
    dev_questions_path: Path,
    *,
    resources: ResourceNames | None = None,
) -> dict[str, Any]:
    """The deploy plan that ``compile_all`` writes, built in memory."""
    return _layer(ctx, dev_questions_path, resources or ResourceNames.from_env()).plan


def compile_all(
    ctx: BuildContext,
    out: Path,
    dev_questions_path: Path,
    *,
    resources: ResourceNames | None = None,
) -> dict[str, Any]:
    """Write every artifact under ``out`` and return the compile report."""
    names = resources or ResourceNames.from_env()
    layer = _layer(ctx, dev_questions_path, names)
    views, space = layer.views, layer.space

    def write(path: Path, text: str) -> None:
        write_text(out / path, names.physical(text))

    for sql_file in layer.sql_files:
        write_sql_artifact(out, sql_file)
    for v in views:
        write(Path("metric_views") / f"{v.name}.yaml", v.yaml_text)
    write_text(out / "genie/serialized_space.json", dump_json(layer.physical_space))
    write_text(out / "genie/space.json", dump_json(layer.space_request))
    write(Path("knowledge/domains.json"), dump_json(layer.domain_list))
    write(Path("knowledge/pages.json"), dump_json(layer.page_list))
    write(Path("uc_metadata.json"), dump_json(layer.uc_dump))
    write_text(out / "deploy_plan.json", dump_json(layer.plan))

    snapshot = layer_snapshot(
        layer.physical_space,
        json.loads(names.physical(dump_json(layer.uc_dump))),
        {v.name: names.physical(v.yaml_text) for v in views},
    )
    write_text(out / "snapshot.json", dump_json(snapshot))

    report: dict[str, Any] = {
        "as_of": ctx.as_of,
        "manifest_hash": ctx.manifest.manifest_hash,
        "counts": layer.counts,
        "genie": {
            "counts": space.counts,
            "limits": {
                "data_sources": genie.MAX_DATA_SOURCES,
                "instructions": genie.MAX_INSTRUCTIONS,
                "knowledge_snippets": genie.MAX_SNIPPETS,
                "text_instruction_chars": genie.MAX_TEXT_CHARS,
            },
            "trims": space.trims,
            "dev_examples": space.dev_examples,
            "dev_questions_without_example": space.dev_skipped,
        },
        "not_in_genie": _not_in_genie(ctx, views),
        "metric_view_notes": {v.name: list(v.notes) for v in views if v.notes},
        "governance": [
            {"policy": c.policy, "kind": c.kind, "target": c.target, "detail": c.detail}
            for c in governance.controls(ctx)
        ],
        "authored_in_code": [
            "Metric view display names, synonyms, formats and SQL sources.",
            "Genie example SQL for the dev questions, snippets and benchmarks.",
            "Genie format assistance and entity matching, chosen by column name "
            "pattern.",
        ],
        "snapshot": snapshot["layer_snapshot"],
    }
    report = json.loads(names.physical(dump_json(report)))
    write_text(out / "compile_report.json", dump_json(report))
    write_text(out / "compile_report.md", render_report(report))
    return report


def _not_in_genie(
    ctx: BuildContext, views: list[metric_views.MetricView]
) -> list[dict[str, str]]:
    cert = uc_metadata.certification(ctx)
    out = []
    for entry in ctx.tables():
        name = entry.fq_name
        uc = uc_table(name)
        if cert.get(uc) == CERTIFIED:
            continue
        status = ctx.status(name)
        why = (
            f"Status {status}. POL-GOV-04 keeps it out of reported numbers."
            if status != "ratified"
            else "Not in a ratified data product. It holds restricted data."
        )
        out.append({"object": uc, "reason": why})
    for v in views:
        if not v.ratified:
            out.append(
                {
                    "object": v.fq_name,
                    "reason": "Unratified variant. It is compiled but kept out.",
                }
            )
    return out


def render_report(report: dict[str, Any]) -> str:
    g = report["genie"]
    lines = [
        "# Databricks layer compile report",
        "",
        f"As of {report['as_of']}. Manifest hash `{report['manifest_hash']}`.",
        f"Layer snapshot `{report['snapshot']}`.",
        "",
        "## Counts",
        "",
        *[f"- {k}: {v}" for k, v in sorted(report["counts"].items())],
        "",
        "## Genie limits",
        "",
        "| Item | Used | Limit |",
        "| --- | --- | --- |",
    ]
    for key, limit in sorted(g["limits"].items()):
        lines.append(f"| {key} | {g['counts'][key]} | {limit} |")
    lines += ["", "### Trims", ""]
    lines += [f"- {t}" for t in g["trims"]] or ["- Nothing was trimmed."]
    lines += [
        "",
        "### Dev examples",
        "",
        "- Example SQL comes from the C2 dev set: "
        f"{', '.join(g['dev_examples']) or 'none'}.",
    ]
    if g["dev_questions_without_example"]:
        lines.append(
            "- Dev questions without example SQL: "
            f"{', '.join(g['dev_questions_without_example'])}. DEV08 expects a "
            "refusal, which the row filter and the text instruction produce."
        )
    lines.append(
        "- Benchmarks are one generated question per ratified metric view. They "
        "are placeholders until the eval owner supplies a benchmark set."
    )
    lines += ["", "## Left out of the Genie space", ""]
    lines += [f"- `{o['object']}`: {o['reason']}" for o in report["not_in_genie"]]
    lines += ["", "## Governance", ""]
    for c in report["governance"]:
        target = c["target"] or "no table"
        lines.append(
            f"- {c['policy']}: {c['kind']} on {target}. {c['detail']}".rstrip()
        )
    lines += ["", "## Metric view notes", ""]
    notes = report["metric_view_notes"]
    lines += [f"- {k}: {' '.join(v)}" for k, v in sorted(notes.items())] or ["- None."]
    lines += ["", "## Authored in code, not in the shared knowledge", ""]
    lines += [f"- {a}" for a in report["authored_in_code"]]
    return "\n".join(lines) + "\n"


__all__ = ["METADATA_SECTIONS", "build_plan", "compile_all", "dump_json", "render_report"]
