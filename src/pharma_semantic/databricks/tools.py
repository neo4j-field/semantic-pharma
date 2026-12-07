"""Arm D tools: ``uc_describe``, ``uc_get_context``, ``uc_join_path`` and one
tool per UC function.

Each handler takes the C3 tool input and a tool context, runs a ``SELECT`` on
the Databricks SQL backend as the context's principal, and returns a C3
``ToolResult``. ``uc_describe`` of a foreign catalog object runs a second
``SELECT`` for the layer's table docs. ``uc_get_context`` describes up to eight
objects in one ``SELECT``, with their joins and the metric views of their domains.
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
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from itertools import pairwise, permutations, product
from typing import Any, Literal, Protocol

from databricks.sdk.service.catalog import TableType
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from pharma_semantic.databricks.common import (
    JOIN_PATHS_FUNCTION,
    METRICS_SCHEMA,
    TABLE_DOCS_FUNCTION,
    TOOLS_SCHEMA,
    sql_str,
    uc_table,
)
from pharma_semantic.databricks.pages import domain_tag
from pharma_semantic.shared.certified import (
    CertifiedQuery,
    CertifiedQueryError,
    load_certified,
)
from pharma_semantic.shared.knowledge import (
    load_knowledge,
    role_names,
    unknown_role_error,
)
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
    MAX_CONTEXT_OBJECTS,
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
_UC_GET_CONTEXT_PARAMS = _params(ARM_D_FIXED_TOOL_SCHEMAS[UC_GET_CONTEXT].input_schema)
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


def _full(cols: str, prefix: str = "") -> str:
    return f"CONCAT_WS('.', {', '.join(prefix + c for c in cols.split())})"


def _tag_selects(where: Sequence[str], lead: Sequence[str]) -> list[str]:
    """P1's live tag and constraint ``SELECT``s. P2 takes its tags and
    constraints from the shared knowledge instead (contract revision 3.1)."""
    (rel, tag), (r, t) = where, lead
    return [
        f"SELECT {t}'table_tag', tag_name, NULL, NULL, tag_value, 0 "
        f"FROM system.information_schema.table_tags WHERE {tag}",
        f"SELECT {t}'column_tag', CONCAT(column_name, '.', tag_name), NULL, NULL, "
        f"tag_value, 0 FROM system.information_schema.column_tags WHERE {tag}",
        f"SELECT {r}'constraint', constraint_name, constraint_type, NULL, NULL, 0 "
        f"FROM system.information_schema.table_constraints WHERE {rel}",
    ]


def _fact_selects(where: Sequence[str], lead: Sequence[str] = ("",) * 2) -> list[str]:
    """The ``describe_sql`` fact ``SELECT``s, each after its ``lead`` columns."""
    (rel, fn), (r, f) = where, lead
    return [
        f"SELECT {r}'object' AS section, table_name AS name, table_type AS data_type, "
        "comment, CAST(NULL AS STRING) AS value, 0 AS ord "
        f"FROM system.information_schema.tables WHERE {rel}",
        f"SELECT {r}'column', column_name, full_data_type, comment, is_nullable, "
        f"ordinal_position FROM system.information_schema.columns WHERE {rel}",
        f"SELECT {r}'definition', table_name, NULL, NULL, view_definition, 0 "
        f"FROM system.information_schema.views WHERE {rel}",
        f"SELECT {f}'function', routine_name, full_data_type, comment, "
        "routine_definition, 0 FROM system.information_schema.routines "
        f"WHERE {fn}",
        f"SELECT {f}'parameter', parameter_name, full_data_type, comment, "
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


def context_sql(names: Sequence[str], domain_tags: Collection[str]) -> str:
    """The ``describe_sql`` facts by ``obj``, with ``join`` and ``metric_view`` rows."""
    if not 1 <= len(names) <= MAX_CONTEXT_OBJECTS:
        raise ToolInputError(f"objects must hold 1 to {MAX_CONTEXT_OBJECTS} names")
    named = f" IN ({', '.join(sql_str(n) for n in names)})"
    rel = "table_catalog table_schema table_name"
    fn = "specific_catalog specific_schema specific_name"
    tag = "catalog_name schema_name table_name"
    full = [_full(c) for c in (rel, fn, tag)]
    where, lead = [c + named for c in full], [c + " AS obj, " for c in full]
    rows = _fact_selects(where[:2], lead[:2]) + _tag_selects(where[::2], lead[::2])
    uc, col = "system.information_schema", f"{rel} column_name"
    con = "constraint_catalog constraint_schema constraint_name"
    f, p, v = _full(rel, "f."), _full(rel, "p."), _full(rel, "v.")
    if not (tags := ", ".join(sql_str(k) for k in sorted(domain_tags))):
        raise ToolInputError("no data products or domain tags are configured")
    rows += [
        f"SELECT DISTINCT NULL, 'join', CONCAT({_full(col, 'f.')}, ' = ', "
        f"{_full(col, 'p.')}), NULL, NULL, NULL, 0 FROM {uc}.referential_constraints r "
        f"JOIN {uc}.key_column_usage f ON {_full(con, 'f.')} = {_full(con, 'r.')} "
        f"JOIN {uc}.key_column_usage p ON {_full(con, 'p.')} = "
        f"{_full(con, 'r.unique_')} AND p.ordinal_position = "
        f"f.position_in_unique_constraint WHERE {f}{named} AND {p}{named}",
        f"SELECT DISTINCT NULL, 'metric_view', {v}, NULL, v.comment, NULL, 0 "
        f"FROM {uc}.table_tags t JOIN {uc}.table_tags m ON m.tag_name = t.tag_name "
        f"JOIN {uc}.tables v ON {v} = {_full(tag, 'm.')} WHERE t.tag_name IN ({tags}) "
        f"AND v.table_type = {sql_str(TableType.METRIC_VIEW.value)} "
        f"AND {_full(tag, 't.')}{named} AND {v} NOT{named}",
    ]
    union = "\n  UNION ALL ".join(rows)
    head = "SELECT obj, section, name, data_type, comment, value FROM (\n  "
    return f"{head}{union}\n) AS facts ORDER BY obj, section, ord, name"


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


@dataclass(frozen=True)
class UcContext:
    objects: tuple[dict[str, Any], ...]
    joins: tuple[str, ...]
    metric_views: tuple[dict[str, Any], ...]
    truncated: bool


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
    domain_tags: frozenset[str] = frozenset()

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
        """Describe objects in one statement, with their joins and metric views."""
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            _check_input(tool_input, _UC_GET_CONTEXT_PARAMS)
            objects = [o.strip() for o in tool_input["objects"]]
            names = [".".join(_name_parts(o)).lower() for o in objects]
            facts = self._execute(context_sql(names, self.domain_tags), ctx, meta)
        except (ToolInputError,) + self.error_types as exc:  # noqa: RUF005 - mypy rejects the unpack
            return ToolResult(result=None, meta=meta, error=str(exc))
        described = []
        for obj, name in zip(objects, names, strict=True):
            doc_columns, doc_rows, unavailable = self._docs(obj, ctx, meta)
            rows = [r[1:] for r in facts.rows if r[0] == name]
            out = describe_result(obj, facts.columns[1:], rows, doc_columns, doc_rows)
            described.append({**out, **unavailable})
        found = [r for r in facts.rows if r[0] is None]
        joins = tuple(r[2] for r in found if r[1] == "join")
        views = tuple({"name": r[2], "comment": r[4]} for r in found if r[1] != "join")
        context = UcContext(tuple(described), joins, views, meta.truncated)
        return ToolResult(result=asdict(context), meta=meta)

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
    """Set the executor and data product domain tags that ``tool_handler`` uses."""
    global _configured
    names = ResourceNames.from_env()
    tags = frozenset(domain_tag(p, names) for p in load_knowledge().data_products)
    built = DatabricksTools(executor, error_types, tags)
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
    "UcContext",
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
