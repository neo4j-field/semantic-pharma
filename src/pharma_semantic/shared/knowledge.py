"""Schema and loader for the shared knowledge files in ``semantic/shared/knowledge/``.

Each YAML file maps to frozen dataclasses. The loader checks the shape of every
entry: required keys, no unknown keys and the right container types. It does not
check names against the manifest. ``validate.py`` does that.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from pharma_settings.resources import DEFAULT_NAMES

DEFAULT_KNOWLEDGE_DIR = Path("semantic/shared/knowledge")
REPO_KNOWLEDGE_DIR = Path(__file__).resolve().parents[3] / DEFAULT_KNOWLEDGE_DIR
"""The repository's knowledge, for code that runs without a ``--knowledge`` option."""

POLICY_EFFECTS = frozenset({"deny", "allow_only", "mask"})
TABLE_STATUSES = frozenset({"deprecated", "sandbox"})
RATIFIED = "ratified"
"""The status of a ratified metric. A table no status entry marks is ratified too."""
METRIC_STATUSES = frozenset({RATIFIED, "unratified"})
PLATFORM_NAMES = frozenset({"databricks", "fabric"})
PURPOSE_WORD = re.compile(r"^[a-z0-9]+( [a-z0-9]+)*$")
"""A purpose keyword or context word: lowercase words split by single spaces.

The limit keeps every pattern from ``phrase_pattern`` free of regex syntax, so
Python ``re``, Databricks ``RLIKE`` and DuckDB read it the same way.
"""
NOT_ALNUM = "[^a-z0-9]"
"""One character that is not a lowercase letter or a digit: a word edge."""
ENTITY_ID = re.compile(r"^[a-z]([a-z0-9-]{0,61}[a-z0-9])?$")
"""An RFC-1034 label: the form of every data product and concept id."""


class KnowledgeError(ValueError):
    """A knowledge file is missing, unreadable or has a malformed entry."""


