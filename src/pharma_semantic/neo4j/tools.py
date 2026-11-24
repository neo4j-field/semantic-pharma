"""The five arm N tools over the knowledge layer, built to contract C3.

Each tool takes the JSON input object as a dict and returns a ``ToolResult``.
The tools read only the graph, so ``meta.platform`` is ``None`` and ``meta.sql``
stays empty. Bad input and graph errors come back as ``ToolResult.error``.

The Cypher lives in ``semantic/neo4j/tools.cypher``. Python only ranks concepts
and prior decisions, picks one example path per finished good, sums lead-time
stages and applies the policy effects to the rows the graph returns.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from functools import cache
from typing import Any

from neo4j.exceptions import Neo4jError

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import LAYER_NAME
from pharma_semantic.neo4j.graph import Graph, Row
from pharma_semantic.neo4j.supply import strip_ndc, to_date
from pharma_semantic.shared.knowledge import (
    RATIFIED,
    REPO_KNOWLEDGE_DIR,
    load_policies,
    match_purpose,
    metric_guidance,
    purpose_context_patterns,
    purpose_keywords,
    restricts_table,
)
from pharma_semantic.shared.tool_contract import (
    ARM_N_TOOLS,
    INPUT_WHITESPACE,
    ROW_LIMIT,
    ToolMeta,
    ToolResult,
    trim_rows,
)

Tool = Callable[[Mapping[str, Any]], ToolResult]

FINISHED_GOOD = "FG"
CONTEXT_LIMIT = 8
DECISION_LIMIT = 3
NAME_SCORE = 3.0
MIN_OVERLAP = 0.5
SUBSTITUTE_RULE = "BR-SUB-01"
LEAD_TIME_RULE = "BR-LEAD-01"
MES = "MES standard times"
SINGLE_SOURCE = 1
ANY_PURPOSE = "any"

WAREHOUSE_SET_QUERIES = {
    "market_definition": "reference_market_definition",
    "reject_codes": "reference_reject_codes",
    "channels": "reference_channels",
    "territories": "reference_territories",
    "ndc_crosswalk": "reference_ndc_crosswalk",
}

# fmt: off
STOPWORDS = frozenset({
    "a", "about", "after", "all", "an", "and", "any", "are", "as", "at", "be",
    "been", "before", "but", "by", "can", "could", "did", "do", "doe", "does",
    "for", "from", "get", "got", "had", "ha", "has", "have", "how", "i", "if", "in",
    "into", "is", "it", "its", "last", "me", "my", "next", "not", "now", "of", "on",
    "or", "our", "over", "same", "so", "than", "that", "the", "their", "them",
    "then", "there", "these", "they", "thi", "this", "time", "to", "under", "up",
    "us", "use", "using", "wa", "was", "way", "we", "were", "what", "when", "where",
    "which", "who", "whom", "why", "will", "with", "would", "you"
})
# fmt: on
"""Words too common to tie a question to a concept or a prior decision. The
list holds both spellings of words ``_words`` strips an ``s`` from."""

ID_PATTERN = re.compile(r"\b([A-Za-z]+)-[A-Za-z0-9]+\b")
"""An id such as ``RM-221`` or ``DC-EAST``: a prefix, a hyphen and the rest."""

TABLE_QUOTING = re.compile(r"[`\"\[\]]")
"""Backticks, double quotes and brackets around a table name or its parts."""


class ToolInputError(ValueError):
    """The tool input is missing a field or has the wrong type."""


@dataclass(frozen=True)
class Truncatable:
    """A result with lists cut at ``ROW_LIMIT``, and the flag for ``meta.truncated``."""

    result: Any
    truncated: bool


def _text(args: Mapping[str, Any], name: str, required: bool = True) -> str | None:
    value = args.get(name)
    if value is None or value == "":
        if required:
            raise ToolInputError(f"missing required input {name!r}")
        return None
    if not isinstance(value, str):
        raise ToolInputError(f"input {name!r} must be a string")
    return value


def _focus(args: Mapping[str, Any]) -> list[str]:
    """``focus``, an optional list of strings as the harness schema declares it."""
    value = args.get("focus")
    if value is None:
        return []
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return value
    raise ToolInputError("input 'focus' must be a list of strings")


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


def normalize_table_name(name: str) -> str:
    """A requested table name without quoting or whitespace, in lower case."""
    unquoted = TABLE_QUOTING.sub("", name)
    return ".".join(part.strip() for part in unquoted.split(".")).lower()


@cache
def _purpose_rules() -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    """The purpose keywords and context patterns in the repository's policies.yaml.

    Arm D's check_policy reads the same rules from ``ref.purpose_keywords``,
    with the patterns built by the same ``phrase_pattern``.
    """
    policies = load_policies(REPO_KNOWLEDGE_DIR)
    return purpose_keywords(policies), purpose_context_patterns(policies)


def purpose_categories(purpose: str) -> list[str]:
    """The purpose categories a free-text purpose signals, sorted by name.

    Each keyword counts only as a whole word or phrase, so "drop" in "the NRx
    drop" is not "drop table".

    Ranking and performance purposes count only when the purpose names reps or
    territories, so "rank payers by volume" is not a rep ranking.
    """
    return match_purpose(purpose, *_purpose_rules())


class NeoTools:
    """The arm N tools over one graph. ``as_of`` defaults to the layer's as-of date."""

    def __init__(self, graph: Graph, as_of: date | None = None) -> None:
        self._graph = graph
        self._as_of = as_of

    def registry(self) -> dict[str, Tool]:
        tools: dict[str, Tool] = {
            "get_context": self.get_context,
            "trace_supply_exposure": self.trace_supply_exposure,
            "get_lead_times": self.get_lead_times,
            "get_reference": self.get_reference,
            "check_policy": self.check_policy,
        }
        assert tuple(tools) == ARM_N_TOOLS
        return tools

    # ------------------------------------------------------------ plumbing

    def _read(self, name: str, **params: Any) -> list[Row]:
        return self._graph.read(cypher.query(cypher.TOOLS_FILE, name), params)

    def as_of(self) -> date:
        if self._as_of is None:
            rows = self._read("layer_as_of", layer=LAYER_NAME)
            # neo4j.time.Date prints as an ISO date, so to_date reads it too.
            found = to_date(str(rows[0]["asOf"])) if rows else None
            if found is None:
                raise ToolInputError(
                    "the graph has no Layer node; run pharma-neo build"
                )
            self._as_of = found
        return self._as_of

    def _run(
        self, body: Callable[[Mapping[str, Any]], Any], args: Mapping[str, Any]
    ) -> ToolResult:
        started = time.perf_counter()
        meta = ToolMeta()
        try:
            if not isinstance(args, Mapping):
                raise ToolInputError("tool input must be a JSON object")
            result = body(args)
        except (ToolInputError, Neo4jError) as exc:
            meta.latency_s = round(time.perf_counter() - started, 4)
            return ToolResult(result=None, meta=meta, error=str(exc))
        meta.latency_s = round(time.perf_counter() - started, 4)
        if isinstance(result, Truncatable):
            meta.truncated = result.truncated
            result = result.result
        if isinstance(result, list):
            meta.rows_returned = len(result)
        return ToolResult(result=result, meta=meta)

    # ------------------------------------------------------------ get_context

    def get_context(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._get_context, args)

    def _get_context(self, args: Mapping[str, Any]) -> dict[str, Any]:
        question = _text(args, "question")
        role = _text(args, "role")
        assert question is not None and role is not None
        text = f"{question} {' '.join(_focus(args))}"
        terms = self._read("context_terms")
        names = rank_concepts(text, terms)
        if not names:
            # A policy that restricts no table holds for every question.
            return {
                "concepts": [],
                "data_products": [],
                "tables": [],
                "policies": context_policies(self._read("policy_rules"), [], role),
                "prior_decisions": [],
            }
        rank = {name: i for i, name in enumerate(names)}
        concepts = sorted(
            (
                {**c, "metrics": [guided(m) for m in c["metrics"]]}
                for c in self._read("context_concepts", names=names)
            ),
            key=lambda c: rank[c["name"]],
        )
        products = self._read("context_products", names=names)
        table_names = sorted(
            {m["table"] for c in concepts for m in c["maps_to"]}
            | {t for p in products for t in p["tables"]}
        )
        tables = [
            described(row)
            for row in self._read(
                "context_tables", tables=table_names, ratified=RATIFIED
            )
        ]
        prefixes = {p for row in terms for p in row["id_prefixes"]}
        artifacts = (
            set(names)
            | {t["table"] for t in tables}
            | {p["name"] for p in products}
            | {m["name"] for c in concepts for m in c["metrics"]}
        )
        return {
            "concepts": concepts,
            "data_products": products,
            "tables": tables,
            "policies": context_policies(self._read("policy_rules"), tables, role),
            "prior_decisions": rank_decisions(
                text, prefixes, artifacts, self._read("context_decisions")
            ),
        }

    def table_descriptions(self) -> dict[str, str | None]:
        """Each table's text for arm N's list_tables and describe_table.

        The rule is described(): the curated description, else the warehouse comment.
        """
        return {
            row["table"]: described(row)["description"]
            for row in self._read("table_descriptions")
        }

    # ------------------------------------------------------------ trace_supply_exposure

    def trace_supply_exposure(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._trace, args)

    def _trace(self, args: Mapping[str, Any]) -> Truncatable:
        supplier = _text(args, "supplier_id")
        material = _text(args, "material_id", required=False)
        if not self._read("supply_supplier_exists", supplierId=supplier):
            raise ToolInputError(f"unknown supplier {supplier}")
        as_of = self.as_of()
        starting = [
            {
                "material": r["material"],
                "name": r["name"],
                "qualified": r["qualified"],
                "alternates": r["alternates"],
                "single_source": r["qualified_suppliers"] == SINGLE_SOURCE,
            }
            for r in self._read(
                "supply_starting_materials", supplierId=supplier, materialId=material
            )
        ]
        if material is not None and not starting:
            raise ToolInputError(f"{supplier} does not supply {material}")
        start_ids = [s["material"] for s in starting]
        paths = self._read(
            "supply_trace",
            materials=start_ids,
            asOf=as_of,
            finishedGoodType=FINISHED_GOOD,
        )
        finished = _finished_goods(paths)
        on_paths = sorted({m for p in paths for m in p["path"]} - set(start_ids))
        single = self._read(
            "supply_single_source", materials=on_paths, singleSource=SINGLE_SOURCE
        )
        brands = sorted({b for f in finished for b in f.pop("_brands")})
        substitutes = [
            {
                "brand": s["brand"],
                "substitute": s["substitute"],
                "condition": s["condition"],
                "substitute_also_constrained": s["substitute"] in brands,
                "rule": SUBSTITUTE_RULE,
            }
            for s in self._read("supply_substitutes", brands=brands)
        ]
        traced = sorted(set(start_ids) | set(on_paths))
        expired = self._read("supply_expired_edge_count", materials=traced, asOf=as_of)
        lists = {
            "starting_materials": starting,
            "finished_goods": finished,
            "single_source_materials_downstream": single,
            "approved_substitute_check": substitutes,
        }
        trimmed = {name: trim_rows(rows) for name, rows in lists.items()}
        return Truncatable(
            {
                "supplier": supplier,
                "material_filter": material,
                "starting_materials": trimmed["starting_materials"][0],
                "finished_goods": trimmed["finished_goods"][0],
                "finished_good_count": len(finished),
                "ndc11_in_commercial_db": sum(
                    1 for f in finished if f["in_commercial_db"]
                ),
                "single_source_materials_downstream": trimmed[
                    "single_source_materials_downstream"
                ][0],
                "approved_substitute_check": trimmed["approved_substitute_check"][0],
                "expired_bom_edges_ignored_count": (
                    expired[0]["expired"] if expired else 0
                ),
            },
            any(cut for _, cut in trimmed.values()),
        )

    # ------------------------------------------------------------ get_lead_times

    def get_lead_times(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._lead_times, args)

    def _lead_times(self, args: Mapping[str, Any]) -> dict[str, Any]:
        material = _text(args, "material_id")
        finished = _text(args, "finished_good")
        types = {
            r["material"]: r["type"]
            for r in self._read("material_types", materialIds=[material, finished])
        }
        for wanted in (material, finished):
            if wanted not in types:
                raise ToolInputError(f"unknown material {wanted}")
        if types[finished] != FINISHED_GOOD:
            raise ToolInputError(
                f"{finished} is not a finished good (type {types[finished]})"
            )
        rows = self._read(
            "lead_time_stages",
            materialId=material,
            finishedGood=finished,
            asOf=self.as_of(),
        )
        if not rows:
            raise ToolInputError(f"no current BOM path from {material} to {finished}")
        stages = lead_time_stages(rows)
        return {
            "from_material": material,
            "to_finished_good": finished,
            "stages": stages,
            "total_days_from_arrival_to_dc": stages[-1]["cumulative_days"],
            "rule": LEAD_TIME_RULE,
        }

    # ------------------------------------------------------------ get_reference

    def get_reference(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._reference, args)

    def _reference(self, args: Mapping[str, Any]) -> Truncatable:
        set_name = _text(args, "set_name")
        assert set_name is not None
        key = args.get("key")
        key = None if key is None or key == "" else str(key)
        kinds = {r["name"]: r["kind"] for r in self._read("reference_sets")}
        if set_name not in kinds:
            known = ", ".join(sorted(kinds))
            raise ToolInputError(
                f"unknown reference set {set_name}; known sets: {known}"
            )
        # One row past the limit tells whether the result was cut.
        if kinds[set_name] == "imported":
            rows = [
                json.loads(r["data"])
                for r in self._read(
                    "reference_imported", setName=set_name, key=key, limit=ROW_LIMIT + 1
                )
            ]
        else:
            query = WAREHOUSE_SET_QUERIES.get(set_name)
            if query is None:
                raise ToolInputError(f"reference set {set_name} has no query")
            rows = self._read(query, key=key, limit=ROW_LIMIT + 1)
        return Truncatable(*trim_rows(rows))

    # ------------------------------------------------------------ check_policy

    def check_policy(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._check_policy, args)

    def _check_policy(self, args: Mapping[str, Any]) -> dict[str, Any]:
        tables = args.get("tables")
        if not isinstance(tables, list) or not all(isinstance(t, str) for t in tables):
            raise ToolInputError("input 'tables' must be a list of strings")
        requested_role = _text(args, "role")
        purpose = _text(args, "purpose")
        assert requested_role is not None and purpose is not None
        for name, value in (("role", requested_role), ("purpose", purpose)):
            if not value.strip(INPUT_WHITESPACE):
                raise ToolInputError(f"missing required input {name!r}")
        role = self._role(requested_role)
        names = [normalize_table_name(t) for t in tables]
        resolved = self._read("policy_tables", names=names) if names else []
        checked = {r["table"]: r["status"] for r in resolved if r["table"]}
        unknown = [tables[r["position"]] for r in resolved if not r["table"]]
        categories = purpose_categories(purpose)
        violations, masking = evaluate_policies(
            self._read("policy_rules"), checked, role, categories
        )
        if violations:
            decision = "deny"
        elif unknown:
            decision = "unknown"
        else:
            decision = "allow"
        return {
            "decision": decision,
            "role": role,
            "purpose": purpose,
            "purpose_categories": categories,
            "tables_checked": sorted(checked),
            "violations": violations,
            "masking": masking,
            "unknown_tables": unknown,
        }

    def _role(self, requested: str) -> str:
        """The Role node's name for the requested role, trimmed and matched
        without case. The Role nodes are the roles in org.yaml."""
        roles = [r["role"] for r in self._read("policy_roles")]
        wanted = requested.strip(INPUT_WHITESPACE).upper()
        for role in roles:
            if role.upper() == wanted:
                return str(role)
        raise ToolInputError(
            f"unknown role {requested}; known roles: {', '.join(roles)}"
        )


