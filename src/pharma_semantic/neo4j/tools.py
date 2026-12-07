"""The arm N tools over the knowledge layer, built to contract C3 and the B3
tool contract, docs/b3/tool-contract.md.

Each tool takes the JSON input object as a dict and returns a ``ToolResult``.
Bad input and graph errors come back as ``ToolResult.error``.

``registry`` holds the tools that read only the graph: get_context,
get_reference, check_policy, join_path (P4) and describe_object (P2). Their
``meta.platform`` is ``None`` and ``meta.sql`` stays empty. The graph holds
metadata only. ``get_reference`` returns an imported set's rows, and for a
warehouse set the source table, key, fields and join to query it with.

``warehouse_registry`` holds trace_supply_exposure (P5), shortest_bom_path
(P6) and query_metric (P3). The first two read their certified query text from
the graph, and query_metric builds SQL from a ratified metric's shared spec.
Each runs on the warehouse with the inputs as named parameters, as the
caller's principal.

The Cypher lives in ``semantic/neo4j/tools.cypher``. Python ranks concepts and
prior decisions, applies the policy effects, picks join paths and shapes the
rows the graph returns.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from functools import cache
from typing import Any

from neo4j.exceptions import Neo4jError

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.graph import Graph, Row
from pharma_semantic.shared.concept_match import match_concepts
from pharma_semantic.shared.context_shape import (
    concept_entry,
    context_policies,
    context_table,
    described,
    keyed,
    knowledge_keys,
    platform_entry,
    prior_decisions,
)
from pharma_semantic.shared.knowledge import (
    RATIFIED,
    KnowledgeBase,
    load_knowledge,
    unknown_role_error,
)
from pharma_semantic.shared.tags_constraints import (
    TagsAndConstraints,
    tags_and_constraints,
)
from pharma_semantic.shared.tool_contract import (
    INPUT_WHITESPACE,
    ROW_LIMIT,
    Platform,
    ToolMeta,
    ToolResult,
    trim_rows,
)
from pharma_settings.resources import ResourceNames

from .tool_context import concept_terms_of
from .tool_describe import TYPES, object_description
from .tool_join import NO_JOIN_PATH, NoJoinPathError, choose_paths
from .tool_metric import MetricInputError, metric_args, metric_sql
from .tool_policy import (
    evaluate_policies,
    normalize_table_name,
    purpose_categories,
)
from .tool_warehouse import Context, Input, Warehouse, schema_inputs

Tool = Callable[[Mapping[str, Any]], ToolResult]
WarehouseTool = Callable[[Mapping[str, Any], Context], ToolResult]
"""A tool that runs SQL on the warehouse as the caller's principal."""
Statement = tuple[dict[str, Any], str, Mapping[str, str | None]]
"""A warehouse tool's leading result keys, its SQL and its named parameters."""
ENDS = ("from", "to")
"""The two inputs of ``join_path``."""


class ToolInputError(ValueError):
    """The tool input is missing a field or has the wrong type."""


@cache
def _shared_knowledge() -> KnowledgeBase:
    return load_knowledge()


def shared_tags(name: str) -> TagsAndConstraints:
    """P2's tags and constraints of ``name`` over the shared knowledge. A name
    the knowledge does not hold raises ``UnknownNameError``."""
    return tags_and_constraints(_shared_knowledge(), name)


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


def _parameters(
    args: Mapping[str, Any], inputs: tuple[Input, ...]
) -> dict[str, str | None]:
    """The named parameter of each certified query input, ``None`` for a missing
    optional one. A missing or empty required input is an error."""
    if not isinstance(args, Mapping):
        raise ToolInputError("tool input must be a JSON object")
    if extra := sorted(set(args) - {i.name for i in inputs}):
        raise ToolInputError(f"unknown input fields: {', '.join(extra)}")
    return {i.name: _text(args, i.name, required=i.required) for i in inputs}