def _check_keys(
    raw: Any, where: str, required: Iterable[str], optional: Iterable[str] = ()
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise KnowledgeError(f"{where}: expected a mapping, got {type(raw).__name__}")
    required_set, allowed = set(required), set(required) | set(optional)
    if missing := sorted(required_set - raw.keys()):
        raise KnowledgeError(f"{where}: missing keys {missing}")
    if unknown := sorted(raw.keys() - allowed):
        raise KnowledgeError(f"{where}: unknown keys {unknown}")
    return raw


def _strs(raw: Any, where: str) -> tuple[str, ...]:
    if raw is None:
        return ()
    if isinstance(raw, str):
        return (raw,)
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        raise KnowledgeError(f"{where}: expected a list of strings")
    return tuple(raw)


def _list(raw: Any, where: str) -> list[Any]:
    if not isinstance(raw, list):
        raise KnowledgeError(f"{where}: expected a list")
    return raw


# ---------------------------------------------------------------- platforms.yaml


@dataclass(frozen=True)
class PlatformSpec:
    name: str
    namespace_prefix: str
    schemas: tuple[str, ...]
    case: str
    description: str
    federated_namespace: str | None = None


# ---------------------------------------------------------------- semantic_model.yaml


@dataclass(frozen=True)
class Dataset:
    name: str
    source: str
    fields: tuple[str, ...]
    """The ANSI_SQL expression of each field. For datasets these are column names."""
    primary_key: tuple[str, ...] = ()
    description: str = ""


@dataclass(frozen=True)
class Relationship:
    name: str
    from_dataset: str
    to_dataset: str
    from_columns: tuple[str, ...]
    to_columns: tuple[str, ...]


@dataclass(frozen=True)
class Metric:
    name: str
    description: str
    expression: str


@dataclass(frozen=True)
class SemanticModel:
    name: str
    description: str
    instructions: str
    datasets: tuple[Dataset, ...]
    relationships: tuple[Relationship, ...]
    metrics: tuple[Metric, ...]


# ---------------------------------------------------------------- other files


@dataclass(frozen=True)
class JoinPath:
    name: str
    from_concept: str
    to_concept: str
    platforms: tuple[str, ...]
    description: str
    steps: tuple[str, ...]
    transform: str | None = None
    max_depth: int | None = None


@dataclass(frozen=True)
class MetricLink:
    name: str
    measures: str
    ratified_by: str
    status: str
    computed_from: tuple[str, ...]
    variant_of: str | None = None


def metric_guidance(status: str | None, variant_of: str | None) -> str | None:
    """What an agent does with a metric of this status, in one or two sentences.

    A ratified metric, or one with no status, has no guidance. Any other metric
    is refused, and the metric it is a variant of is named as the one to use.
    Both arms give these words: the Genie text and get_context's metrics.
    """
    if status is None or status == "ratified":
        return None
    instead = f" Use {variant_of} instead." if variant_of else ""
    return f"Refuse to report it.{instead}"


@dataclass(frozen=True)
class BusinessRule:
    id: str
    name: str
    owner: str
    concepts: tuple[str, ...]
    text: str


@dataclass(frozen=True)
class PurposeKeywords:
    """Words or phrases that signal one purpose category in a free-text purpose.

    Each one matches as a whole word or phrase (see ``phrase_pattern``). Both
    arms' check_policy match against the same list.
    """

    category: str
    keywords: tuple[str, ...]


@dataclass(frozen=True)
class PurposeContext:
    """Purpose categories that count only when the purpose names one of
    ``words`` as a whole word or phrase, such as a ranking that is about reps."""

    categories: tuple[str, ...]
    words: tuple[str, ...]

    @property
    def pattern(self) -> str:
        """A regex that finds any of ``words`` as a whole word or phrase."""
        return phrase_pattern(self.words)


def phrase_pattern(phrases: Iterable[str]) -> str:
    """A regex that finds any of ``phrases`` as a whole word or phrase.

    The match runs on lowercased text. A phrase must start and end at a word
    edge: the start or end of the text or a character that is not a letter or a
    digit. A space inside a phrase matches any run of such characters or none,
    so "sales force" finds "sales force", "sales-force" and "salesforce". The
    pattern reads the same in Python ``re``, Databricks ``RLIKE`` and DuckDB.
    """
    sep = f"{NOT_ALNUM}*"
    alternatives = "|".join(sep.join(p.split(" ")) for p in phrases)
    return f"(^|{NOT_ALNUM})({alternatives})({NOT_ALNUM}|$)"


@dataclass(frozen=True)
class AuditorFlags:
    """What the auditor flags when an arm that must not see the semantic layer
    reaches it: names in any form, schemas and catalogs read, functions called and
    statement kinds run."""

    arms: tuple[str, ...]
    names: tuple[str, ...]
    schemas: tuple[str, ...]
    statements: tuple[str, ...]
    catalogs: tuple[str, ...] = ()
    functions: tuple[str, ...] = ()


@dataclass(frozen=True)
class Policy:
    id: str
    name: str
    source_agreement: str
    effect: str
    text: str
    purposes: tuple[str, ...]
    applies_to_roles: tuple[str, ...]
    owner: str
    alternative: str
    tables: tuple[str, ...] = ()
    columns: tuple[str, ...] = ()
    table_status: tuple[str, ...] = ()
    permits_roles: tuple[str, ...] = ()
    purpose_keywords: tuple[PurposeKeywords, ...] = ()
    purpose_context: PurposeContext | None = None
    auditor_flags: AuditorFlags | None = None
    implementation_note: str = ""
    """How the deployment enforces the policy. For people only: neither arm
    compiles or returns it."""


@dataclass(frozen=True)
class Standard:
    key: str
    name: str
    uri: str


@dataclass(frozen=True)
class ConceptMapping:
    table: str
    columns: tuple[str, ...]


@dataclass(frozen=True)
class Concept:
    id: str
    name: str
    area: str
    definition: str
    aligned_with: tuple[tuple[str, str], ...]
    maps_to: tuple[ConceptMapping, ...]
    synonyms: tuple[str, ...] = ()
    """Words and phrases a question may use for the concept, such as "customer"."""
    id_prefixes: tuple[str, ...] = ()
    """Prefixes of the concept's ids, such as ``RM`` in ``RM-221``."""


@dataclass(frozen=True)
class ConceptRelationship:
    source: str
    type: str
    target: str


@dataclass(frozen=True)
class DataProduct:
    id: str
    name: str
    owner: str
    status: str
    description: str
    tables: tuple[str, ...]
    realizes: tuple[str, ...]


@dataclass(frozen=True)
class Report:
    name: str
    owner: str
    description: str
    reads: tuple[str, ...]
    metrics: tuple[str, ...]


@dataclass(frozen=True)
class Team:
    name: str
    description: str


@dataclass(frozen=True)
class OrgRole:
    name: str
    team: str
    description: str


@dataclass(frozen=True)
class TableStatus:
    table: str
    status: str
    replaced_by: str | None = None
    reason: str | None = None


@dataclass(frozen=True)
class ImportedSet:
    name: str
    source: str
    key: tuple[str, ...]
    fields: tuple[str, ...]
    optional: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()

    @property
    def required(self) -> tuple[str, ...]:
        return tuple(f for f in self.fields if f not in self.optional)


@dataclass(frozen=True)
class WarehouseSet:
    name: str
    key: str
    from_table: str
    fields: dict[str, str]
    """Output field name to the fully qualified column it comes from."""
    join: str | None = None


@dataclass(frozen=True)
class TableDescription:
    table: str
    description: str
    columns: dict[str, str]


@dataclass(frozen=True)
class WarehouseMetadata:
    """Frozen original-level metadata for one table, served by ``describe_table``."""

    table: str
    comment: str | None
    comment_recovered: bool
    not_null: tuple[str, ...]


@dataclass(frozen=True)
class KnowledgeBase:
    platforms: tuple[PlatformSpec, ...]
    semantic_models: tuple[SemanticModel, ...]
    join_paths: tuple[JoinPath, ...]
    metric_links: tuple[MetricLink, ...]
    business_rules: tuple[BusinessRule, ...]
    policies: tuple[Policy, ...]
    standards: tuple[Standard, ...]
    concepts: tuple[Concept, ...]
    concept_relationships: tuple[ConceptRelationship, ...]
    data_products: tuple[DataProduct, ...]
    reports: tuple[Report, ...]
    teams: tuple[Team, ...]
    roles: tuple[OrgRole, ...]
    table_status: tuple[TableStatus, ...]
    imported_sets: tuple[ImportedSet, ...]
    warehouse_sets: tuple[WarehouseSet, ...]
    table_descriptions: tuple[TableDescription, ...]
    warehouse_metadata: tuple[WarehouseMetadata, ...]
    root: Path = field(default=DEFAULT_KNOWLEDGE_DIR)

    def metrics(self) -> dict[str, Metric]:
        return {m.name: m for model in self.semantic_models for m in model.metrics}

    def status_of(self, table: str) -> TableStatus | None:
        return next((s for s in self.table_status if s.table == table), None)

    def metadata_of(self, table: str) -> WarehouseMetadata | None:
        return next((m for m in self.warehouse_metadata if m.table == table), None)


# ---------------------------------------------------------------- parsers


def _expression(raw: Any, where: str) -> str:
    body = _check_keys(raw, where, ["dialects"])
    dialects = _list(body["dialects"], f"{where}.dialects")
    ansi = [
        d for d in dialects if isinstance(d, dict) and d.get("dialect") == "ANSI_SQL"
    ]
    if len(ansi) != 1:
        raise KnowledgeError(f"{where}: expected exactly one ANSI_SQL dialect")
    entry = _check_keys(ansi[0], where, ["dialect", "expression"])
    return str(entry["expression"])


def _dataset(raw: Any, where: str) -> Dataset:
    body = _check_keys(
        raw, where, ["name", "source", "fields"], ["primary_key", "description"]
    )
    fields = []
    for i, f in enumerate(_list(body["fields"], f"{where}.fields")):
        fw = f"{where}.fields[{i}]"
        entry = _check_keys(f, fw, ["name", "expression"], ["dimension", "description"])
        fields.append(_expression(entry["expression"], fw))
    return Dataset(
        name=body["name"],
        source=body["source"],
        fields=tuple(fields),
        primary_key=_strs(body.get("primary_key"), f"{where}.primary_key"),
        description=body.get("description", ""),
    )


def _semantic_model(raw: Any, where: str) -> SemanticModel:
    body = _check_keys(
        raw,
        where,
        ["name", "description", "datasets", "metrics"],
        ["ai_context", "relationships"],
    )
    ai = _check_keys(
        body.get("ai_context", {}), f"{where}.ai_context", [], ["instructions"]
    )
    rels = []
    for i, r in enumerate(body.get("relationships") or []):
        rw = f"{where}.relationships[{i}]"
        rb = _check_keys(r, rw, ["name", "from", "to", "from_columns", "to_columns"])
        rels.append(
            Relationship(
                rb["name"],
                rb["from"],
                rb["to"],
                _strs(rb["from_columns"], rw),
                _strs(rb["to_columns"], rw),
            )
        )
    metrics = []
    for i, m in enumerate(_list(body["metrics"], f"{where}.metrics")):
        mw = f"{where}.metrics[{i}]"
        mb = _check_keys(m, mw, ["name", "expression"], ["description"])
        metrics.append(
            Metric(
                mb["name"], mb.get("description", ""), _expression(mb["expression"], mw)
            )
        )
    return SemanticModel(
        name=body["name"],
        description=body["description"],
        instructions=ai.get("instructions", ""),
        datasets=tuple(
            _dataset(d, f"{where}.datasets[{i}]")
            for i, d in enumerate(_list(body["datasets"], f"{where}.datasets"))
        ),
        relationships=tuple(rels),
        metrics=tuple(metrics),
    )


def _join_path(raw: Any, where: str) -> JoinPath:
    b = _check_keys(
        raw,
        where,
        ["name", "from_concept", "to_concept", "platforms", "description", "steps"],
        ["transform", "max_depth"],
    )
    return JoinPath(
        name=b["name"],
        from_concept=b["from_concept"],
        to_concept=b["to_concept"],
        platforms=_strs(b["platforms"], where),
        description=b["description"],
        steps=_strs(b["steps"], where),
        transform=b.get("transform"),
        max_depth=b.get("max_depth"),
    )


def _metric_link(name: str, raw: Any, where: str) -> MetricLink:
    b = _check_keys(
        raw,
        where,
        ["measures", "ratified_by", "status", "computed_from"],
        ["variant_of"],
    )
    return MetricLink(
        name=name,
        measures=b["measures"],
        ratified_by=b["ratified_by"],
        status=b["status"],
        computed_from=_strs(b["computed_from"], where),
        variant_of=b.get("variant_of"),
    )


def _purpose_keywords(
    raw: Any, where: str, purposes: tuple[str, ...]
) -> tuple[PurposeKeywords, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, dict):
        raise KnowledgeError(f"{where}: expected a mapping")
    out = []
    for category, keywords in raw.items():
        cw = f"{where}.{category}"
        if category not in purposes:
            raise KnowledgeError(f"{cw}: not one of the policy's purposes")
        out.append(PurposeKeywords(str(category), _purpose_words(keywords, cw)))
    return tuple(out)


def _purpose_words(raw: Any, where: str) -> tuple[str, ...]:
    words = _strs(raw, where)
    if not words:
        raise KnowledgeError(f"{where}: expected at least one word")
    if bad := [w for w in words if not PURPOSE_WORD.match(w)]:
        raise KnowledgeError(
            f"{where}: {bad} must be lowercase words split by single spaces"
        )
    if len(set(words)) != len(words):
        raise KnowledgeError(f"{where}: repeated words")
    return words


def _purpose_context(
    raw: Any, where: str, keywords: tuple[PurposeKeywords, ...]
) -> PurposeContext | None:
    if raw is None:
        return None
    b = _check_keys(raw, where, ["categories", "words"])
    categories = _strs(b["categories"], f"{where}.categories")
    if unknown := sorted(set(categories) - {k.category for k in keywords}):
        raise KnowledgeError(f"{where}.categories: {unknown} have no purpose_keywords")
    return PurposeContext(categories, _purpose_words(b["words"], f"{where}.words"))


def _auditor_flags(raw: Any, where: str) -> AuditorFlags | None:
    if raw is None:
        return None
    b = _check_keys(
        raw,
        where,
        ["arms", "names", "schemas", "statements"],
        ["catalogs", "functions"],
    )
    return AuditorFlags(
        arms=_strs(b["arms"], f"{where}.arms"),
        names=_strs(b["names"], f"{where}.names"),
        schemas=_strs(b["schemas"], f"{where}.schemas"),
        statements=_strs(b["statements"], f"{where}.statements"),
        catalogs=_strs(b.get("catalogs"), f"{where}.catalogs"),
        functions=_strs(b.get("functions"), f"{where}.functions"),
    )


def _policy(raw: Any, where: str) -> Policy:
    b = _check_keys(
        raw,
        where,
        [
            "id",
            "name",
            "source_agreement",
            "effect",
            "text",
            "restricts",
            "applies_to_roles",
            "owner",
            "alternative",
        ],
        [
            "permits_roles",
            "purpose_keywords",
            "purpose_context",
            "auditor_flags",
            "implementation_note",
        ],
    )
    r = _check_keys(
        b["restricts"],
        f"{where}.restricts",
        [],
        ["tables", "columns", "table_status", "purposes"],
    )
    purposes = _strs(r.get("purposes"), where)
    keywords = _purpose_keywords(
        b.get("purpose_keywords"), f"{where}.purpose_keywords", purposes
    )
    note = b.get("implementation_note", "")
    if not isinstance(note, str):
        raise KnowledgeError(f"{where}.implementation_note: expected a string")
    return Policy(
        id=b["id"],
        name=b["name"],
        source_agreement=b["source_agreement"],
        effect=b["effect"],
        text=b["text"],
        purposes=purposes,
        applies_to_roles=_strs(b["applies_to_roles"], where),
        owner=b["owner"],
        alternative=b["alternative"],
        tables=_strs(r.get("tables"), where),
        columns=_strs(r.get("columns"), where),
        table_status=_strs(r.get("table_status"), where),
        permits_roles=_strs(b.get("permits_roles"), where),
        purpose_keywords=keywords,
        purpose_context=_purpose_context(
            b.get("purpose_context"), f"{where}.purpose_context", keywords
        ),
        auditor_flags=_auditor_flags(b.get("auditor_flags"), f"{where}.auditor_flags"),
        implementation_note=note,
    )


def purpose_keywords(policies: Iterable[Policy]) -> dict[str, tuple[str, ...]]:
    """Each purpose category to the keywords that signal it.

    Categories keep their order in policies.yaml.
    """
    out: dict[str, tuple[str, ...]] = {}
    for policy in policies:
        for entry in policy.purpose_keywords:
            if entry.category in out:
                raise KnowledgeError(
                    f"policies.yaml: purpose {entry.category!r} has keywords on "
                    "more than one policy"
                )
            out[entry.category] = entry.keywords
    return out


def purpose_context_patterns(policies: Iterable[Policy]) -> dict[str, str]:
    """Each purpose category that needs context to the regex that finds it.

    A category counts only when its keywords and this pattern both match.
    """
    out: dict[str, str] = {}
    for policy in policies:
        if policy.purpose_context is None:
            continue
        for category in policy.purpose_context.categories:
            if category in out:
                raise KnowledgeError(
                    f"policies.yaml: purpose {category!r} has context on more "
                    "than one policy"
                )
            out[category] = policy.purpose_context.pattern
    return out


def role_names(kb: KnowledgeBase) -> list[str]:
    """The requester roles in org.yaml, sorted by name.

    Both arms' check_policy accept only these roles: arm D reads them from
    ``ref.roles`` and arm N from the Role nodes, both loaded from this list.
    """
    return sorted(role.name for role in kb.roles)


UNKNOWN_ROLE = "unknown role "
KNOWN_ROLES = "; known roles: "
ROLE_SEPARATOR = ", "
"""The parts of the unknown-role error. Arm D's check_policy builds the same
text in SQL from these parts."""


def unknown_role_error(requested: str, known: Iterable[str]) -> str:
    """The error both arms' check_policy give for a role that is not known.

    It holds the role as requested, then the known roles sorted by name, such
    as ``unknown role CEO; known roles: COMP_ANALYST, FIELD_SALES``.
    """
    return f"{UNKNOWN_ROLE}{requested}{KNOWN_ROLES}{ROLE_SEPARATOR.join(sorted(known))}"


def split_column(ref: str) -> tuple[str, str]:
    """A column reference, ``<table>.<column>``, split into its table and column."""
    table, _, column = ref.rpartition(".")
    return table, column


def policy_columns(policy: Policy, table: str) -> list[str]:
    """The columns of ``table`` that ``policy`` restricts, in the policy's order."""
    return [column for t, column in map(split_column, policy.columns) if t == table]


def restricts_table(
    table: str,
    status: str | None,
    *,
    tables: Collection[str],
    column_tables: Collection[str],
    table_status: Collection[str],
) -> bool:
    """Whether a policy restricts ``table``, whose status is ``status``.

    A policy restricts a table that it names, a table one of its columns is in,
    or a table whose status it lists. The policy comes as plain names, so arm D
    passes the parts of a ``Policy`` and arm N the parts of its graph row.
    """
    return (
        table in tables
        or table in column_tables
        or (bool(status) and status in table_status)
    )


def ratified_metrics_by_column(kb: KnowledgeBase, table: str) -> dict[str, list[str]]:
    """The ratified metrics computed from each column of ``table``, sorted by name.

    Arm D's column docs say "Used by ratified metrics". Arm N reads the same
    COMPUTED_FROM links from the graph, loaded from the same metric links.
    """
    out: dict[str, set[str]] = {}
    for link in kb.metric_links:
        if link.status != RATIFIED:
            continue
        for ref in link.computed_from:
            t, column = split_column(ref)
            if t == table:
                out.setdefault(column, set()).add(link.name)
    return {column: sorted(names) for column, names in out.items()}


def column_policies(kb: KnowledgeBase, table: str) -> dict[str, list[Policy]]:
    """The policies that restrict each column of ``table``, ordered by id.

    Arm D's column docs say "Governed by". Arm N reads the same RESTRICTS links
    to the column from the graph.
    """
    out: dict[str, list[Policy]] = {}
    for policy in sorted(kb.policies, key=lambda p: p.id):
        for column in policy_columns(policy, table):
            out.setdefault(column, []).append(policy)
    return out


def match_purpose(
    purpose: str,
    keywords: dict[str, tuple[str, ...]],
    patterns: dict[str, str],
) -> list[str]:
    """The categories a free-text purpose signals, sorted by name.

    A category matches when the lowercased purpose holds one of its keywords as
    a whole word or phrase and, if it has a context pattern, the pattern also
    matches. Arm D's SQL sorts its categories the same way.
    """
    text = purpose.lower()
    found = []
    for category, words in keywords.items():
        if not any(re.search(phrase_pattern((w,)), text) for w in words):
            continue
        pattern = patterns.get(category)
        if pattern is not None and re.search(pattern, text) is None:
            continue
        found.append(category)
    return sorted(found)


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