# ---------------------------------------------------------------- pure helpers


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


def guided(metric: Row) -> dict[str, Any]:
    """The metric row with its guidance: None when it is ratified, else the
    instruction to refuse it and use the metric it is a variant of."""
    variant_of = ", ".join(metric["variant_of"]) or None
    return {**metric, "guidance": metric_guidance(metric["status"], variant_of)}


def context_policies(
    policies: list[Row], tables: list[dict[str, Any]], role: str
) -> list[dict[str, Any]]:
    """The policies that restrict the context tables, through a table, a column
    or a table status, with the context tables each one restricts, plus every
    policy that restricts no table at all.

    A policy that names no table, column or table status, such as the agent
    operating limits, holds for every question, so it is always listed, with no
    tables. ``columns`` names the columns of the context tables the policy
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
        unscoped = not (p["tables"] or p["columns"] or p["table_status"])
        if not restricted and not unscoped:
            continue
        out.append(
            {
                "policy": p["policy"],
                "name": p["name"],
                "effect": p["effect"],
                "text": p["text"],
                "tables": sorted(restricted),
                "columns": [c for c in p["columns"] if c["table"] in restricted],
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
                    "id": d["id"],
                    "question": d["question"],
                    "answer": d["answer"],
                    "role": d["role"],
                    "when": _iso(d["when"]),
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


def _iso(value: Any) -> str | None:
    if value is None:
        return None
    if hasattr(value, "iso_format"):
        return str(value.iso_format())
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def _finished_goods(paths: list[Row]) -> list[dict[str, Any]]:
    """One entry per finished good: its shallowest path, ties broken by path ids."""
    best: dict[str, Row] = {}
    for p in sorted(paths, key=lambda p: (p["depth"], p["path"])):
        best.setdefault(p["finished_good"], p)
    out = []
    for fg in sorted(best):
        p = best[fg]
        packs = p["packs"]
        out.append(
            {
                "finished_good": fg,
                "product": packs[0]["pack"] if packs else p["name"],
                "ndc_dashed": p["ndc_dashed"],
                "ndc11": strip_ndc(p["ndc_dashed"]),
                "in_commercial_db": bool(packs),
                "via_material": p["via_material"],
                "depth": p["depth"],
                "example_path": p["path"],
                "_brands": [pk["brand"] for pk in packs if pk.get("brand")],
            }
        )
    return out


def lead_time_stages(rows: list[Row]) -> list[dict[str, Any]]:
    """Stage days per material. A material override replaces the type default,
    and a missing day count is zero."""
    stages = []
    cumulative = 0
    for r in sorted(rows, key=lambda r: r["position"]):
        override, default = r["override"], r["type_default"]
        times = override or default or {}
        if override:
            source = f"{MES}: material override"
        elif default:
            source = f"{MES}: {r['type']} default"
        else:
            source = f"{MES}: no entry"
        transit = times.get("transitDays") or 0
        make = times.get("makeDays") or 0
        qc = times.get("qcDays") or 0
        stage = transit + make + qc
        cumulative += stage
        stages.append(
            {
                "material": r["material"],
                "name": r["name"],
                "type": r["type"],
                "transit_days": transit,
                "make_days": make,
                "qc_days": qc,
                "note": times.get("note"),
                "source": source,
                "stage_days": stage,
                "cumulative_days": cumulative,
            }
        )
    return stages


def evaluate_policies(
    policies: list[Row],
    checked: Mapping[str, str | None],
    role: str,
    categories: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply each policy effect to the checked tables. Returns violations and masks."""
    violations: list[dict[str, Any]] = []
    masking: list[dict[str, Any]] = []

    def violation(p: Row, table: str | None) -> None:
        violations.append(
            {
                "policy": p["policy"],
                "table": table,
                "text": p["text"],
                "source_agreement": p["source_agreement"],
                "alternative": p["alternative"],
            }
        )

    for p in policies:
        applies = role in p["applies_to"]
        purposes = p["purposes"] or []
        purpose_hit = ANY_PURPOSE in purposes or bool(set(purposes) & set(categories))
        match p["effect"]:
            case "deny" if applies and purpose_hit:
                if p["tables"]:
                    for table in sorted(set(p["tables"]) & checked.keys()):
                        violation(p, table)
                elif p["table_status"]:
                    for table in sorted(checked):
                        if checked[table] in p["table_status"]:
                            violation(p, table)
                else:
                    violation(p, None)
            case "allow_only" if applies and role not in p["permits"]:
                for table in sorted(set(p["tables"]) & checked.keys()):
                    violation(p, table)
            case "mask" if applies:
                by_table: dict[str, list[str]] = {}
                for c in p["columns"]:
                    if c["table"] in checked:
                        by_table.setdefault(c["table"], []).append(c["column"])
                for table in sorted(by_table):
                    masking.append(
                        {
                            "policy": p["policy"],
                            "table": table,
                            "columns": by_table[table],
                            "text": p["text"],
                        }
                    )
            case _:
                pass  # the policy does not apply to this role or purpose
    return violations, masking
