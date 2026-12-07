"""Arm D tools: ``uc_describe``, ``uc_get_context``, ``uc_join_path`` and one
tool per UC function.

Each handler takes the C3 tool input and a tool context, runs a ``SELECT`` on
the Databricks SQL backend as the context's principal, and returns a C3
``ToolResult``. ``uc_describe`` of a foreign catalog object runs a second
``SELECT`` for the layer's table docs. ``uc_get_context`` (contract P1) reads D's
ref and memory tables in one ``SELECT`` and shapes them as N's ``get_context``.
``uc_join_path`` (contract P4) reads the approved join paths from the compiled
``join_paths`` function and applies the join path rule in Python.
``uc_query_metric`` (contract P3) runs ``MEASURE()`` over a ratified metric's
view, grouped and filtered by the dimensions lane A's shared spec declares.
A UC function tool takes the input of the arm N tool of the same name, or its own
arm D schema when there is none, and returns the function's result rows. The two
certified query tools (P5 and P6) pass their inputs as native named parameters,
never in the SQL text.

The harness owns the SQL backend. This module sees it only through the
``SqlExecutor`` protocol, so it does not import the harness. The harness calls
``configure`` with its Databricks backend and its SQL error type, and names
``tool_handler`` in ``eval/config/arms.yaml``.
"""

from __future__ import annotations

import functools
import json
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from itertools import pairwise, permutations, product
from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pharma_semantic.databricks.common import (
    JOIN_PATHS_FUNCTION,
    MEMORY_SCHEMA,
    METRICS_SCHEMA,
    REF_SCHEMA,
    TABLE_DOCS_FUNCTION,
    TOOLS_SCHEMA,
    ident,
    sql_str,
    uc_table,
)
from pharma_semantic.shared.certified import (
    CertifiedQuery,
    CertifiedQueryError,
    load_certified,
)
from pharma_semantic.shared.concept_match import ConceptTerms, match_concepts
from pharma_semantic.shared.context_shape import (
    concept_entry,
    context_policies,
    context_table,
    keyed,
    knowledge_keys,
    platform_entry,
    prior_decisions,
)
from pharma_semantic.shared.knowledge import (
    load_knowledge,
    role_names,
    unknown_role_error,
)
from pharma_semantic.shared.knowledge_schema import RATIFIED
from pharma_semantic.shared.metric_specs import load_metric_specs
from pharma_semantic.shared.tags_constraints import (
    TagsAndConstraints,
    _knowledge_tables,
    tags_and_constraints,
)
from pharma_semantic.shared.tool_contract import (
    ARM_D_FIXED_TOOL_SCHEMAS,
    ARM_N_TOOL_SCHEMAS,
    INPUT_WHITESPACE,
    ROW_LIMIT,
    TIMEOUT_S,
    Platform,
    StatementStamp,
    ToolMeta,
    ToolResult,
)
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames


class QueryRows(Protocol):
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class SqlExecutor(Protocol):
    """The shape of the harness ``SqlBackend`` for Databricks. ``parameters``
    holds the values of the statement's ``:<name>`` markers, which run as
    native named parameters."""

    def execute(
        self,
        sql: str,
        principal: Any,
        max_rows: int,
        timeout_s: int,
        *,
        parameters: Mapping[str, object] | None = None,
    ) -> QueryRows: ...


class _Principal(Protocol):
    @property
    def name(self) -> str: ...


class Context(Protocol):
    """The part of the harness ``ToolContext`` these tools read."""

    @property
    def principal(self) -> _Principal: ...


Handler = Callable[[dict[str, Any], Context], ToolResult]


class ToolInputError(ValueError):
    """The tool input does not match the tool's input shape."""


@dataclass(frozen=True)
class Param:
    name: str
    json_type: str
    required: bool


@dataclass(frozen=True)
class MirroredTool:
    tool: str
    function: str
    params: tuple[Param, ...]
    certified: bool = False
    """Whether the function runs the certified query of the same name."""

    @property
    def fq_function(self) -> str:
        return f"{TOOLS_SCHEMA}.{self.function}"


def _params(schema: dict[str, Any]) -> tuple[Param, ...]:
    """The input fields of a C3 tool schema, in schema order."""
    required = set(schema["required"])
    return tuple(
        Param(name, prop["type"], name in required)
        for name, prop in schema["properties"].items()
    )


def _uc_tool(function: str, *, certified: bool = False) -> MirroredTool:
    """The ``uc_<function>`` tool. Its input fields are those of the arm N tool
    named ``function``, or of its own arm D schema when arm N has no such tool."""
    tool = f"uc_{function}"
    schema = ARM_N_TOOL_SCHEMAS.get(function) or ARM_D_FIXED_TOOL_SCHEMAS[tool]
    return MirroredTool(tool, function, _params(schema.input_schema), certified)


MIRRORED: tuple[MirroredTool, ...] = (
    _uc_tool("trace_supply_exposure", certified=True),
    _uc_tool("shortest_bom_path", certified=True),
    _uc_tool("get_reference"),
    _uc_tool("check_policy"),
)
"""Tool names follow ``eval/config/arms.yaml``. The first two run the certified
queries."""

UC_DESCRIBE = "uc_describe"
_UC_DESCRIBE_PARAMS = _params(ARM_D_FIXED_TOOL_SCHEMAS[UC_DESCRIBE].input_schema)
UC_GET_CONTEXT = "uc_get_context"
_UC_GET_CONTEXT_PARAMS = (
    Param("question", "string", True),
    Param("role", "string", True),
    Param("focus", "array", False),
)
"""Contract P1 inputs, N's ``get_context`` inputs. The handler checks them, as
tool_contract.py still holds the old schema (dbx-layer-9)."""
TOOL_NAMES = (UC_DESCRIBE, *(t.tool for t in MIRRORED), UC_GET_CONTEXT)
UC_JOIN_PATH = "uc_join_path"
_UC_JOIN_PATH_PARAMS = (Param("from", "string", True), Param("to", "string", True))
"""Contract P4 inputs. Lane E puts the schema in tool_contract.py and arms.yaml,
then the tool joins ``TOOL_NAMES`` and ``handlers``."""
UC_QUERY_METRIC = "uc_query_metric"
"""Contract P3. It joins ``TOOL_NAMES`` and ``handlers`` as ``uc_join_path`` does."""

