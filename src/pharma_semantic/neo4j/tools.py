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
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from neo4j.exceptions import Neo4jError

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import LAYER_NAME
from pharma_semantic.neo4j.graph import Graph, Row
from pharma_semantic.neo4j.supply import to_date
from pharma_semantic.shared.knowledge import (
    RATIFIED,
    unknown_role_error,
)
from pharma_semantic.shared.tool_contract import (
    ARM_N_TOOLS,
    INPUT_WHITESPACE,
    ROW_LIMIT,
    ToolMeta,
    ToolResult,
    trim_rows,
)

from .tool_context import (
    CONTEXT_LIMIT,
    DECISION_LIMIT,
    ID_PATTERN,
    MIN_OVERLAP,
    NAME_SCORE,
    STOPWORDS,
    context_policies,
    described,
    guided,
    id_prefixes,
    phrase_score,
    rank_concepts,
    rank_decisions,
)
from .tool_policy import (
    ANY_PURPOSE,
    TABLE_QUOTING,
    evaluate_policies,
    normalize_table_name,
    purpose_categories,
)
from .tool_supply import (
    MES,
    _finished_goods,
    lead_time_stages,
)

Tool = Callable[[Mapping[str, Any]], ToolResult]

FINISHED_GOOD = "FG"
SUBSTITUTE_RULE = "BR-SUB-01"
LEAD_TIME_RULE = "BR-LEAD-01"

SINGLE_SOURCE = 1

WAREHOUSE_SET_QUERIES = {
    "market_definition": "reference_market_definition",
    "reject_codes": "reference_reject_codes",
    "channels": "reference_channels",
    "territories": "reference_territories",
    "ndc_crosswalk": "reference_ndc_crosswalk",
}

# fmt: off
"""An id such as ``RM-221`` or ``DC-EAST``: a prefix, a hyphen and the rest."""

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
        raise ToolInputError(unknown_role_error(requested, roles))


__all__ = [
    "ANY_PURPOSE",
    "CONTEXT_LIMIT",
    "DECISION_LIMIT",
    "FINISHED_GOOD",
    "ID_PATTERN",
    "LEAD_TIME_RULE",
    "MES",
    "MIN_OVERLAP",
    "NAME_SCORE",
    "SINGLE_SOURCE",
    "STOPWORDS",
    "SUBSTITUTE_RULE",
    "TABLE_QUOTING",
    "WAREHOUSE_SET_QUERIES",
    "NeoTools",
    "Tool",
    "ToolInputError",
    "Truncatable",
    "context_policies",
    "described",
    "evaluate_policies",
    "guided",
    "id_prefixes",
    "lead_time_stages",
    "normalize_table_name",
    "phrase_score",
    "purpose_categories",
    "rank_concepts",
    "rank_decisions",

]
