"""Rank graph context and assemble concept and prior decision results."""

from __future__ import annotations

import re
from typing import Any

from pharma_semantic.neo4j.graph import Row
from pharma_semantic.shared.concept_match import ConceptTerms
from pharma_semantic.shared.knowledge import (
    RATIFIED,
    metric_guidance,
    restricts_table,
)
from pharma_settings.resources import ResourceNames

CONTEXT_LIMIT = 8
DECISION_LIMIT = 3
NAME_SCORE = 3.0
MIN_OVERLAP = 0.5


STOPWORDS = frozenset(
    {
        "a",
        "about",
        "after",
        "all",
        "an",
        "and",
        "any",
        "are",
        "as",
        "at",
        "be",
        "been",
        "before",
        "but",
        "by",
        "can",
        "could",
        "did",
        "do",
        "doe",
        "does",
        "for",
        "from",
        "get",
        "got",
        "had",
        "ha",
        "has",
        "have",
        "how",
        "i",
        "if",
        "in",
        "into",
        "is",
        "it",
        "its",
        "last",
        "me",
        "my",
        "next",
        "not",
        "now",
        "of",
        "on",
        "or",
        "our",
        "over",
        "same",
        "so",
        "than",
        "that",
        "the",
        "their",
        "them",
        "then",
        "there",
        "these",
        "they",
        "thi",
        "this",
        "time",
        "to",
        "under",
        "up",
        "us",
        "use",
        "using",
        "wa",
        "was",
        "way",
        "we",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "whom",
        "why",
        "will",
        "with",
        "would",
        "you",
    }
)
"""Words too common to tie a question to a concept or a prior decision. The
list holds both spellings of words ``_words`` strips an ``s`` from."""

ID_PATTERN = re.compile(r"\b([A-Za-z]+)-[A-Za-z0-9]+\b")


def _words(text: str) -> list[str]:
    """Lower-case word tokens with a trailing plural ``s`` dropped."""
    out = []
    for word in re.findall(r"[a-z0-9]+", text.lower()):
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        out.append(word)
    return out


def _phrase(name: str) -> list[str]:
    """Words of a CamelCase, snake_case or spaced name."""
    spaced = re.sub(r"(?<=[a-z0-9])(?=[A-Z])", " ", name).replace("_", " ")
    return _words(spaced)


def _contains(words: list[str], phrase: list[str]) -> bool:
    n = len(phrase)
    return n > 0 and any(words[i : i + n] == phrase for i in range(len(words) - n + 1))


def _content(words: list[str]) -> set[str]:
    """The words that carry meaning: no stopwords, digits or single letters."""
    return {w for w in words if len(w) > 1 and not w.isdigit() and w not in STOPWORDS}


def phrase_score(words: list[str], phrase: list[str]) -> float:
    """How well a question's words match a name or synonym, from 0 to 1.

    The whole phrase in order scores 1. Otherwise the score is the share of the
    phrase's content words the question holds, when that share is at least
    ``MIN_OVERLAP``, and 0 below it.
    """
    if _contains(words, phrase):
        return 1.0
    wanted = _content(phrase)
    if not wanted:
        return 0.0
    overlap = len(wanted & set(words)) / len(wanted)
    return overlap if overlap >= MIN_OVERLAP else 0.0


def id_prefixes(text: str) -> set[str]:
    """The upper-case prefixes of the ids in the text: ``RM`` for ``RM-221``."""
    return {m.group(1).upper() for m in ID_PATTERN.finditer(text)}