_NAME_PART = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

FOREIGN_CATALOGS = frozenset({DEFAULT_NAMES.foreign_catalog})
"""UC catalogs that Databricks reads through a read-only foreign catalog. Their
tables hold no UC comments, so ``uc_describe`` reads their table docs. These are
the catalogs of the ``federated_namespace`` values in platforms.yaml."""


def _check_input(tool_input: dict[str, Any], params: Sequence[Param]) -> None:
    known = {p.name for p in params}
    if extra := sorted(set(tool_input) - known):
        raise ToolInputError(f"unknown input fields: {', '.join(extra)}")
    for p in params:
        value = tool_input.get(p.name)
        if value is None:
            if p.required:
                raise ToolInputError(f"{p.name} is required")
            continue
        if p.json_type == "string" and not isinstance(value, str):
            raise ToolInputError(f"{p.name} must be a string")
        if p.json_type == "array" and not (
            isinstance(value, list) and all(isinstance(v, str) for v in value)
        ):
            raise ToolInputError(f"{p.name} must be a list of strings")


def literal(value: Any) -> str:
    """A SQL literal for a validated tool input value."""
    match value:
        case None:
            return "NULL"
        case str():
            return sql_str(value)
        case list():
            if not value:
                return "CAST(ARRAY() AS ARRAY<STRING>)"
            return f"ARRAY({', '.join(sql_str(v) for v in value)})"
    raise ToolInputError(f"unsupported input value {value!r}")


def function_sql(tool: MirroredTool, tool_input: dict[str, Any]) -> str:
    args = ", ".join(literal(tool_input.get(p.name)) for p in tool.params)
    function = ResourceNames.from_env().physical(tool.fq_function)
    return f"SELECT * FROM {function}({args})"


@functools.cache
def certified_queries() -> dict[str, CertifiedQuery]:
    """The certified queries by name, parsed once per process."""
    return {q.name: q for q in load_certified()}


def certified_query(name: str) -> CertifiedQuery:
    """The certified query ``name``. A missing one is a failed read, so it raises."""
    if (query := certified_queries().get(name)) is None:
        raise CertifiedQueryError(f"no certified query named {name}")
    return query


_SQL_TYPES = {"string": "STRING"}
"""The SQL type of each certified query input type in the shared input schema."""


def certified_inputs(
    tool_input: dict[str, Any], params: Sequence[Param]
) -> dict[str, str | None]:
    """Contract revision 3.1, "P5 and P6 inputs": the named parameter value of
    each input, in schema order. An empty string counts as missing. A missing
    required input is an error, and a missing optional one is ``None``."""
    given = {k: None if v == "" else v for k, v in tool_input.items()}
    _check_input(given, params)
    if any(p.json_type not in _SQL_TYPES for p in params):
        raise ToolInputError("a certified query input is not a string")
    return {p.name: given.get(p.name) for p in params}


def certified_call_sql(tool: MirroredTool) -> str:
    """Revision 3.1, "P5 and P6 binding": the call of a certified query's
    function, each input a ``:<name>`` marker cast to its declared type, so a
    ``None`` parameter is a typed NULL and no input is written into the text."""
    args = ", ".join(
        f"CAST(:{p.name} AS {_SQL_TYPES[p.json_type]})" for p in tool.params
    )
    function = ResourceNames.from_env().physical(tool.fq_function)
    return f"SELECT * FROM {function}({args})"


class _MetricModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, strict=True, allow_inf_nan=False
    )


class MetricFilter(_MetricModel):
    """Revision 3.3, "P3 filter ops": one filter on a declared dimension. A
    boolean is not a number here, as in JSON. Lane B round 2 review N1: inf
    and NaN are no value."""

    column: str = Field(min_length=1)
    op: Literal["=", "!=", "<", "<=", ">", ">="]
    value: str | int | float = Field(union_mode="left_to_right")


class MetricInput(_MetricModel):
    """The P3 input object."""

    metric: str = Field(min_length=1)
    role: str = Field(min_length=1)
    dimensions: list[str] | None = None
    filters: list[MetricFilter] | None = None


def metric_input(tool_input: Mapping[str, Any]) -> MetricInput:
    """The validated P3 input, or a ``ToolInputError`` naming each bad field."""
    try:
        return MetricInput.model_validate(tool_input)
    except ValidationError as exc:
        raise ToolInputError(
            "; ".join(
                f"input {'.'.join(map(str, e['loc']))!r}: {e['msg']}"
                for e in exc.errors()
            )
        ) from None


_SPEC_DATE = "2000-01-01"
"""The as-of date fills only a spec's source and text, never its name, status or
dimensions, so any valid date gives the dimensions P3 reads."""


@functools.cache
def ratified_dimensions() -> dict[str, tuple[str, ...]]:
    """Each ratified metric's declared dimensions, from lane A's shared specs,
    which D's metric views compile from. Read once per process."""
    specs = load_metric_specs(_SPEC_DATE)
    return {n: s.filter_columns for n, s in specs.items() if s.status == "ratified"}


@functools.cache
def _roles() -> tuple[str, ...]:
    return tuple(role_names(load_knowledge()))


def known_role(requested: str) -> str:
    """Revision 3.3: the org.yaml role ``requested`` names, trimmed and matched
    without case as ``check_policy`` matches it, else the unknown-role error."""
    wanted = requested.strip(INPUT_WHITESPACE).upper()
    for role in _roles():
        if role.upper() == wanted:
            return role
    raise ToolInputError(unknown_role_error(requested, _roles()))


def _quoted(name: str) -> str:
    return f"`{name}`"


