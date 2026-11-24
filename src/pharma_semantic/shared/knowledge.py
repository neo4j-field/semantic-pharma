"""Schema and loader for the shared knowledge files in ``semantic/shared/knowledge/``.

Each YAML file maps to frozen dataclasses. The loader checks the shape of every
entry: required keys, no unknown keys and the right container types. It does not
check names against the manifest. ``validate.py`` does that.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml

from pharma_settings.resources import DEFAULT_NAMES

from .knowledge_model import _join_path, _metric_link, _semantic_model
from .knowledge_policy import (
    KNOWN_ROLES,
    ROLE_SEPARATOR,
    UNKNOWN_ROLE,
    _policy,
    column_policies,
    match_purpose,
    policy_columns,
    purpose_context_patterns,
    purpose_keywords,
    ratified_metrics_by_column,
    restricts_table,
    role_names,
    split_column,
    unknown_role_error,
)
from .knowledge_schema import (
    DEFAULT_KNOWLEDGE_DIR,
    ENTITY_ID,
    METRIC_STATUSES,
    NOT_ALNUM,
    PLATFORM_NAMES,
    POLICY_EFFECTS,
    PURPOSE_WORD,
    RATIFIED,
    REPO_KNOWLEDGE_DIR,
    TABLE_STATUSES,
    AuditorFlags,
    BusinessRule,
    Concept,
    ConceptMapping,
    ConceptRelationship,
    DataProduct,
    Dataset,
    ImportedSet,
    JoinPath,
    KnowledgeBase,
    KnowledgeError,
    Metric,
    MetricLink,
    OrgRole,
    PlatformSpec,
    Policy,
    PurposeContext,
    PurposeKeywords,
    Relationship,
    Report,
    SemanticModel,
    Standard,
    TableDescription,
    TableStatus,
    Team,
    WarehouseMetadata,
    WarehouseSet,
    _check_keys,
    _list,
    _strs,
    metric_guidance,
    phrase_pattern,
)


def _concept(raw: Any, where: str) -> Concept:
    b = _check_keys(
        raw,
        where,
        ["id", "name", "area", "definition"],
        ["aligned_with", "maps_to", "synonyms", "id_prefixes"],
    )
    aligned = []
    for pair in b.get("aligned_with") or []:
        if not (isinstance(pair, list) and len(pair) == 2):
            raise KnowledgeError(
                f"{where}.aligned_with: expected [standard, term] pairs"
            )
        aligned.append((str(pair[0]), str(pair[1])))
    maps = []
    for pair in b.get("maps_to") or []:
        if not (isinstance(pair, list) and len(pair) == 2):
            raise KnowledgeError(f"{where}.maps_to: expected [table, [columns]] pairs")
        maps.append(ConceptMapping(str(pair[0]), _strs(pair[1], f"{where}.maps_to")))
    return Concept(
        b["id"],
        b["name"],
        b["area"],
        b["definition"],
        tuple(aligned),
        tuple(maps),
        synonyms=_strs(b.get("synonyms"), f"{where}.synonyms"),
        id_prefixes=_strs(b.get("id_prefixes"), f"{where}.id_prefixes"),
    )


def _imported_set(raw: Any, where: str) -> ImportedSet:
    b = _check_keys(
        raw, where, ["name", "source", "key", "fields"], ["optional", "rules"]
    )
    return ImportedSet(
        name=b["name"],
        source=b["source"],
        key=_strs(b["key"], where),
        fields=_strs(b["fields"], where),
        optional=_strs(b.get("optional"), where),
        rules=_strs(b.get("rules"), where),
    )


def _warehouse_set(raw: Any, where: str) -> WarehouseSet:
    b = _check_keys(raw, where, ["name", "key", "from", "fields"], ["join"])
    fields = b["fields"]
    if not isinstance(fields, dict) or not fields:
        raise KnowledgeError(f"{where}.fields: expected a non-empty mapping")
    return WarehouseSet(
        name=b["name"],
        key=b["key"],
        from_table=b["from"],
        fields={str(k): str(v) for k, v in fields.items()},
        join=b.get("join"),
    )


def _check_ids(kind: str, entries: Iterable[Concept | DataProduct]) -> None:
    """Every id of one kind is an RFC-1034 label and no two entries share one.

    The ids become Databricks domain ids and page names and the ``id`` property of
    the Neo4j nodes, so both arms name each entity the same way.
    """
    seen: dict[str, str] = {}
    for entry in entries:
        if not isinstance(entry.id, str) or not ENTITY_ID.fullmatch(entry.id):
            raise KnowledgeError(
                f"{kind} {entry.name!r}: id {entry.id!r} is not an RFC-1034 label. "
                "Use 1 to 63 lower-case letters, digits and hyphens, starting with a "
                "letter and ending with a letter or digit."
            )
        if entry.id in seen:
            raise KnowledgeError(
                f"{kind} {entry.name!r}: id {entry.id!r} is already used by "
                f"{seen[entry.id]!r}"
            )
        seen[entry.id] = entry.name


def _read_yaml(path: Path) -> dict[str, Any]:
    try:
        data = yaml.safe_load(DEFAULT_NAMES.render(path.read_text(encoding="utf-8")))
    except FileNotFoundError as exc:
        raise KnowledgeError(f"missing knowledge file {path}") from exc
    except yaml.YAMLError as exc:
        raise KnowledgeError(f"{path}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise KnowledgeError(f"{path}: expected a mapping at the top level")
    return data


def _items(data: dict[str, Any], key: str, file: str) -> list[tuple[str, Any]]:
    entries = _list(data.get(key, []), f"{file}:{key}")
    return [(f"{file}:{key}[{i}]", e) for i, e in enumerate(entries)]


def load_policies(root: Path = DEFAULT_KNOWLEDGE_DIR) -> tuple[Policy, ...]:
    """Load and shape-check ``policies.yaml`` under ``root``."""
    data = _read_yaml(root / "policies.yaml")
    return tuple(_policy(p, w) for w, p in _items(data, "policies", "policies.yaml"))


def load_knowledge(root: Path = DEFAULT_KNOWLEDGE_DIR) -> KnowledgeBase:
    """Load and shape-check every knowledge file under ``root``."""
    platforms = _read_yaml(root / "platforms.yaml")
    model = _read_yaml(root / "semantic_model.yaml")
    joins = _read_yaml(root / "join_paths.yaml")
    links = _read_yaml(root / "metric_links.yaml")
    rules = _read_yaml(root / "business_rules.yaml")
    domain = _read_yaml(root / "domain.yaml")
    products = _read_yaml(root / "data_products.yaml")
    org = _read_yaml(root / "org.yaml")
    status = _read_yaml(root / "table_status.yaml")
    refsets = _read_yaml(root / "reference_sets.yaml")
    descriptions = _read_yaml(root / "table_descriptions.yaml")
    metadata = _read_yaml(root / "warehouse_metadata.yaml")

    platform_specs = []
    for w, p in _items(platforms, "platforms", "platforms.yaml"):
        b = _check_keys(
            p,
            w,
            ["name", "namespace_prefix", "schemas", "case", "description"],
            ["federated_namespace"],
        )
        platform_specs.append(
            PlatformSpec(
                b["name"],
                b["namespace_prefix"],
                _strs(b["schemas"], w),
                b["case"],
                b["description"],
                b.get("federated_namespace"),
            )
        )

    raw_links = links.get("metrics") or {}
    if not isinstance(raw_links, dict):
        raise KnowledgeError("metric_links.yaml:metrics: expected a mapping")
    metric_links = tuple(
        _metric_link(name, raw, f"metric_links.yaml:metrics.{name}")
        for name, raw in raw_links.items()
    )

    business_rules = []
    for w, r in _items(rules, "business_rules", "business_rules.yaml"):
        b = _check_keys(r, w, ["id", "name", "owner", "concepts", "text"])
        business_rules.append(
            BusinessRule(
                b["id"], b["name"], b["owner"], _strs(b["concepts"], w), b["text"]
            )
        )

    standards = []
    for key, s in (domain.get("standards") or {}).items():
        b = _check_keys(s, f"domain.yaml:standards.{key}", ["name", "uri"])
        standards.append(Standard(str(key), b["name"], b["uri"]))
    concept_rels = []
    for w, r in _items(domain, "relationships", "domain.yaml"):
        if not (isinstance(r, list) and len(r) == 3):
            raise KnowledgeError(f"{w}: expected [from, TYPE, to]")
        concept_rels.append(ConceptRelationship(str(r[0]), str(r[1]), str(r[2])))

    data_products = []
    for w, p in _items(products, "data_products", "data_products.yaml"):
        b = _check_keys(
            p,
            w,
            ["id", "name", "owner", "status", "description", "tables", "realizes"],
        )
        data_products.append(
            DataProduct(
                b["id"],
                b["name"],
                b["owner"],
                b["status"],
                b["description"],
                _strs(b["tables"], w),
                _strs(b["realizes"], w),
            )
        )
    _check_ids("data product", data_products)
    concepts = tuple(
        _concept(c, w) for w, c in _items(domain, "concepts", "domain.yaml")
    )
    _check_ids("concept", concepts)
    reports = []
    for w, r in _items(products, "reports", "data_products.yaml"):
        b = _check_keys(r, w, ["name", "owner", "description", "reads", "metrics"])
        reports.append(
            Report(
                b["name"],
                b["owner"],
                b["description"],
                _strs(b["reads"], w),
                _strs(b["metrics"], w),
            )
        )

    teams = [
        Team(**_check_keys(t, w, ["name", "description"]))
        for w, t in _items(org, "teams", "org.yaml")
    ]
    roles = [
        OrgRole(**_check_keys(r, w, ["name", "team", "description"]))
        for w, r in _items(org, "roles", "org.yaml")
    ]
    statuses = [
        TableStatus(**_check_keys(s, w, ["table", "status"], ["replaced_by", "reason"]))
        for w, s in _items(status, "tables", "table_status.yaml")
    ]

    table_descriptions = []
    for w, d in _items(descriptions, "tables", "table_descriptions.yaml"):
        b = _check_keys(d, w, ["table", "description"], ["columns"])
        cols = b.get("columns") or {}
        if not isinstance(cols, dict):
            raise KnowledgeError(f"{w}.columns: expected a mapping")
        table_descriptions.append(
            TableDescription(
                b["table"], b["description"], {str(k): str(v) for k, v in cols.items()}
            )
        )

    warehouse_metadata = []
    for w, m in _items(metadata, "tables", "warehouse_metadata.yaml"):
        b = _check_keys(m, w, ["table", "not_null"], ["comment", "comment_recovered"])
        recovered = bool(b.get("comment_recovered", True))
        if recovered and "comment" not in b:
            raise KnowledgeError(
                f"{w}: comment is required unless comment_recovered is false"
            )
        warehouse_metadata.append(
            WarehouseMetadata(
                b["table"], b.get("comment"), recovered, _strs(b["not_null"], w)
            )
        )

    return KnowledgeBase(
        platforms=tuple(platform_specs),
        semantic_models=tuple(
            _semantic_model(m, w)
            for w, m in _items(model, "semantic_model", "semantic_model.yaml")
        ),
        join_paths=tuple(
            _join_path(j, w) for w, j in _items(joins, "join_paths", "join_paths.yaml")
        ),
        metric_links=metric_links,
        business_rules=tuple(business_rules),
        policies=load_policies(root),
        standards=tuple(standards),
        concepts=concepts,
        concept_relationships=tuple(concept_rels),
        data_products=tuple(data_products),
        reports=tuple(reports),
        teams=tuple(teams),
        roles=tuple(roles),
        table_status=tuple(statuses),
        imported_sets=tuple(
            _imported_set(s, w)
            for w, s in _items(refsets, "imported", "reference_sets.yaml")
        ),
        warehouse_sets=tuple(
            _warehouse_set(s, w)
            for w, s in _items(refsets, "warehouse", "reference_sets.yaml")
        ),
        table_descriptions=tuple(table_descriptions),
        warehouse_metadata=tuple(warehouse_metadata),
        root=root,
    )


__all__ = [
    "DEFAULT_KNOWLEDGE_DIR",
    "ENTITY_ID",
    "KNOWN_ROLES",
    "METRIC_STATUSES",
    "NOT_ALNUM",
    "PLATFORM_NAMES",
    "POLICY_EFFECTS",
    "PURPOSE_WORD",
    "RATIFIED",
    "REPO_KNOWLEDGE_DIR",
    "ROLE_SEPARATOR",
    "TABLE_STATUSES",
    "UNKNOWN_ROLE",
    "AuditorFlags",
    "BusinessRule",
    "Concept",
    "ConceptMapping",
    "ConceptRelationship",
    "DataProduct",
    "Dataset",
    "ImportedSet",
    "JoinPath",
    "KnowledgeBase",
    "KnowledgeError",
    "Metric",
    "MetricLink",
    "OrgRole",
    "PlatformSpec",
    "Policy",
    "PurposeContext",
    "PurposeKeywords",
    "Relationship",
    "Report",
    "SemanticModel",
    "Standard",
    "TableDescription",
    "TableStatus",
    "Team",
    "WarehouseMetadata",
    "WarehouseSet",
    "column_policies",
    "load_knowledge",
    "load_policies",
    "match_purpose",
    "metric_guidance",
    "phrase_pattern",
    "policy_columns",
    "purpose_context_patterns",
    "purpose_keywords",
    "ratified_metrics_by_column",
    "restricts_table",
    "role_names",
    "split_column",
    "unknown_role_error",
]
