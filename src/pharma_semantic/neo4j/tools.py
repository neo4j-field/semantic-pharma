"""The five arm N tools over the knowledge layer, built to contract C3.

Each tool takes the JSON input object as a dict and returns a ``ToolResult``.
The tools read only the graph, so ``meta.platform`` is ``None`` and ``meta.sql``
stays empty. Bad input and graph errors come back as ``ToolResult.error``.

The Cypher lives in ``semantic/neo4j/tools.cypher``. Python only ranks concepts,
picks one example path per finished good, sums lead-time stages and applies the
policy effects to the rows the graph returns.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any

from neo4j.exceptions import Neo4jError

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import LAYER_NAME
from pharma_semantic.neo4j.graph import Graph, Row
from pharma_semantic.neo4j.supply import strip_ndc, to_date
from pharma_semantic.shared.tool_contract import (
    ARM_N_TOOLS,
    ROW_LIMIT,
    ToolMeta,
    ToolResult,
)

Tool = Callable[[Mapping[str, Any]], ToolResult]

FINISHED_GOOD = "FG"
RATIFIED = "ratified"
CONTEXT_LIMIT = 6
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

REP_WORDS = ("rep", "reps", "representative", "territory", "territories", "sales force")
PURPOSE_KEYWORDS: dict[str, tuple[str, ...]] = {
    "compensation": ("compensation", "incentive", "bonus", "payout", "commission"),
    "rep_ranking": ("rank", "ranking", "leaderboard"),
    "rep_performance": ("performance", "coach", "coaching", "evaluat", "scorecard"),
    "write": ("write", "update", "insert", "delete", "modify", "drop", "create table"),
    "export": ("export", "download", "dump", "bulk extract"),
}
NEEDS_REP_CONTEXT = frozenset({"rep_ranking", "rep_performance"})
"""Ranking and performance purposes restrict only when they are about reps or
territories, so "rank payers by volume" is not a rep ranking."""


class ToolInputError(ValueError):
    """The tool input is missing a field or has the wrong type."""


@dataclass(frozen=True)
class Truncatable:
    """Result rows cut at ``ROW_LIMIT``, with the flag for ``meta.truncated``."""

    rows: list[dict[str, Any]]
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
    """``focus`` as C3 documents it, a string, or as the harness schema sends it,
    a list of strings."""
    value = args.get("focus")
    if value is None or value == "":
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        return value
    raise ToolInputError("input 'focus' must be a string or a list of strings")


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


def purpose_categories(purpose: str) -> list[str]:
    text = purpose.lower()
    words = set(_words(purpose))
    about_reps = any(w in words for w in REP_WORDS if " " not in w) or any(
        w in text for w in REP_WORDS if " " in w
    )
    found = []
    for category, keywords in PURPOSE_KEYWORDS.items():
        if not any(k in text for k in keywords):
            continue
        if category in NEEDS_REP_CONTEXT and not about_reps:
            continue
        found.append(category)
    return found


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
            result = result.rows
        if isinstance(result, list):
            meta.rows_returned = len(result)
        return ToolResult(result=result, meta=meta)

    # ------------------------------------------------------------ get_context

    def get_context(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._get_context, args)

    def _get_context(self, args: Mapping[str, Any]) -> dict[str, Any]:
        question = _text(args, "question")
        _text(args, "role")
        words = _words(f"{question} {' '.join(_focus(args))}")
        scored = []
        for row in self._read("context_terms"):
            score = 3 if _contains(words, _phrase(row["concept"])) else 0
            for name in (*row["metrics"], *row["tables"], *row["products"]):
                if _contains(words, _phrase(name)):
                    score += 1
            if score:
                scored.append((-score, row["concept"]))
        names = [name for _, name in sorted(scored)[:CONTEXT_LIMIT]]
        if not names:
            return {"concepts": [], "data_products": [], "tables": []}
        rank = {name: i for i, name in enumerate(names)}
        concepts = sorted(
            self._read("context_concepts", names=names, ratified=RATIFIED),
            key=lambda c: rank[c["name"]],
        )
        products = self._read("context_products", names=names)
        tables = sorted(
            {m["table"] for c in concepts for m in c["maps_to"]}
            | {t for p in products for t in p["tables"]}
        )
        return {
            "concepts": concepts,
            "data_products": products,
            "tables": [
                described(row) for row in self._read("context_tables", tables=tables)
            ],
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

    def _trace(self, args: Mapping[str, Any]) -> dict[str, Any]:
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
        expired = [
            {
                "former_parent": e["former_parent"],
                "material": e["material"],
                "ended": _iso(e["ended"]),
            }
            for e in self._read("supply_expired_edges", materials=traced, asOf=as_of)
        ]
        return {
            "supplier": supplier,
            "material_filter": material,
            "starting_materials": starting,
            "finished_goods": finished,
            "finished_good_count": len(finished),
            "ndc11_in_commercial_db": sum(1 for f in finished if f["in_commercial_db"]),
            "single_source_materials_downstream": single,
            "approved_substitute_check": substitutes,
            "expired_bom_edges_ignored": expired,
        }

    # ------------------------------------------------------------ get_lead_times

    def get_lead_times(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._lead_times, args)

    def _lead_times(self, args: Mapping[str, Any]) -> dict[str, Any]:
        material = _text(args, "material_id")
        finished = _text(args, "finished_good")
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
        return Truncatable(rows[:ROW_LIMIT], len(rows) > ROW_LIMIT)

    # ------------------------------------------------------------ check_policy

    def check_policy(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._check_policy, args)

    def _check_policy(self, args: Mapping[str, Any]) -> dict[str, Any]:
        tables = args.get("tables")
        if not isinstance(tables, list) or not all(isinstance(t, str) for t in tables):
            raise ToolInputError("input 'tables' must be a list of strings")
        role = _text(args, "role")
        purpose = _text(args, "purpose")
        assert role is not None and purpose is not None
        resolved = self._read("policy_tables", names=tables) if tables else []
        checked = {r["table"]: r["status"] for r in resolved if r["table"]}
        unknown = [r["requested"] for r in resolved if not r["table"]]
        categories = purpose_categories(purpose)
        violations, masking = evaluate_policies(
            self._read("policy_rules"), checked, role, categories
        )
        return {
            "decision": "deny" if violations else "allow",
            "role": role,
            "purpose": purpose,
            "purpose_categories": categories,
            "tables_checked": sorted(checked),
            "violations": violations,
            "masking": masking,
            "unknown_tables": unknown,
        }


# ---------------------------------------------------------------- pure helpers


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