def metric_sql(given: MetricInput) -> tuple[str, dict[str, str]]:
    """Contract P3 on D: ``MEASURE()`` over the metric view, with the named
    parameters ``f0``, ``f1`` and so on, one per filter in input order.

    Revision 3.4: names match with case, and each value is STRING text, a
    number's as ``json.dumps`` gives it. Revision 3.3 [seq S2]: the columns are
    the dimensions in the order given, repeats dropped, then the metric.
    """
    if (declared := ratified_dimensions().get(given.metric)) is None:
        raise ToolInputError(f"{given.metric} is not a ratified metric")
    asked = list(dict.fromkeys(given.dimensions or ()))
    filters = given.filters or []
    if bad := [n for n in [*asked, *(f.column for f in filters)] if n not in declared]:
        raise ToolInputError(
            f"{given.metric} does not declare {', '.join(dict.fromkeys(bad))}; "
            f"its dimensions are: {', '.join(declared)}"
        )
    measure = _quoted(given.metric)
    view = ResourceNames.from_env().physical(f"{METRICS_SCHEMA}.{given.metric}")
    select = [*map(_quoted, asked), f"MEASURE({measure}) AS {measure}"]
    lines = ["SELECT " + ", ".join(select), f"FROM {view}"]
    if filters:
        where = [f"{_quoted(f.column)} {f.op} :f{i}" for i, f in enumerate(filters)]
        lines.append("WHERE " + " AND ".join(where))
    if asked:
        lines.append("GROUP BY " + ", ".join(map(_quoted, asked)))
        lines.append("ORDER BY " + ", ".join(map(_quoted, asked)))
    parameters = {
        f"f{i}": f.value if isinstance(f.value, str) else json.dumps(f.value)
        for i, f in enumerate(filters)
    }
    return "\n".join(lines), parameters


def _name_parts(obj: str) -> list[str]:
    parts = obj.strip().split(".")
    if len(parts) != 3 or not all(_NAME_PART.match(p) for p in parts):
        raise ToolInputError("object must be a full name such as catalog.schema.name")
    return parts


def _fact_selects(where: Sequence[str]) -> list[str]:
    """The ``describe_sql`` fact ``SELECT``s."""
    rel, fn = where
    return [
        "SELECT 'object' AS section, table_name AS name, table_type AS data_type, "
        "comment, CAST(NULL AS STRING) AS value, 0 AS ord "
        f"FROM system.information_schema.tables WHERE {rel}",
        "SELECT 'column', column_name, full_data_type, comment, is_nullable, "
        f"ordinal_position FROM system.information_schema.columns WHERE {rel}",
        "SELECT 'definition', table_name, NULL, NULL, view_definition, 0 "
        f"FROM system.information_schema.views WHERE {rel}",
        "SELECT 'function', routine_name, full_data_type, comment, "
        "routine_definition, 0 FROM system.information_schema.routines "
        f"WHERE {fn}",
        "SELECT 'parameter', parameter_name, full_data_type, comment, "
        "parameter_default, ordinal_position "
        f"FROM system.information_schema.parameters WHERE {fn}",
    ]


def describe_sql(obj: str) -> str:
    """One ``SELECT`` that gathers the UC metadata of a table, view or function.

    Each row is one fact: ``(section, name, data_type, comment, value)``.
    """
    cat, sch, name = (sql_str(p.lower()) for p in _name_parts(obj))
    rel = f"table_catalog = {cat} AND table_schema = {sch} AND table_name = {name}"
    fn = (
        f"specific_catalog = {cat} AND specific_schema = {sch} "
        f"AND specific_name = {name}"
    )
    return (
        "SELECT section, name, data_type, comment, value FROM (\n  "
        + "\n  UNION ALL ".join(_fact_selects((rel, fn)))
        + "\n) AS facts ORDER BY section, ord, name"
    )


def is_foreign_object(obj: str) -> bool:
    """Whether the object sits in a foreign catalog."""
    return _name_parts(obj)[0].lower() == ResourceNames.from_env().foreign_catalog


def docs_sql(obj: str) -> str:
    """One ``SELECT`` of the layer's table docs for a foreign catalog object.

    The docs come through a function that reads them with its owner's rights.
    Each row is ``(name, comment)``. A row with a null name is the table
    description.
    """
    full = ".".join(p.lower() for p in _name_parts(obj))
    function = ResourceNames.from_env().physical(TABLE_DOCS_FUNCTION)
    return (
        "SELECT column_name AS name, comment "
        f"FROM {function}({sql_str(full)}) ORDER BY name"
    )


CONTEXT_STORE: dict[str, str] = {
    f"{REF_SCHEMA}.catalog_tables": "table platform description comment "
    "status_listed columns",
    f"{REF_SCHEMA}.table_status": "source_table status replaced_by reason",
    f"{REF_SCHEMA}.policies": "id name effect text source_agreement alternative "
    "purposes applies_to_roles permits_roles tables columns table_status",
    f"{REF_SCHEMA}.certified_queries": "name description inputs text tables",
    f"{REF_SCHEMA}.platforms": "name namespace_prefix schemas description "
    "federated_namespace",
    f"{REF_SCHEMA}.semantic_models": "name instructions metrics",
    f"{REF_SCHEMA}.metric_links": "name measures ratified_by status computed_from "
    "variant_of",
    f"{REF_SCHEMA}.business_rules": "id name owner concepts text",
    f"{REF_SCHEMA}.standards": "key name uri",
    f"{REF_SCHEMA}.concepts": "id name area definition aligned_with maps_to "
    "synonyms id_prefixes",
    f"{REF_SCHEMA}.concept_relationships": "source type target",
    f"{REF_SCHEMA}.data_products": "id name owner status description tables realizes",
    f"{REF_SCHEMA}.reports": "name owner description reads metrics",
    f"{REF_SCHEMA}.teams": "name description",
    f"{REF_SCHEMA}.roles": "role team description",
    f"{REF_SCHEMA}.join_paths": "name from_concept to_concept platforms description "
    "steps transform max_depth",
    f"{MEMORY_SCHEMA}.prior_decisions": "id question answer role when artifacts_used "
    "sql",
}
"""The store tables P1 reads, each with the columns it reads (dbx-layer-7 rule 2)."""

