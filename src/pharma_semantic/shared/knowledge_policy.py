"""Policy input models, and the role, table, column and purpose rules."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable
from typing import Annotated

from pydantic import AfterValidator, ValidationInfo, field_validator

from .knowledge_input import AtKeyError, Input, Strs
from .knowledge_schema import (
    PURPOSE_WORD,
    RATIFIED,
    AuditorFlags,
    KnowledgeBase,
    KnowledgeError,
    Policy,
    PurposeContext,
    PurposeKeywords,
    phrase_pattern,
)


def _purpose_words(words: tuple[str, ...]) -> tuple[str, ...]:
    if not words:
        msg = "expected at least one word"
        raise ValueError(msg)
    if bad := [w for w in words if not PURPOSE_WORD.match(w)]:
        msg = f"{bad} must be lowercase words split by single spaces"
        raise ValueError(msg)
    if len(set(words)) != len(words):
        msg = "repeated words"
        raise ValueError(msg)
    return words


PurposeWords = Annotated[Strs, AfterValidator(_purpose_words)]
"""Purpose keywords or context words, each checked by ``PURPOSE_WORD``."""


class _Restricts(Input):
    tables: Strs = ()
    columns: Strs = ()
    table_status: Strs = ()
    purposes: Strs = ()


class _PurposeContextIn(Input):
    categories: Strs
    words: PurposeWords


class _AuditorFlagsIn(Input):
    arms: Strs
    names: Strs
    schemas: Strs
    statements: Strs
    catalogs: Strs = ()
    functions: Strs = ()

    def build(self) -> AuditorFlags:
        return AuditorFlags(**self.model_dump())


class PolicyIn(Input):
    id: str
    name: str
    source_agreement: str
    effect: str
    text: str
    restricts: _Restricts
    applies_to_roles: Strs
    owner: str
    alternative: str
    permits_roles: Strs = ()
    purpose_keywords: dict[str, PurposeWords] | None = None
    purpose_context: _PurposeContextIn | None = None
    auditor_flags: _AuditorFlagsIn | None = None
    implementation_note: str = ""

    @field_validator("purpose_keywords")
    @classmethod
    def _keywords_name_purposes(
        cls, keywords: dict[str, tuple[str, ...]] | None, info: ValidationInfo
    ) -> dict[str, tuple[str, ...]] | None:
        restricts = info.data.get("restricts")
        if keywords is None or restricts is None:
            return keywords
        for category in keywords:
            if category not in restricts.purposes:
                raise AtKeyError(category, "not one of the policy's purposes")
        return keywords

    @field_validator("purpose_context")
    @classmethod
    def _context_has_keywords(
        cls, context: _PurposeContextIn | None, info: ValidationInfo
    ) -> _PurposeContextIn | None:
        if context is None or "purpose_keywords" not in info.data:
            return context
        known = set(info.data["purpose_keywords"] or ())
        if unknown := sorted(set(context.categories) - known):
            raise AtKeyError("categories", f"{unknown} have no purpose_keywords")
        return context

    def build(self) -> Policy:
        keywords = tuple(
            PurposeKeywords(category, words)
            for category, words in (self.purpose_keywords or {}).items()
        )
        context = self.purpose_context
        return Policy(
            id=self.id,
            name=self.name,
            source_agreement=self.source_agreement,
            effect=self.effect,
            text=self.text,
            purposes=self.restricts.purposes,
            applies_to_roles=self.applies_to_roles,
            owner=self.owner,
            alternative=self.alternative,
            tables=self.restricts.tables,
            columns=self.restricts.columns,
            table_status=self.restricts.table_status,
            permits_roles=self.permits_roles,
            purpose_keywords=keywords,
            purpose_context=(
                PurposeContext(context.categories, context.words) if context else None
            ),
            auditor_flags=self.auditor_flags.build() if self.auditor_flags else None,
            implementation_note=self.implementation_note,
        )


class PoliciesFile(Input):
    """``policies.yaml``."""

    policies: tuple[PolicyIn, ...] = ()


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