def rank_concepts(text: str, terms: list[Row]) -> list[str]:
    """The concepts a question is about, best first, at most ``CONTEXT_LIMIT``.

    A concept scores ``NAME_SCORE`` times its best name or synonym match, and
    ``NAME_SCORE`` again when the question holds an id with one of its prefixes,
    such as ``RM-221``. Each metric, table, data product or report name that
    matches adds its match score. Ties go to the concept name.
    """
    words = _words(text)
    prefixes = id_prefixes(text)
    scored = []
    for row in terms:
        best = max(
            [phrase_score(words, _phrase(row["concept"]))]
            + [phrase_score(words, _words(s)) for s in row["synonyms"]]
        )
        score = NAME_SCORE * best
        if prefixes & {p.upper() for p in row["id_prefixes"]}:
            score += NAME_SCORE
        for name in (
            *row["metrics"],
            *row["tables"],
            *row["products"],
            *row["reports"],
        ):
            score += phrase_score(words, _phrase(name))
        if score:
            scored.append((-score, row["concept"]))
    return [name for _, name in sorted(scored)[:CONTEXT_LIMIT]]


def concept_terms_of(rows: list[Row]) -> list[ConceptTerms]:
    """The shared matcher's input from the graph's ``context_terms`` rows."""
    fields = ("synonyms", "id_prefixes", "metrics", "tables", "products", "reports")
    return [ConceptTerms(r["concept"], *(tuple(r[f]) for f in fields)) for r in rows]


def keyed(item: Row, field: str, name: str = "name") -> dict[str, Any]:
    """The item with its ``<field>:<key>`` knowledge key (steps.md "P1 key
    list"), the key being the item's ``name`` value."""
    return {**item, "key": f"{field}:{item[name]}"}


UNRATIFIED_FIELDS = ("name", "description", "status", "ratified_by", "variant_of")
"""All an unratified metric's P1 entry holds besides its guidance and key: no
expression, measure, source table, filter or SQL (revision 3.5)."""


def guided(metric: Row) -> dict[str, Any]:
    """The metric row with its guidance: None when it is ratified, else the
    instruction to refuse it and use the metric it is a variant of. An
    unratified metric keeps only ``UNRATIFIED_FIELDS``."""
    variant_of = ", ".join(metric["variant_of"]) or None
    guidance = metric_guidance(metric["status"], variant_of)
    if metric["status"] != RATIFIED:
        metric = {k: metric[k] for k in UNRATIFIED_FIELDS}
    return keyed({**metric, "guidance": guidance}, "metrics")


def concept_entry(concept: Row) -> dict[str, Any]:
    """The concept row with guided metrics, each relationship as one sorted
    ``"<source> <TYPE> <target>"`` string, and the knowledge keys."""
    return {
        **keyed(concept, "concepts", "id"),
        "metrics": [guided(m) for m in concept["metrics"]],
        "business_rules": [
            keyed(r, "business_rules", "id") for r in concept["business_rules"]
        ],
        "join_paths": [keyed(j, "join_paths") for j in concept["join_paths"]],
        "aligned_with": [keyed(a, "standards") for a in concept["aligned_with"]],
        "relationships": sorted(map(" ".join, concept["relationships"])),
    }


def platform_entry(row: Row) -> dict[str, Any]:
    """The platform row with the catalog names in its description and its
    physical names mapped to the run's catalogs [seq S2]."""
    return keyed(ResourceNames.from_env().physical_value(row), "platforms")


def context_table(row: Row) -> dict[str, Any]:
    """The described table with its keys: ``table_descriptions`` when it has
    a curated description, ``table_status`` when the status knowledge has an
    entry for it, whatever the status says (round 3 review NIT 2)."""
    table = row["table"]
    keys = [f"table_descriptions:{table}"] if row.get("description") else []
    if row.get("status_listed"):
        keys.append(f"table_status:{table}")
    out = described(row)
    out.pop("status_listed", None)
    return out | {"keys": keys}


def knowledge_keys(result: dict[str, Any]) -> list[str]:
    """Every knowledge key a get_context result serves, sorted."""
    keys = {t for row in result["tables"] for t in row["keys"]}
    nested = ("metrics", "business_rules", "join_paths", "aligned_with")
    for c in result["concepts"]:
        keys |= {f"concept_relationships:{r}" for r in c["relationships"]}
        keys |= {item["key"] for field in nested for item in c[field]}
    org = result["organization"]
    fields = ("concepts", "data_products", "policies", "prior_decisions")
    flat = [*fields, "certified_queries", "platforms"]
    items = [*(i for f in flat for i in result[f]), *org["teams"], *org["roles"]]
    return sorted(keys | {item["key"] for item in items})