Store = dict[str, list[dict[str, Any]]]
"""Each ``CONTEXT_STORE`` table's rows, by bare table name."""


class ContextStoreError(LookupError):
    """D's store did not return every table P1 reads."""


def context_sql() -> str:
    """One ``SELECT`` with one row per ``CONTEXT_STORE`` table: its name and its
    rows as one JSON array, so the row limit cannot cut a table short."""
    names = ResourceNames.from_env()
    selects = []
    for table, columns in CONTEXT_STORE.items():
        fields = ", ".join(f"{sql_str(c)}, {ident(c)}" for c in columns.split())
        selects.append(
            f"SELECT {sql_str(table.rpartition('.')[2])} AS name, "
            f"to_json(collect_list(named_struct({fields}))) AS body "
            f"FROM {names.physical(table)}"
        )
    return "\nUNION ALL ".join(selects)


def context_store(out: QueryRows) -> Store:
    """The rows of each table from the ``context_sql`` result, each with all its
    columns, null when absent: Spark's ``to_json`` leaves out null fields and
    DuckDB's keeps them (dbx-layer-9 review MUST 2). Struct fields inside a
    column are not filled: they hold no null, and the null-field test drops
    nested nulls too. An empty table has a null body on some engines."""
    bodies = {name: json.loads(body or "[]") for name, body in out.rows}
    tables = {t.rpartition(".")[2]: c.split() for t, c in CONTEXT_STORE.items()}
    if out.truncated:
        raise ContextStoreError("the store result was truncated")
    if missing := sorted(tables.keys() - bodies.keys()):
        raise ContextStoreError(f"the store result has no table {missing}")
    return {
        t: [{c: row.get(c) for c in columns} for row in bodies[t]]
        for t, columns in tables.items()
    }


def _by(rows: list[dict[str, Any]], key: str = "name") -> list[dict[str, Any]]:
    return sorted(rows, key=lambda r: r[key])


def _pick(row: dict[str, Any], keys: str) -> dict[str, Any]:
    return {k: row[k] for k in keys.split()}


def context_terms(s: Store) -> list[ConceptTerms]:
    """The matcher's terms for each concept, sorted by name, as N's
    ``context_terms`` builds them."""
    catalog = {t["table"] for t in s["catalog_tables"]}
    terms = []
    for c in _by(s["concepts"]):
        name = c["name"]
        metrics = [m["name"] for m in _by(s["metric_links"]) if m["measures"] == name]
        tables = sorted(m["table"] for m in c["maps_to"] if m["table"] in catalog)
        products = _by(s["data_products"], "id")
        reports = (r["name"] for r in s["reports"] if set(r["metrics"]) & {*metrics})
        terms.append(
            ConceptTerms(
                name,
                tuple(c["synonyms"] or ()),
                tuple(c["id_prefixes"] or ()),
                tuple(metrics),
                tuple(t.rpartition(".")[2] for t in tables),
                tuple(p["name"] for p in products if name in p["realizes"]),
                tuple(sorted(set(reports))),
            )
        )
    return terms


def _table_states(s: Store) -> dict[str, dict[str, Any]]:
    """Each catalog table's status, knowledge replacement and reason. A table
    without a table status entry is ratified (dbx-layer-9, table status)."""
    knowledge = {uc_table(t["table"]): t["table"] for t in s["catalog_tables"]}
    listed = {r["source_table"]: r for r in s["table_status"]}
    return {
        t: {
            "status": r.get("status") or RATIFIED,
            "replaced_by": knowledge.get(r.get("replaced_by") or ""),
            "reason": r.get("reason"),
        }
        for t in knowledge.values()
        for r in [listed.get(t, {})]
    }


def _metric_rows(s: Store, concept: str) -> list[dict[str, Any]]:
    """The metrics that measure ``concept``, as N's ``context_concepts`` lists them."""
    models = {m["name"]: (sm, m) for sm in s["semantic_models"] for m in sm["metrics"]}
    rows = []
    for link in _by(s["metric_links"]):
        if link["measures"] != concept:
            continue
        model, metric = models[link["name"]]
        reports = (r["name"] for r in s["reports"] if link["name"] in r["metrics"])
        rows.append(
            _pick(link, "name status ratified_by")
            | _pick(metric, "description expression")
            | {"model": model["name"], "instructions": model["instructions"]}
            | {"variant_of": [link["variant_of"]] if link["variant_of"] else []}
            | {"reported_in": sorted(reports)}
        )
    return rows


def concept_rows(s: Store, names: Sequence[str]) -> list[dict[str, Any]]:
    """The named concepts with their rules, metrics, mapped columns, join paths,
    relationships and standard terms (dbx-layer-7 rules 1 and 4)."""
    catalog = {t["table"]: t["columns"] for t in s["catalog_tables"]}
    standards = {x["key"]: x for x in s["standards"]}
    rows = []
    for c in (c for c in s["concepts"] if c["name"] in names):
        name = c["name"]
        maps = (m for m in _by(c["maps_to"], "table") if m["table"] in catalog)
        aligned = sorted((k, t) for k, t in c["aligned_with"])
        rows.append(
            _pick(c, "id name area definition")
            | {"synonyms": c["synonyms"] or [], "id_prefixes": c["id_prefixes"] or []}
            | {"metrics": _metric_rows(s, name)}
            | {
                "business_rules": [
                    _pick(r, "id name owner text")
                    for r in _by(s["business_rules"], "id")
                    if name in r["concepts"]
                ],
                "maps_to": [
                    {"table": t, "columns": [x for x in catalog[t] if x in cols]}
                    for t, cols in ((m["table"], m["columns"]) for m in maps)
                ],
                "join_paths": [
                    _pick(j, "name description transform steps platforms max_depth")
                    for j in _by(s["join_paths"])
                    if name in (j["from_concept"], j["to_concept"])
                ],
                "relationships": [
                    [r["source"], r["type"], r["target"]]
                    for r in s["concept_relationships"]
                    if name in (r["source"], r["target"])
                ],
                "aligned_with": [
                    {"standard": k, **_pick(standards[k], "name uri"), "term": t}
                    for k, t in aligned
                ],
            }
        )
    return rows


