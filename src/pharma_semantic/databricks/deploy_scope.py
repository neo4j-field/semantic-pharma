"""Validate the metadata targets encoded in a renamed Databricks deploy plan."""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_semantic.databricks.common import (
    LAYER_CATALOG,
    CompileError,
    scoped_metadata_id,
)
from pharma_semantic.databricks.governance import ABAC_TAG_KEY
from pharma_semantic.databricks.pages import (
    DOMAIN_TAG_PREFIX,
    TAG_POLICY_PATH,
    domain_name,
    domain_tag,
)
from pharma_semantic.shared.knowledge import KnowledgeError, load_knowledge
from pharma_settings.resources import ResourceNames

_DOMAINS_PATH = "/api/2.0/domains"
_KNOWLEDGE_PATH = "/api/2.0/knowledge"
_NEW_PAGE_PATH = f"{_KNOWLEDGE_PATH}/pages"
_METADATA_SECTIONS = frozenset(
    {"domains", "pages", "tag_policies", "domain_tags", "governance_abac"}
)
_TAG_ASSIGNMENT = re.compile(r"SET TAG ON (?:TABLE|COLUMN) \S+ `(\w+)`(?: = `\w+`)?")
_TAG_FUNCTION = re.compile(r"\bhas_tag_value\s*\(", re.IGNORECASE)
_TAG_PREDICATE = re.compile(r"\bhas_tag_value\s*\(\s*'(\w+)'\s*,", re.IGNORECASE)


@dataclass(frozen=True)
class _Targets:
    domains: dict[str, str]
    page_ids: frozenset[str]
    abac_tag: str

    @classmethod
    def from_knowledge(cls, root: Path, catalog: str) -> _Targets:
        knowledge = load_knowledge(root)
        names = ResourceNames(semantic_catalog=catalog)
        return cls(
            {
                domain_name(product, names): domain_tag(product, names)
                for product in knowledge.data_products
            },
            frozenset(
                scoped_metadata_id(concept.id, catalog)
                for concept in knowledge.concepts
            ),
            scoped_metadata_id(ABAC_TAG_KEY, catalog, separator="_"),
        )


def _area(step: dict[str, Any]) -> str | None:
    section = step.get("section")
    if isinstance(section, str) and section in _METADATA_SECTIONS:
        return section
    if step.get("kind") != "sql":
        for path in (step.get("path"), step.get("update_path")):
            if not isinstance(path, str):
                continue
            for prefix, section in (
                (_DOMAINS_PATH, "domains"),
                (_KNOWLEDGE_PATH, "pages"),
                (TAG_POLICY_PATH, "tag_policies"),
            ):
                if path == prefix or path.startswith(prefix + "/"):
                    return section
    if step.get("kind") == "sql" and isinstance(sql := step.get("sql"), str):
        if sql.startswith("CREATE OR REPLACE POLICY "):
            return "governance_abac"
        assignment = _TAG_ASSIGNMENT.fullmatch(sql)
        if assignment and assignment[1].startswith((DOMAIN_TAG_PREFIX, ABAC_TAG_KEY)):
            return (
                "domain_tags"
                if assignment[1].startswith(DOMAIN_TAG_PREFIX)
                else "governance_abac"
            )
    return None


def _require_target(value: Any, allowed: Collection[str], label: str) -> str:
    if not isinstance(value, str) or value not in allowed:
        raise CompileError(f"{label} {value!r} does not match the compiled scope.")
    return value


def _check_pages(step: dict[str, Any], body: dict[str, Any], targets: _Targets) -> None:
    match step.get("method"):
        case "POST":
            _require_target(step.get("path"), (_NEW_PAGE_PATH,), "Page create path")
            page_id = _require_target(body.get("name"), targets.page_ids, "Page ID")
            _require_target(
                step.get("update_path"),
                (f"{_KNOWLEDGE_PATH}/{page_id}",),
                "Page update path",
            )
        case "PATCH":
            path = _require_target(
                step.get("path"),
                {f"{_KNOWLEDGE_PATH}/{page_id}" for page_id in targets.page_ids},
                "Page publish path",
            )
            if "name" in body:
                _require_target(body["name"], (path.rsplit("/", 1)[-1],), "Page ID")
            if step.get("update_path") is not None:
                _require_target(step["update_path"], (path,), "Page update path")
        case _:
            raise CompileError("Expected a compiled Page create or publish step.")
    if body.get("domain") is not None:
        _require_target(body["domain"], targets.domains, "Page Domain ID")