class NeoTools:
    """The arm N tools over one graph. No tool reads ``as_of``.

    ``warehouse`` runs the SQL of the tools in ``warehouse_registry``. Without
    one, those tools return an error envelope.
    """

    def __init__(
        self,
        graph: Graph,
        as_of: date | None = None,
        warehouse: Warehouse | None = None,
        tags_of: Callable[[str], TagsAndConstraints] | None = None,
    ) -> None:
        self._graph = graph
        self._as_of = as_of
        self._warehouse = warehouse
        self._tags_of = tags_of or shared_tags

    def registry(self) -> dict[str, Tool]:
        return {
            "get_context": self.get_context,
            "get_reference": self.get_reference,
            "check_policy": self.check_policy,
            "join_path": self.join_path,
            "describe_object": self.describe_object,
        }

    def warehouse_registry(self) -> dict[str, WarehouseTool]:
        """The tools that run SQL on the warehouse. Each also takes the caller's
        tool context, whose principal runs the SQL."""
        return {
            "trace_supply_exposure": self.trace_supply_exposure,
            "shortest_bom_path": self.shortest_bom_path,
            "query_metric": self.query_metric,
        }

    # ------------------------------------------------------------ plumbing

    def _read(self, name: str, **params: Any) -> list[Row]:
        return self._graph.read(cypher.query(cypher.TOOLS_FILE, name), params)

    def _run(
        self, body: Callable[[Mapping[str, Any]], Any], args: Mapping[str, Any]
    ) -> ToolResult:
        started = time.perf_counter()
        meta = ToolMeta()
        try:
            if not isinstance(args, Mapping):
                raise ToolInputError("tool input must be a JSON object")
            result = body(args)
        except (ToolInputError, NoJoinPathError, Neo4jError) as exc:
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
        focus = _focus(args)
        text = f"{question} {' '.join(focus)}"
        terms = self._read("context_terms")
        # Rule 1: lane A's shared matcher picks the concepts, sorted by name.
        names = list(match_concepts(concept_terms_of(terms), question, role, focus))
        # Rule 6: every result lists the platforms and the organization.
        result: dict[str, Any] = {
            "platforms": list(map(platform_entry, self._read("context_platforms"))),
            "organization": {
                "teams": [keyed(t, "teams") for t in self._read("context_teams")],
                "roles": [keyed(r, "roles") for r in self._read("context_roles")],
            },
        }
        if not names:
            # A policy that restricts no table holds for every question.
            empty = ("concepts", "data_products", "tables", "prior_decisions")
            result |= {key: [] for key in (*empty, "certified_queries")}
            result["policies"] = context_policies(self._read("policy_rules"), [], role)
            return result | {"knowledge_keys": knowledge_keys(result)}
        rank = {name: i for i, name in enumerate(names)}
        concepts = sorted(
            map(concept_entry, self._read("context_concepts", names=names)),
            key=lambda c: rank[c["name"]],
        )
        products = [
            keyed(p, "data_products", "id")
            for p in self._read("context_products", names=names)
        ]
        table_names = sorted(
            {m["table"] for c in concepts for m in c["maps_to"]}
            | {t for p in products for t in p["tables"]}
        )
        tables = [
            context_table(row)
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
        certified = self._read("context_certified", tables=[t["table"] for t in tables])
        result |= {
            "concepts": concepts,
            "data_products": products,
            "tables": tables,
            "policies": context_policies(self._read("policy_rules"), tables, role),
            "prior_decisions": prior_decisions(
                text, prefixes, artifacts, self._read("context_decisions")
            ),
            "certified_queries": [keyed(q, "certified_queries") for q in certified],
        }
        return result | {"knowledge_keys": knowledge_keys(result)}

    def table_descriptions(self) -> dict[str, str | None]:
        """Each table's text for arm N's list_tables and describe_table.

        The rule is described(): the curated description, else the warehouse comment.
        """
        return {
            row["table"]: described(row)["description"]
            for row in self._read("table_descriptions")
        }

    # ------------------------------------------------------------ get_reference

    def get_reference(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._reference, args)

    def _reference(self, args: Mapping[str, Any]) -> Truncatable | dict[str, Any]:
        set_name = _text(args, "set_name")
        assert set_name is not None
        key = args.get("key")
        key = None if key is None or key == "" else str(key)
        sets = {r["name"]: r for r in self._read("reference_sets")}
        if set_name not in sets:
            known = ", ".join(sorted(sets))
            raise ToolInputError(
                f"unknown reference set {set_name}; known sets: {known}"
            )
        found = sets[set_name]
        if found["kind"] == "warehouse":
            # The graph holds no warehouse rows: the agent queries the table.
            return {
                "source": found["source"],
                "key": found["key"],
                "fields": dict(zip(found["fields"], found["columns"], strict=True)),
                "join": found["join"],
            }
        # One row past the limit tells whether the result was cut.
        rows = [
            json.loads(r["data"])
            for r in self._read(
                "reference_imported", setName=set_name, key=key, limit=ROW_LIMIT + 1
            )
        ]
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

    # ------------------------------------------------------------ join_path

    def join_path(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._join_path, args)

    def _join_path(self, args: Mapping[str, Any]) -> dict[str, Any]:
        # Contract 3.2: an empty name matches nothing, like a name of spaces.
        start, end = ("" if args.get(k) == "" else _text(args, k) for k in ENDS)
        assert start is not None and end is not None
        paths, chained = choose_paths(start, end, self._read("join_paths"))
        return {"from": start, "to": end, "chained": chained, "paths": paths}

    # ------------------------------------------------------------ describe_object

    def describe_object(self, args: Mapping[str, Any]) -> ToolResult:
        return self._run(self._describe_object, args)

    def _describe_object(self, args: Mapping[str, Any]) -> dict[str, Any]:
        obj = _text(args, "object")
        assert obj is not None
        if not (obj := obj.strip(INPUT_WHITESPACE)):
            raise ToolInputError("missing required input 'object'")
        rows = self._read("describe_object", objectName=obj, ratified=RATIFIED)
        if not rows:
            return object_description(obj, None)
        row = rows[0]
        if TYPES[row["rank"]] == "CERTIFIED_QUERY":
            return object_description(obj, row, schema_inputs(row["name"]))
        # Contract 3.1: the shared tags and constraints of the exact knowledge
        # name the case-free lookup found.
        return object_description(obj, row, facts=self._tags_of(row["name"]))

    # ------------------------------------------------------------ certified queries

    def trace_supply_exposure(
        self, args: Mapping[str, Any], ctx: Context
    ) -> ToolResult:
        return self._certified("trace_supply_exposure", args, ctx)

    def shortest_bom_path(self, args: Mapping[str, Any], ctx: Context) -> ToolResult:
        return self._certified("shortest_bom_path", args, ctx)

    def _certified_node(self, name: str) -> Row:
        rows = self._read("certified_query", queryName=name)
        if not rows:
            raise ToolInputError(f"no certified query named {name}")
        return rows[0]

    def _certified(
        self, name: str, args: Mapping[str, Any], ctx: Context
    ) -> ToolResult:
        """Run the query's node text on the warehouse with the inputs as named
        parameters. Physical names are mapped in the text, whose ``:name``
        markers stay. The graph holds no supply rows, so there is no graph walk."""

        def statement() -> Statement:
            inputs = schema_inputs(name)
            parameters = _parameters(args, inputs)
            node = self._certified_node(name)
            if set(node["inputs"]) != {i.name for i in inputs}:
                raise ToolInputError(f"{name}: its inputs differ from its schema")
            sql = ResourceNames.from_env().physical(node["text"])
            return {"certified_query": name}, sql, parameters

        return self._on_warehouse(name, statement, ctx)

    # ------------------------------------------------------------ query_metric

    def query_metric(self, args: Mapping[str, Any], ctx: Context) -> ToolResult:
        """Contract P3: one ratified metric over its shared spec, grouped by
        the asked dimensions. The SQL is built in ``tool_metric``. It runs as
        the run's principal; ``role`` must be a known role and is otherwise
        unused (revision 3.3 [seq S1])."""

        def statement() -> Statement:
            if not isinstance(args, Mapping):
                raise ToolInputError("tool input must be a JSON object")
            given = metric_args(args)
            self._role(given.role)
            specs = self._read(
                "metric_spec", metricName=given.metric, ratified=RATIFIED
            )
            if not specs:
                raise ToolInputError(f"{given.metric} is not a ratified metric")
            sql, parameters = metric_sql(specs[0], given)
            return (
                {"metric": given.metric},
                ResourceNames.from_env().render(sql),
                parameters,
            )

        return self._on_warehouse("query_metric", statement, ctx)

    def _on_warehouse(
        self, name: str, statement: Callable[[], Statement], ctx: Context
    ) -> ToolResult:
        """Run the statement ``statement`` builds as the caller's principal and
        return its rows after the result's leading keys."""
        started = time.perf_counter()
        meta = ToolMeta(platform=Platform.DATABRICKS)
        if self._warehouse is None:
            error = f"{name}: no warehouse runner is configured"
            return ToolResult(result=None, meta=meta, error=error)
        errors: tuple[type[Exception], ...] = (
            ToolInputError,
            MetricInputError,
            Neo4jError,
            *self._warehouse.error_types,
        )
        try:
            head, sql, parameters = statement()
            out = self._warehouse.run(sql, parameters, ctx, meta)
        except errors as exc:
            meta.latency_s = round(time.perf_counter() - started, 4)
            return ToolResult(result=None, meta=meta, error=str(exc))
        meta.latency_s = round(time.perf_counter() - started, 4)
        result = head | {
            "sql": sql,
            "columns": out.columns,
            "rows": [dict(zip(out.columns, r, strict=True)) for r in out.rows],
            "row_count": len(out.rows),
            "truncated": out.truncated,
        }
        return ToolResult(result=result, meta=meta)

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
    "NO_JOIN_PATH",
    "NeoTools",
    "Tool",
    "Warehouse",
    "WarehouseTool",
    "context_policies",
    "evaluate_policies",
    "normalize_table_name",
    "purpose_categories",
]