def product_rows(s: Store, names: Sequence[str]) -> list[dict[str, Any]]:
    """The data products that realize a named concept, with the reports that
    read their tables."""
    rows = []
    for p in _by(s["data_products"]):
        if not set(p["realizes"]) & {*names}:
            continue
        reports = _by([r for r in s["reports"] if set(r["reads"]) & set(p["tables"])])
        rows.append(
            _pick(p, "id name owner status description")
            | {"realizes": sorted(p["realizes"]), "tables": sorted(p["tables"])}
            | {"reports": [_pick(r, "name owner description") for r in reports]}
        )
    return rows


def table_rows(s: Store, names: Sequence[str]) -> list[dict[str, Any]]:
    """The named tables and the tables they replace. A ratified table lists each
    column a ratified metric is computed from or a policy restricts."""
    catalog = {t["table"]: t for t in s["catalog_tables"]}
    states = _table_states(s)
    found = {t for t in names if t in catalog}
    found |= {t for t, st in states.items() if st["replaced_by"] in found}
    metrics = [m for m in _by(s["metric_links"]) if m["status"] == RATIFIED]
    policies = _by(s["policies"], "id")
    rows = []
    for fq in sorted(found):
        t, state = catalog[fq], states[fq]
        columns = []
        for col in t["columns"] if state["status"] == RATIFIED else ():
            full = f"{fq}.{col}"
            used = [m["name"] for m in metrics if full in (m["computed_from"] or ())]
            limits = [
                {"id": p["id"], "effect": p["effect"]}
                for p in policies
                if full in (p["columns"] or ())
            ]
            if used or limits:
                columns.append({"column": col, "metrics": used, "policies": limits})
        row = _pick(t, "table platform description comment status_listed")
        rows.append(row | state | {"columns": columns})
    return rows


def policy_rows(s: Store) -> list[dict[str, Any]]:
    """Each policy as N's ``policy_rules`` returns it, sorted by id."""
    states = sorted(_table_states(s).items())
    rows = []
    for p in _by(s["policies"], "id"):
        named = p["table_status"] or []
        columns = (c.rpartition(".") for c in sorted(p["columns"] or ()))
        rows.append(
            _pick(p, "name effect text source_agreement alternative purposes")
            | {
                "policy": p["id"],
                "table_status": named,
                "tables": sorted(p["tables"] or ()),
                "columns": [{"table": t, "column": c} for t, _, c in columns],
                "status_tables": [
                    {"table": t, "status": st["status"]}
                    for t, st in states
                    if st["status"] in named
                ],
                "applies_to": sorted(p["applies_to_roles"] or ()),
                "permits": sorted(p["permits_roles"] or ()),
            }
        )
    return rows


def decision_rows(s: Store) -> list[dict[str, Any]]:
    """Every prior decision with the artifacts and SQL it used, sorted by id."""
    return [
        _pick(d, "id question answer role when")
        | {"used": d["artifacts_used"] or [], "sql": d["sql"] or []}
        for d in _by(s["prior_decisions"], "id")
    ]


def platform_rows(s: Store) -> list[dict[str, Any]]:
    """Each described platform with its schemas' and federated namespace's names."""
    rows = []
    for p in _by(s["platforms"]):
        if p["description"] is None:
            continue
        names = [f"{p['namespace_prefix']}.{x}" for x in p["schemas"]]
        federated = [p["federated_namespace"]] if p["federated_namespace"] else []
        physical = {"physical_names": names + federated}
        rows.append({"name": p["name"], "description": p["description"]} | physical)
    return rows


def get_context(s: Store, question: str, role: str, focus: list[str]) -> dict[str, Any]:
    """P1 over the store rows, shaped by the shared helpers as N shapes it."""
    terms = context_terms(s)
    names = list(match_concepts(terms, question, role, focus))
    roles = [
        {"name": r["role"], "team": r["team"], "description": r["description"]}
        for r in _by(s["roles"], "role")
    ]
    result: dict[str, Any] = {
        "platforms": list(map(platform_entry, platform_rows(s))),
        "organization": {
            "teams": [keyed(t, "teams") for t in _by(s["teams"])],
            "roles": [keyed(r, "roles") for r in roles],
        },
    }
    if not names:
        empty = ("concepts", "data_products", "tables", "prior_decisions")
        result |= {key: [] for key in (*empty, "certified_queries")}
        result["policies"] = context_policies(policy_rows(s), [], role)
        return result | {"knowledge_keys": knowledge_keys(result)}
    concepts = list(map(concept_entry, concept_rows(s, names)))
    concepts.sort(key=lambda c: names.index(c["name"]))
    products = [keyed(p, "data_products", "id") for p in product_rows(s, names)]
    table_names = sorted(
        {m["table"] for c in concepts for m in c["maps_to"]}
        | {t for p in products for t in p["tables"]}
    )
    tables = [context_table(row) for row in table_rows(s, table_names)]
    prefixes = {p for t in terms for p in t.id_prefixes}
    artifacts = (
        set(names)
        | {t["table"] for t in tables}
        | {p["name"] for p in products}
        | {m["name"] for c in concepts for m in c["metrics"]}
    )
    found = {t["table"] for t in tables}
    certified = [
        _pick(q, "name description inputs text")
        for q in _by(s["certified_queries"])
        if found & set(q["tables"])
    ]
    text = f"{question} {' '.join(focus)}"
    result |= {
        "concepts": concepts,
        "data_products": products,
        "tables": tables,
        "policies": context_policies(policy_rows(s), tables, role),
        "prior_decisions": prior_decisions(text, prefixes, artifacts, decision_rows(s)),
        "certified_queries": [keyed(q, "certified_queries") for q in certified],
    }
    return result | {"knowledge_keys": knowledge_keys(result)}