def _check_api(step: dict[str, Any], area: str, targets: _Targets) -> None:
    body = step.get("body")
    if not isinstance(body, dict):
        raise CompileError("Expected a compiled metadata API body.")
    if area == "pages":
        _check_pages(step, body, targets)
        return
    if step.get("method") != "POST":
        raise CompileError("Expected a compiled metadata create or update step.")
    if area == "domains":
        _require_target(step.get("path"), (_DOMAINS_PATH,), "Domain create path")
        domain_id = _require_target(body.get("domain_id"), targets.domains, "Domain ID")
        _require_target(
            body.get("tag_key"), (targets.domains[domain_id],), "Domain tag key"
        )
        _require_target(
            step.get("update_path"),
            (f"{_DOMAINS_PATH}/{domain_id}",),
            "Domain update path",
        )
    else:
        _require_target(
            step.get("path"), (TAG_POLICY_PATH,), "governed tag create path"
        )
        keys = (
            (targets.abac_tag,)
            if area == "governance_abac"
            else targets.domains.values()
        )
        key = _require_target(body.get("tag_key"), keys, "governed tag key")
        _require_target(
            step.get("update_path"),
            (f"{TAG_POLICY_PATH}/{key}",),
            "governed tag update path",
        )


def _check_sql(step: dict[str, Any], area: str, targets: _Targets) -> None:
    sql = step.get("sql")
    if not isinstance(sql, str):
        raise CompileError("Expected a compiled governed-tag SQL statement.")
    assignment = _TAG_ASSIGNMENT.fullmatch(sql)
    if area == "domain_tags":
        key = assignment[1] if assignment else None
        _require_target(key, targets.domains.values(), "Domain tag key")
    elif assignment:
        _require_target(assignment[1], (targets.abac_tag,), "ABAC tag key")
    else:
        keys = _TAG_PREDICATE.findall(sql)
        if not keys or len(keys) != len(_TAG_FUNCTION.findall(sql)):
            raise CompileError("Cannot verify the ABAC tag key in the SQL statement.")
        for key in keys:
            _require_target(key, (targets.abac_tag,), "ABAC tag key")


def check_metadata_scope(plan: dict[str, Any], knowledge: Path, source: str) -> None:
    """Check all renamed metadata targets, including steps outside a deploy filter."""
    catalog = plan.get("catalog_prerequisite", LAYER_CATALOG)
    resource_names = plan.get("resource_names", {})
    if not isinstance(resource_names, dict) or (
        resource_names.get("PHARMA_DBX_SEMANTIC_CATALOG", catalog) != catalog
    ):
        raise CompileError(
            f"{source}: the plan catalog disagrees with its resource settings."
        )
    metadata_scope = plan.get("metadata_scope")
    if (
        catalog != LAYER_CATALOG or metadata_scope is not None
    ) and metadata_scope != catalog:
        raise CompileError(f"{source}: recompile to scope metadata to {catalog}")
    if catalog == LAYER_CATALOG:
        return

    steps = plan.get("steps")
    if not isinstance(steps, list):
        raise CompileError(f"{source}: expected a list of deploy steps.")
    targets = None
    for index, step in enumerate(steps):
        if not isinstance(step, dict):
            raise CompileError(f"{source}: expected a deploy step at index {index}.")
        area = _area(step)
        if area is None:
            continue
        if targets is None:
            try:
                targets = _Targets.from_knowledge(knowledge, catalog)
            except KnowledgeError as exc:
                raise CompileError(
                    f"{source}: cannot verify metadata from {knowledge}. {exc}"
                ) from exc
        try:
            if area in {"domain_tags", "governance_abac"} and step.get("kind") == "sql":
                _check_sql(step, area, targets)
            elif area != "domain_tags" and step.get("kind") == "api":
                _check_api(step, area, targets)
            else:
                raise CompileError("Unexpected step kind for compiled metadata.")
        except CompileError as exc:
            raise CompileError(
                f"{source}: step {index} [{area}] is outside metadata "
                f"scope {catalog!r}. {exc}"
            ) from exc
