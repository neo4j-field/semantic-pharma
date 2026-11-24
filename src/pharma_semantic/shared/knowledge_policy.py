"""Parse policies and resolve role, table, column and purpose rules."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from typing import Any

from .knowledge_schema import (
    PURPOSE_WORD,
    RATIFIED,
    AuditorFlags,
    KnowledgeBase,
    KnowledgeError,
    Policy,
    PurposeContext,
    PurposeKeywords,
    _check_keys,
    _strs,
    phrase_pattern,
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