def describe_result(
    obj: str,
    columns: list[str],
    rows: list[list[Any]],
    doc_columns: Sequence[str] = (),
    doc_rows: Sequence[Sequence[Any]] = (),
) -> dict[str, Any]:
    """Fold the fact rows of ``describe_sql`` and the doc rows of ``docs_sql``
    into one description.

    A table or column with no UC comment takes its text from the doc rows, so a
    foreign catalog table reads like a commented managed table. The object is
    found when either statement returned a row.
    """
    facts = [dict(zip(columns, row, strict=True)) for row in rows]
    doc_facts = [dict(zip(doc_columns, row, strict=True)) for row in doc_rows]
    docs = {
        None if f["name"] is None else str(f["name"]).lower(): f["comment"]
        for f in doc_facts
    }
    out: dict[str, Any] = {
        "object": obj,
        "type": None,
        "comment": None,
        "tags": {},
        "columns": [],
        "constraints": [],
        "definition": None,
        "parameters": [],
    }
    by_column: dict[str, dict[str, Any]] = {}
    for f in facts:
        match f["section"]:
            case "object":
                out["type"] = f["data_type"]
                out["comment"] = f["comment"]
            case "function":
                out["type"] = "FUNCTION"
                out["comment"] = f["comment"]
                out["returns"] = f["data_type"]
                out["definition"] = f["value"]
            case "column":
                col = {
                    "name": f["name"],
                    "type": f["data_type"],
                    "nullable": f["value"],
                    "comment": f["comment"],
                    "tags": {},
                }
                by_column[f["name"]] = col
                out["columns"].append(col)
            case "table_tag":
                out["tags"][f["name"]] = f["value"]
            case "column_tag":
                column, _, tag = str(f["name"]).partition(".")
                if column in by_column:
                    by_column[column]["tags"][tag] = f["value"]
            case "constraint":
                out["constraints"].append({"name": f["name"], "type": f["data_type"]})
            case "definition":
                out["definition"] = f["value"]
            case "parameter":
                out["parameters"].append(
                    {
                        "name": f["name"],
                        "type": f["data_type"],
                        "default": f["value"],
                        "comment": f["comment"],
                    }
                )
    out["found"] = bool(facts) or bool(doc_facts)
    if out["found"] and out["type"] != "FUNCTION":
        if not out["comment"]:
            out["comment"] = docs.get(None) or out["comment"]
        for col in out["columns"]:
            if not col["comment"]:
                col["comment"] = docs.get(str(col["name"]).lower()) or col["comment"]
    return out


NO_TAGS = TagsAndConstraints((), (), (), ())
"""The P2 tags and constraints of a UC object that is no knowledge table or
metric, such as a certified query's function."""


@functools.cache
def _knowledge_objects() -> dict[str, tuple[str, str]]:
    """P2's case-free lookup: each knowledge table's and metric's UC name in
    lower case, to that UC name and the exact knowledge name. Two names that
    differ only in case raise, so neither hides the other (dbx-layer-4 review
    NIT 2)."""
    kb = load_knowledge()
    named = [(uc_table(t), t) for t in _knowledge_tables(kb)]
    named += [(f"{METRICS_SCHEMA}.{m}", m) for m in kb.metrics()]
    out: dict[str, tuple[str, str]] = {}
    for uc, name in named:
        if (seen := out.setdefault(uc.lower(), (uc, name))) != (uc, name):
            raise ValueError(f"knowledge names differ only in case: {seen[1]}, {name}")
    return out


def with_shared_tags(obj: str, out: dict[str, Any]) -> dict[str, Any]:
    """P2's ``object``, tags and constraints from ``tags_and_constraints``.

    Contract revision 3.1, "P2 tags and constraints", in N's shape: tags as
    ``{key: value}`` on the object and each column, then the primary key, if
    any, and each foreign key. ``object`` and each ``references`` are D's UC
    names through ``uc_table``, in the run's catalogs (steps.md "Lane C round 4
    review"). Any other UC object gets no tags and no constraints.
    """
    names = ResourceNames.from_env()
    given = names.logical(".".join(_name_parts(obj)).lower())
    uc, known = _knowledge_objects().get(given, (obj, None))
    facts = NO_TAGS if known is None else tags_and_constraints(load_knowledge(), known)
    column_tags: dict[str, dict[str, str]] = {}
    for t in facts.column_tags:
        column_tags.setdefault(t.column.lower(), {})[t.key] = t.value
    primary = {"type": "PRIMARY KEY", "columns": [*facts.primary_key]}
    keys = [primary | {"references": None}] if facts.primary_key else []
    keys += [
        {
            "type": "FOREIGN KEY",
            "columns": [f.column],
            "references": names.physical(uc_table(f.references)),
        }
        for f in facts.foreign_keys
    ]
    columns = [
        {**c, "tags": column_tags.get(str(c["name"]).lower(), {})}
        for c in out["columns"]
    ]
    return out | {
        "object": obj if known is None else names.physical(uc),
        "tags": {t.key: t.value for t in facts.tags},
        "columns": columns,
        "constraints": keys,
    }


class NoJoinPathError(LookupError):
    """No approved join path links the two ends (contract P4, step 3)."""


@dataclass(frozen=True)
class ApprovedPath:
    """One approved join path as the compiled ``join_paths`` function serves it.
    Its fields are the keys of a P4 path in contract revision 3."""

    name: str
    from_concept: str
    to_concept: str
    description: str
    steps: tuple[str, ...]
    transform: str | None
    max_depth: int | None

    @property
    def tables(self) -> frozenset[str]:
        """The tables its steps read, case folded."""
        return frozenset(s.rpartition(".")[0].casefold() for s in self.steps)

    def ends(self, name: str) -> frozenset[str]:
        """The ends ``name`` matches. A concept matches its own end. A table one
        of the steps reads matches both ends. Both compare case folded."""
        folded = name.casefold()
        if "." in name:
            return frozenset({"from", "to"} if folded in self.tables else ())
        ends = (("from", self.from_concept), ("to", self.to_concept))
        return frozenset(end for end, c in ends if c.casefold() == folded)