def context_policies(
    policies: list[Row], tables: list[dict[str, Any]], role: str
) -> list[dict[str, Any]]:
    """The policies that restrict the context tables, through a table, a column
    or a table status, with the context tables each one restricts, plus every
    policy that names a table status or no table or column.

    A policy that names no table or column, such as the agent operating limits,
    is always listed. ``status_tables`` lists the tables that hold a status the
    policy names. ``columns`` names the columns of the context tables the policy
    restricts, and ``permits`` the roles an ``allow_only`` policy lets see the
    rows. ``applies_to`` lists the roles the policy applies to, and
    ``applies_to_role`` says whether the requester role is one of them.
    """
    status = {t["table"]: t.get("status") for t in tables}
    out = []
    for p in policies:
        column_tables = {c["table"] for c in p["columns"]}
        restricted = {
            t
            for t, s in status.items()
            if restricts_table(
                t,
                s,
                tables=p["tables"],
                column_tables=column_tables,
                table_status=p["table_status"] or (),
            )
        }
        always = p["table_status"] or not (p["tables"] or p["columns"])
        if not restricted and not always:
            continue
        out.append(
            {
                "key": f"policies:{p['policy']}",
                "policy": p["policy"],
                "name": p["name"],
                "effect": p["effect"],
                "text": p["text"],
                "tables": sorted(restricted),
                "columns": [c for c in p["columns"] if c["table"] in restricted],
                "status_tables": p["status_tables"],
                "purposes": p["purposes"] or [],
                "applies_to": p["applies_to"],
                "applies_to_role": role.lower() in {r.lower() for r in p["applies_to"]},
                "permits": p["permits"],
                "source_agreement": p["source_agreement"],
                "alternative": p["alternative"],
            }
        )
    return out


def _decision_terms(text: str, prefixes: set[str]) -> set[str]:
    """Content words, plus whole ids such as ``s-104`` whose prefix is known."""
    ids = {
        m.group(0).lower()
        for m in ID_PATTERN.finditer(text)
        if m.group(1).upper() in prefixes
    }
    return _content(_words(text)) | ids


def rank_decisions(
    text: str, prefixes: set[str], artifacts: set[str], decisions: list[Row]
) -> list[dict[str, Any]]:
    """The prior decisions related to a question, best first, at most
    ``DECISION_LIMIT``.

    A decision is related when its question shares two terms with this one, or
    one term and an artifact it used with the context. Shared artifacts and
    shared terms each count one toward the rank.
    """
    asked = _decision_terms(text, prefixes)
    known = {p.upper() for p in prefixes}
    ranked = []
    for d in decisions:
        shared_terms = asked & _decision_terms(d["question"], known)
        shared_artifacts = sorted(artifacts & set(d["used"]))
        if len(shared_terms) < 2 and not (shared_terms and shared_artifacts):
            continue
        score = len(shared_terms) + len(shared_artifacts)
        ranked.append(
            (
                -score,
                d["id"],
                {
                    "key": f"prior_decisions:{d['id']}",
                    "id": d["id"],
                    "question": d["question"],
                    "answer": d["answer"],
                    "role": d["role"],
                    # Neo4j and Python dates print as ISO text.
                    "when": None if d["when"] is None else str(d["when"]),
                    "artifacts_used": d["used"],
                    "shared_artifacts": shared_artifacts,
                    "sql": d["sql"],
                },
            )
        )
    return [entry for _, _, entry in sorted(ranked, key=lambda r: r[:2])][
        :DECISION_LIMIT
    ]


def described(row: Row) -> dict[str, Any]:
    """The table row with description = coalesce(description, comment).

    The curated description from kb.table_descriptions wins. A table without one
    shows its warehouse comment. Arm D's UC comments follow the same rule.
    """
    out = {k: v for k, v in row.items() if k != "comment"}
    out["description"] = row.get("description") or row.get("comment")
    return out
