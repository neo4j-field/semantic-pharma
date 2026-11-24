"""UC Domains and Pages compiled from the data products and business concepts.

Each data product becomes a domain. Its tables and metric views join the domain
through a tag. Each business concept becomes a page with its definition, the
standards it aligns with, its table mappings, rules, metrics, policies and join
paths. The default catalog uses the shared knowledge ids. A renamed semantic
catalog scopes deployed ids and governed tag keys. The Domain SDK uses
``domain_id`` and the server sets ``name`` to ``domains/<id>``. Pages are a
preview feature with no SDK type, so their REST shape is an assumption to
confirm at G3.
"""

from __future__ import annotations

from typing import Any

from pharma_semantic.databricks.common import (
    ApiCall,
    CompileError,
    Statement,
    ident,
    scoped_metadata_id,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.metric_views import MetricView
from pharma_semantic.shared.knowledge import Concept, DataProduct
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

DOMAIN_TAG_PREFIX = "pharma_domain_"
TAG_POLICY_PATH = "/api/2.1/tag-policies"
PAGE_OWNER = "{{PAGE_OWNER_ID}}"
MAX_DOMAIN_DESCRIPTION = 4096
"""The SDK ``Domain.description`` limit."""


def domain_name(product: DataProduct, resources: ResourceNames = DEFAULT_NAMES) -> str:
    """The deployed id of a data product's Domain."""
    return scoped_metadata_id(product.id, resources.semantic_catalog)


def domain_tag(product: DataProduct, resources: ResourceNames = DEFAULT_NAMES) -> str:
    """The governed tag key of the domain.

    UC tag keys do not allow hyphens, so the key spells the product id with
    underscores, including the separator for a renamed catalog.
    """
    key = f"{DOMAIN_TAG_PREFIX}{product.id.replace('-', '_')}"
    return scoped_metadata_id(key, resources.semantic_catalog, separator="_")


def _product_metric_views(
    ctx: BuildContext, product: DataProduct, views: list[MetricView]
) -> list[str]:
    """Metric views whose ratified metric reads a table of the product."""
    tables = set(product.tables)
    links = {m.name: m for m in ctx.kb.metric_links}
    out = []
    for view in views:
        link = links.get(view.name)
        if link is None:
            continue
        if any(ref.rpartition(".")[0] in tables for ref in link.computed_from):
            out.append(view.fq_name)
    return sorted(out)


def domains(
    ctx: BuildContext,
    views: list[MetricView],
    resources: ResourceNames = DEFAULT_NAMES,
) -> list[dict[str, Any]]:
    out = []
    for p in sorted(ctx.kb.data_products, key=lambda p: p.name):
        members = sorted(uc_table(t) for t in p.tables)
        out.append(
            {
                "name": domain_name(p, resources),
                "display_name": p.name,
                "tag_key": domain_tag(p, resources),
                "description": (
                    f"{p.description} Owned by {p.owner}. Status: {p.status}."
                ),
                "owner": p.owner,
                "status": p.status,
                "concepts": sorted(p.realizes),
                "tables": members,
                "metric_views": _product_metric_views(ctx, p, views),
            }
        )
    return out


def tag_policy_call(
    section: str, tag_key: str, description: str, values: tuple[str, ...] = ()
) -> ApiCall:
    """Create or update one account-level governed tag, which the API calls a
    tag policy. Without ``values`` the tag is key-only. The body holds SDK
    ``TagPolicy`` fields only."""
    body: dict[str, Any] = {"tag_key": tag_key, "description": description}
    if values:
        body["values"] = [{"name": v} for v in values]
    return ApiCall(
        section,
        "POST",
        TAG_POLICY_PATH,
        body,
        update_method="PATCH",
        update_path=f"{TAG_POLICY_PATH}/{tag_key}",
    )


def tag_policy_calls(domain_list: list[dict[str, Any]]) -> list[ApiCall]:
    """One governed tag per domain. Each must exist before the statements of
    80_domain_tags.sql set it and before its domain is built.

    A domain is built on an account-level governed tag. The tag has no allowed
    values, because 80_domain_tags.sql sets key-only tags.
    """
    return [
        tag_policy_call(
            "tag_policies",
            d["tag_key"],
            f"Membership in the {d['display_name']} domain.",
        )
        for d in domain_list
    ]


def domain_calls(domain_list: list[dict[str, Any]]) -> list[ApiCall]:
    """One create call per domain. The body holds SDK ``Domain`` fields only."""
    calls = []
    for d in domain_list:
        if len(d["description"]) > MAX_DOMAIN_DESCRIPTION:
            raise CompileError(f"domain {d['name']}: description is over the limit")
        calls.append(
            ApiCall(
                "domains",
                "POST",
                "/api/2.0/domains",
                {
                    "domain_id": d["name"],
                    "tag_key": d["tag_key"],
                    "description": d["description"],
                },
                update_method="PATCH",
                update_path=f"/api/2.0/domains/{d['name']}",
            )
        )
    return calls


def domain_tag_statements(domain_list: list[dict[str, Any]]) -> list[Statement]:
    """A key-only tag on each table and metric view puts it in its domain."""
    out = []
    for d in domain_list:
        for table in d["tables"]:
            out.append(
                Statement(
                    "domain_tags", f"SET TAG ON TABLE {table} {ident(d['tag_key'])}"
                )
            )
        for view in d["metric_views"]:
            out.append(
                Statement(
                    "domain_tags", f"SET TAG ON TABLE {view} {ident(d['tag_key'])}"
                )
            )
    return out


def _bullets(items: list[str]) -> list[str]:
    return [f"- {item}" for item in items] if items else ["- None recorded."]


def page_body(ctx: BuildContext, concept: Concept, views: list[MetricView]) -> str:
    kb = ctx.kb
    standards = {s.key: s for s in kb.standards}
    aligned = []
    for key, term in concept.aligned_with:
        std = standards.get(key)
        if std is None:
            raise CompileError(f"concept {concept.name}: unknown standard {key}")
        aligned.append(f"{std.name}: {term}. Source: {std.uri}")
    mappings = []
    for m in concept.maps_to:
        cols = ", ".join(uc_column(f"{m.table}.{c}")[1] for c in m.columns)
        status = ctx.status(m.table)
        note = (
            "" if status == "ratified" else f" Status: {status}. Do not report from it."
        )
        mappings.append(f"`{uc_table(m.table)}`: {cols}.{note}")
    rules = [
        f"{r.id} {r.name}: {r.text}"
        for r in kb.business_rules
        if concept.name in r.concepts
    ]
    view_by_name = {v.name: v for v in views}
    metrics = []
    for link in kb.metric_links:
        if link.measures != concept.name:
            continue
        where = (
            f" Query `MEASURE({link.name})` from `{view_by_name[link.name].fq_name}`."
            if link.name in view_by_name
            else ""
        )
        metrics.append(
            f"{link.name}: {link.status}, ratified by {link.ratified_by}.{where}"
        )
    mapped_tables = {m.table for m in concept.maps_to}
    policies = [
        f"{p.id} {p.name} ({p.effect}): {p.text}"
        for p in kb.policies
        if mapped_tables & set(p.tables)
        or any(c.rpartition(".")[0] in mapped_tables for c in p.columns)
    ]
    paths = [
        f"{j.name}: {j.description}"
        for j in kb.join_paths
        if concept.name in {j.from_concept, j.to_concept}
    ]
    related = [
        f"{r.source} {r.type} {r.target}."
        for r in kb.concept_relationships
        if concept.name in {r.source, r.target}
    ]
    lines = [
        f"# {concept.name}",
        "",
        concept.definition,
        "",
        f"Area: {concept.area}.",
        "",
        "## Standards",
        *_bullets(aligned),
        "",
        "## Where the data lives",
        *_bullets(mappings),
        "",
        "## Business rules",
        *_bullets(rules),
        "",
        "## Metrics",
        *_bullets(metrics),
        "",
        "## Policies",
        *_bullets(policies),
        "",
        "## Join paths",
        *_bullets(paths),
        "",
        "## Related concepts",
        *_bullets(related),
    ]
    return "\n".join(lines) + "\n"


def _concept_domain(
    ctx: BuildContext, concept: Concept, resources: ResourceNames
) -> str | None:
    for p in sorted(ctx.kb.data_products, key=lambda p: p.name):
        if concept.name in p.realizes:
            return domain_name(p, resources)
    return None


def pages(
    ctx: BuildContext,
    views: list[MetricView],
    resources: ResourceNames = DEFAULT_NAMES,
) -> list[dict[str, Any]]:
    out = []
    for concept in sorted(ctx.kb.concepts, key=lambda c: c.name):
        synonyms = sorted(
            {
                term
                for _, term in concept.aligned_with
                if term.lower() != concept.name.lower()
            }
        )
        out.append(
            {
                "name": scoped_metadata_id(concept.id, resources.semantic_catalog),
                "domain": _concept_domain(ctx, concept, resources),
                "display_name": concept.name,
                "description": concept.definition,
                "synonyms": synonyms,
                "body": page_body(ctx, concept, views),
                "state": "DRAFT",
                "owner_ids": [PAGE_OWNER],
            }
        )
    return out


def page_calls(page_list: list[dict[str, Any]]) -> list[ApiCall]:
    """Create or update each page as a draft, then publish it."""
    calls = []
    for page in page_list:
        calls.append(
            ApiCall(
                "pages",
                "POST",
                "/api/2.0/knowledge/pages",
                page,
                update_method="PATCH",
                update_path=f"/api/2.0/knowledge/{page['name']}",
            )
        )
        calls.append(
            ApiCall(
                "pages",
                "PATCH",
                f"/api/2.0/knowledge/{page['name']}",
                {"state": "PUBLISHED"},
            )
        )
    return calls


__all__ = [
    "TAG_POLICY_PATH",
    "domain_calls",
    "domain_tag_statements",
    "domains",
    "page_body",
    "page_calls",
    "pages",
    "tag_policy_call",
    "tag_policy_calls",
]