MAX_CHAIN = 3


def choose_paths(
    paths: Sequence[ApprovedPath], start: str, end: str
) -> tuple[bool, list[ApprovedPath]]:
    """Contract P4: every direct path sorted by name, else the shortest chain of
    up to three paths with the smallest tuple of names, else an error. The flag
    says whether the paths form a chain. Revision 3.1: ``start`` equal to ``end``
    after case folding is an error, a chain never uses a path twice, and names
    sort by code point. Revision 3.2: both are stripped of surrounding spaces,
    and one that is empty after stripping is an error."""
    start, end = start.strip(), end.strip()
    if not start or not end or start.casefold() == end.casefold():
        raise NoJoinPathError("no approved join path")
    direct = [
        p
        for p in paths
        if {("from", "to"), ("to", "from")} & set(product(p.ends(start), p.ends(end)))
    ]
    if direct:
        return False, sorted(direct, key=lambda p: p.name)
    for size in range(2, MAX_CHAIN + 1):
        chains = [
            chain
            for chain in permutations(paths, size)
            if chain[0].ends(start)
            and chain[-1].ends(end)
            and all(a.tables & b.tables for a, b in pairwise(chain))
        ]
        if chains:
            return True, list(min(chains, key=lambda c: tuple(p.name for p in c)))
    raise NoJoinPathError("no approved join path")


def join_paths_sql() -> str:
    """The fixed read of every approved join path step, ordered by path and
    ordinal. No tool input reaches it."""
    function = ResourceNames.from_env().physical(JOIN_PATHS_FUNCTION)
    return (
        "SELECT path, from_concept, to_concept, description, transform, max_depth, "
        f"ordinal, step FROM {function}() ORDER BY path, ordinal"
    )


def approved_paths(rows: Sequence[Sequence[Any]]) -> list[ApprovedPath]:
    """Group ``join_paths_sql`` rows, ordered by path and ordinal, into paths."""
    out: list[ApprovedPath] = []
    for path, start, end, description, transform, depth, _, step in rows:
        if out and out[-1].name == path:
            out[-1] = replace(out[-1], steps=(*out[-1].steps, step))
        else:
            out.append(
                ApprovedPath(path, start, end, description, (step,), transform, depth)
            )
    return out


