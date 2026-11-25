"""Compile the shared knowledge into the committed Databricks artifacts.

The output is deterministic: no timestamps, sorted keys and stable ids. Running
``pharma-dbx compile`` twice on the same inputs writes the same bytes.
"""

from __future__ import annotations

import json
from dataclasses import asdict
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


def compile_all(
    ctx: BuildContext,
    out: Path,
    dev_questions_path: Path | None,
    *,
    resources: ResourceNames | None = None,
) -> dict[str, Any]:
    """Write every artifact under ``out`` and return the compile report."""
    names = resources or ResourceNames.from_env()

    def write(path: Path, text: str) -> None:
        write_text(out / path, names.physical(text))

    def physical_statement(statement: Statement) -> Statement:
        # Governance functions render catalog names before adding group literals.
        if statement.section == "governance":
            return statement
        return Statement(statement.section, names.physical(statement.sql))

    edges = joins.join_edges(ctx.kb, ctx.catalog)
    comments, docs = uc_metadata.comment_statements(ctx)
    constraints, constraint_dump = uc_metadata.constraint_statements(ctx, edges)
    views = metric_views.compile_metric_views(ctx)
    certification = _certification(ctx, views)
    policy_tags = uc_metadata.policy_tag_statements(ctx)
    gov_functions = governance.function_statements(ctx, names)
    gov_direct = governance.direct_statements(ctx)
    gov_abac = governance.abac_statements(ctx, names)
    gov_abac_tag = governance.abac_tag_policy(ctx, names)
    schemas = reference_load.schema_statements()
    loads = reference_load.load_statements(ctx)
    fns = functions.compile_functions(ctx, edges)
    bounded = functions.compile_bounded(ctx)
    domain_list = pages.domains(ctx, views, names)
    page_list = pages.pages(ctx, views, names)
    domain_tags = pages.domain_tag_statements(domain_list)
    mv_statements = metric_views.metric_view_statements(views)
    fn_statements = functions.function_statements(
        [*fns, functions.docs_function()], "functions"
    )
    bounded_statements = functions.function_statements(bounded, "functions_bounded")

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
            "Mirrored tool functions, recursive walk, and the table docs lookup.",
            fn_statements,
        ),
        SqlFile(
            "61_functions_bounded.sql",
            "Fallback trace and lead time functions with a fixed-depth walk.",
            bounded_statements,
        ),
        SqlFile("70_metric_views.sql", "Metric views.", mv_statements),
        SqlFile("80_domain_tags.sql", "Domain membership tags.", domain_tags),
    ]
    for sql_file in sql_files:
        physical_file = SqlFile(
            sql_file.name,
            names.physical(sql_file.title),
            [physical_statement(statement) for statement in sql_file.statements],
        )
        write_sql_artifact(out, physical_file)
    for v in views:
        write(Path("metric_views") / f"{v.name}.yaml", v.yaml_text)
    write_text(out / "genie/serialized_space.json", dump_json(physical_space))
    space_request = genie.space_request(serialized, title=names.genie_title)
    write_text(out / "genie/space.json", dump_json(space_request))
    write(Path("knowledge/domains.json"), dump_json(domain_list))
    write(Path("knowledge/pages.json"), dump_json(page_list))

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
    write(Path("uc_metadata.json"), dump_json(uc_dump))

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
    write_text(out / "deploy_plan.json", dump_json(plan))

    snapshot = layer_snapshot(
        physical_space,
        json.loads(names.physical(dump_json(uc_dump))),
        {v.name: names.physical(v.yaml_text) for v in views},
    )
    write_text(out / "snapshot.json", dump_json(snapshot))

    report: dict[str, Any] = {
        "as_of": ctx.as_of,
        "manifest_hash": ctx.manifest.manifest_hash,
        "counts": {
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
            "plan_steps": len(plan["steps"]),
        },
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
    out.append(
        {
            "object": "functions_bounded",
            "reason": "Fallback only. It replaces the recursive functions if needed.",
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


__all__ = ["METADATA_SECTIONS", "compile_all", "dump_json", "render_report"]