@dataclass
class DatabricksTools:
    """The arm D handlers over one Databricks SQL executor."""

    executor: SqlExecutor
    error_types: tuple[type[Exception], ...] = ()
    """Exception types the executor raises for a failed statement."""

    def _execute(
        self,
        sql: str,
        ctx: Context,
        meta: ToolMeta,
        parameters: Mapping[str, object] | None = None,
    ) -> QueryRows:
        """Run one statement and stamp it in ``meta``. A failed statement is
        stamped, then its error is raised again. ``parameters`` go to the
        executor only when given, so a statement without markers runs as
        before."""
        stamp = StatementStamp(Platform.DATABRICKS, sql, ctx.principal.name)
        args = (sql, ctx.principal, ROW_LIMIT, TIMEOUT_S)
        try:
            if parameters is None:
                out = self.executor.execute(*args)
            else:
                out = self.executor.execute(*args, parameters=parameters)
        except self.error_types as exc:
            meta.sql.append(stamp.failed(str(exc)))
            raise
        meta.rows_returned = (meta.rows_returned or 0) + len(out.rows)
        meta.truncated = meta.truncated or out.truncated
        meta.sql.append(stamp.ok(len(out.rows)))
        return out

    def _run(
        self,
        sql: str,
        ctx: Context,
        shape: Callable[[list[str], list[list[Any]], bool], Any],
        parameters: Mapping[str, object] | None = None,
    ) -> ToolResult:
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            out = self._execute(sql, ctx, meta, parameters)
        except self.error_types as exc:
            return ToolResult(result=None, meta=meta, error=str(exc))
        return ToolResult(result=shape(out.columns, out.rows, out.truncated), meta=meta)

    def mirrored(self, tool: MirroredTool) -> Handler:
        """A certified query returns contract P5 and P6's shape, naming the query
        and giving its certified text, and runs with its inputs as named
        parameters. Any other mirrored tool names its function. A certified
        tool whose query is missing raises here, when the handler is built, so
        ``configure`` fails before any paid turn [lane B recheck R2]."""
        query = certified_query(tool.function) if tool.certified else None

        def handler(tool_input: dict[str, Any], ctx: Context) -> ToolResult:
            parameters: dict[str, str | None] | None = None
            try:
                if query is None:
                    _check_input(tool_input, tool.params)
                    sql = function_sql(tool, tool_input)
                else:
                    parameters = certified_inputs(tool_input, tool.params)
                    sql = certified_call_sql(tool)
            except ToolInputError as exc:
                return ToolResult(
                    result=None,
                    meta=ToolMeta(platform=Platform.DATABRICKS),
                    error=str(exc),
                )

            def shape(
                columns: list[str], rows: list[list[Any]], truncated: bool
            ) -> Any:
                head = (
                    {"function": tool.fq_function}
                    if query is None
                    else {
                        "certified_query": query.name,
                        "sql": ResourceNames.from_env().physical(query.text),
                    }
                )
                return {
                    **head,
                    "columns": columns,
                    "rows": [dict(zip(columns, r, strict=True)) for r in rows],
                    "row_count": len(rows),
                    "truncated": truncated,
                }

            return self._run(sql, ctx, shape, parameters)

        return handler

    def uc_describe(self, tool_input: dict[str, Any], ctx: Context) -> ToolResult:
        """Describe a table, view or function from the UC information schema.

        A foreign catalog object holds no UC comments, so a second statement
        reads its table docs. When that statement fails, for example because
        the docs function is missing, the result keeps the UC facts and says
        in ``docs_unavailable`` why the docs are missing.
        """
        try:
            _check_input(tool_input, _UC_DESCRIBE_PARAMS)
            obj = str(tool_input["object"]).strip()
            sql = describe_sql(obj)
        except ToolInputError as exc:
            return ToolResult(
                result=None, meta=ToolMeta(platform=Platform.DATABRICKS), error=str(exc)
            )
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            facts = self._execute(sql, ctx, meta)
        except self.error_types as exc:
            return ToolResult(result=None, meta=meta, error=str(exc))
        doc_columns, doc_rows, unavailable = self._docs(obj, ctx, meta)
        out = describe_result(obj, facts.columns, facts.rows, doc_columns, doc_rows)
        if out["found"]:
            out = with_shared_tags(obj, out)
        return ToolResult({**out, "truncated": meta.truncated, **unavailable}, meta)

    def _docs(
        self, obj: str, ctx: Context, meta: ToolMeta
    ) -> tuple[list[str], list[list[Any]], dict[str, str]]:
        """The table docs of a foreign catalog object, or why they are missing."""
        if not is_foreign_object(obj):
            return [], [], {}
        try:
            docs = self._execute(docs_sql(obj), ctx, meta)
        except self.error_types as exc:
            return [], [], {"docs_unavailable": str(exc)}
        return docs.columns, docs.rows, {}

    def uc_get_context(self, tool_input: dict[str, Any], ctx: Context) -> ToolResult:
        """Contract P1 from D's store in one statement, in N's ``get_context``
        shape (dbx-layer-7 rules 1 to 7, dbx-layer-9)."""
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            _check_input(tool_input, _UC_GET_CONTEXT_PARAMS)
            for name in ("question", "role"):
                if not tool_input[name]:
                    raise ToolInputError(f"{name} is required")
            store = context_store(self._execute(context_sql(), ctx, meta))
        except (ToolInputError, ContextStoreError) + self.error_types as exc:  # noqa: RUF005 - mypy rejects the unpack
            return ToolResult(result=None, meta=meta, error=str(exc))
        question, role = tool_input["question"], tool_input["role"]
        focus: list[str] = tool_input.get("focus") or []
        return ToolResult(result=get_context(store, question, role, focus), meta=meta)

    def uc_query_metric(self, tool_input: dict[str, Any], ctx: Context) -> ToolResult:
        """Contract P3 as the run's principal [revision 3.3, seq S1]: the
        ``role`` argument must be a known role and is otherwise unused."""
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            given = metric_input(tool_input)
            known_role(given.role)
            sql, parameters = metric_sql(given)
            out = self._execute(sql, ctx, meta, parameters)
        except (ToolInputError,) + self.error_types as exc:  # noqa: RUF005 - mypy rejects the unpack
            return ToolResult(result=None, meta=meta, error=str(exc))
        result = {
            "metric": given.metric,
            "sql": sql,
            "columns": out.columns,
            "rows": [dict(zip(out.columns, r, strict=True)) for r in out.rows],
            "row_count": len(out.rows),
            "truncated": out.truncated,
        }
        return ToolResult(result=result, meta=meta)

    def uc_join_path(self, tool_input: dict[str, Any], ctx: Context) -> ToolResult:
        """Contract P4 over the approved join paths of the compiled layer only."""
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            _check_input(tool_input, _UC_JOIN_PATH_PARAMS)
            rows = self._execute(join_paths_sql(), ctx, meta)
            if rows.truncated:
                return ToolResult(
                    None, meta, error="the approved join paths were truncated"
                )
            paths = approved_paths(rows.rows)
            chained, chosen = choose_paths(paths, tool_input["from"], tool_input["to"])
        except (ToolInputError, NoJoinPathError) + self.error_types as exc:  # noqa: RUF005 - mypy rejects the unpack
            return ToolResult(result=None, meta=meta, error=str(exc))
        result = {
            "from": tool_input["from"],
            "to": tool_input["to"],
            "chained": chained,
            "paths": [{**asdict(p), "steps": [*p.steps]} for p in chosen],
        }
        return ToolResult(result=result, meta=meta)

    def handlers(self) -> dict[str, Handler]:
        out: dict[str, Handler] = {UC_DESCRIBE: self.uc_describe}
        out.update({t.tool: self.mirrored(t) for t in MIRRORED})
        out[UC_GET_CONTEXT] = self.uc_get_context
        return out


_configured: DatabricksTools | None = None


def configure(
    executor: SqlExecutor, error_types: tuple[type[Exception], ...] = ()
) -> DatabricksTools:
    """Set the executor that ``tool_handler`` uses."""
    global _configured
    built = DatabricksTools(executor, error_types)
    built.handlers()  # a missing certified query raises before any paid turn
    _configured = built
    return _configured


def tool_handler(name: str) -> Handler:
    """The ``py:`` factory for ``eval/config/arms.yaml``.

    The handler looks up the configured executor when it is called. Without
    one it returns a C3 error envelope.
    """
    if name not in TOOL_NAMES:
        raise KeyError(f"no arm D tool named {name}")

    def handler(tool_input: dict[str, Any], ctx: Context) -> ToolResult:
        if _configured is None:
            return ToolResult(
                result=None,
                meta=ToolMeta(platform=Platform.DATABRICKS),
                error=f"{name}: no Databricks executor is configured",
            )
        return _configured.handlers()[name](tool_input, ctx)

    return handler


__all__ = [
    "FOREIGN_CATALOGS",
    "MIRRORED",
    "TOOL_NAMES",
    "UC_JOIN_PATH",
    "UC_QUERY_METRIC",
    "ApprovedPath",
    "Context",
    "DatabricksTools",
    "MetricFilter",
    "MetricInput",
    "MirroredTool",
    "NoJoinPathError",
    "SqlExecutor",
    "ToolInputError",
    "approved_paths",
    "choose_paths",
    "configure",
    "describe_result",
    "is_foreign_object",
    "join_paths_sql",
    "known_role",
    "metric_input",
    "metric_sql",
    "ratified_dimensions",
    "tool_handler",
]
