"""Arm D tools: ``uc_describe`` and one tool per UC function.

Each handler takes the C3 tool input and a tool context, runs a ``SELECT`` on
the Databricks SQL backend as the context's principal, and returns a C3
``ToolResult``. ``uc_describe`` of a foreign catalog object runs a second
``SELECT`` for the layer's table docs. A UC function tool takes the input of the
arm N tool of the same name, or its own arm D schema when there is none, and
returns the function's result rows.

The harness owns the SQL backend. This module sees it only through the
``SqlExecutor`` protocol, so it does not import the harness. The harness calls
``configure`` with its Databricks backend and its SQL error type, and names
``tool_handler`` in ``eval/config/arms.yaml``.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from pharma_semantic.databricks.common import TABLE_DOCS_FUNCTION, TOOLS_SCHEMA, sql_str
from pharma_semantic.shared.tool_contract import (
    ARM_D_FIXED_TOOL_SCHEMAS,
    ARM_N_TOOL_SCHEMAS,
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
    """The shape of the harness ``SqlBackend`` for Databricks."""

    def execute(
        self, sql: str, principal: Any, max_rows: int, timeout_s: int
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


def _uc_tool(function: str) -> MirroredTool:
    """The ``uc_<function>`` tool. Its input fields are those of the arm N tool
    named ``function``, or of its own arm D schema when arm N has no such tool."""
    tool = f"uc_{function}"
    schema = ARM_N_TOOL_SCHEMAS.get(function) or ARM_D_FIXED_TOOL_SCHEMAS[tool]
    return MirroredTool(tool, function, _params(schema.input_schema))


MIRRORED: tuple[MirroredTool, ...] = (
    _uc_tool("trace_supply_exposure"),
    _uc_tool("shortest_bom_path"),
    _uc_tool("get_reference"),
    _uc_tool("check_policy"),
)
"""Tool names follow ``eval/config/arms.yaml``. The first two run the certified
queries."""

UC_DESCRIBE = "uc_describe"
_UC_DESCRIBE_PARAMS = _params(ARM_D_FIXED_TOOL_SCHEMAS[UC_DESCRIBE].input_schema)
TOOL_NAMES = (UC_DESCRIBE, *(t.tool for t in MIRRORED))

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


def _name_parts(obj: str) -> list[str]:
    parts = obj.strip().split(".")
    if len(parts) != 3 or not all(_NAME_PART.match(p) for p in parts):
        raise ToolInputError("object must be a full name such as catalog.schema.name")
    return parts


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
    tag = f"catalog_name = {cat} AND schema_name = {sch} AND table_name = {name}"
    rows = [
        "SELECT 'object' AS section, table_name AS name, table_type AS data_type, "
        "comment, CAST(NULL AS STRING) AS value, 0 AS ord "
        f"FROM system.information_schema.tables WHERE {rel}",
        "SELECT 'column', column_name, full_data_type, comment, is_nullable, "
        f"ordinal_position FROM system.information_schema.columns WHERE {rel}",
        "SELECT 'table_tag', tag_name, NULL, NULL, tag_value, 0 "
        f"FROM system.information_schema.table_tags WHERE {tag}",
        "SELECT 'column_tag', CONCAT(column_name, '.', tag_name), NULL, NULL, "
        f"tag_value, 0 FROM system.information_schema.column_tags WHERE {tag}",
        "SELECT 'constraint', constraint_name, constraint_type, NULL, NULL, 0 "
        f"FROM system.information_schema.table_constraints WHERE {rel}",
        "SELECT 'definition', table_name, NULL, NULL, view_definition, 0 "
        f"FROM system.information_schema.views WHERE {rel}",
        "SELECT 'function', routine_name, full_data_type, comment, "
        "routine_definition, 0 FROM system.information_schema.routines "
        f"WHERE {fn}",
        "SELECT 'parameter', parameter_name, full_data_type, comment, "
        "parameter_default, ordinal_position "
        f"FROM system.information_schema.parameters WHERE {fn}",
    ]
    return (
        "SELECT section, name, data_type, comment, value FROM (\n  "
        + "\n  UNION ALL ".join(rows)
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


@dataclass
class DatabricksTools:
    """The arm D handlers over one Databricks SQL executor."""

    executor: SqlExecutor
    error_types: tuple[type[Exception], ...] = ()
    """Exception types the executor raises for a failed statement."""

    def _execute(self, sql: str, ctx: Context, meta: ToolMeta) -> QueryRows:
        """Run one statement and stamp it in ``meta``. A failed statement is
        stamped, then its error is raised again."""
        stamp = StatementStamp(Platform.DATABRICKS, sql, ctx.principal.name)
        try:
            out = self.executor.execute(sql, ctx.principal, ROW_LIMIT, TIMEOUT_S)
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
    ) -> ToolResult:
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            out = self._execute(sql, ctx, meta)
        except self.error_types as exc:
            return ToolResult(result=None, meta=meta, error=str(exc))
        return ToolResult(result=shape(out.columns, out.rows, out.truncated), meta=meta)

    def mirrored(self, tool: MirroredTool) -> Handler:
        def handler(tool_input: dict[str, Any], ctx: Context) -> ToolResult:
            try:
                _check_input(tool_input, tool.params)
                sql = function_sql(tool, tool_input)
            except ToolInputError as exc:
                return ToolResult(
                    result=None,
                    meta=ToolMeta(platform=Platform.DATABRICKS),
                    error=str(exc),
                )

            def shape(
                columns: list[str], rows: list[list[Any]], truncated: bool
            ) -> Any:
                return {
                    "function": tool.fq_function,
                    "columns": columns,
                    "rows": [dict(zip(columns, r, strict=True)) for r in rows],
                    "row_count": len(rows),
                    "truncated": truncated,
                }

            return self._run(sql, ctx, shape)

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
            doc_sql = docs_sql(obj) if is_foreign_object(obj) else None
        except ToolInputError as exc:
            return ToolResult(
                result=None, meta=ToolMeta(platform=Platform.DATABRICKS), error=str(exc)
            )
        meta = ToolMeta(platform=Platform.DATABRICKS)
        try:
            facts = self._execute(sql, ctx, meta)
        except self.error_types as exc:
            return ToolResult(result=None, meta=meta, error=str(exc))
        doc_columns: list[str] = []
        doc_rows: list[list[Any]] = []
        docs_error: str | None = None
        if doc_sql is not None:
            try:
                docs = self._execute(doc_sql, ctx, meta)
            except self.error_types as exc:
                docs_error = str(exc)
            else:
                doc_columns, doc_rows = docs.columns, docs.rows
        result = describe_result(obj, facts.columns, facts.rows, doc_columns, doc_rows)
        result["truncated"] = meta.truncated
        if docs_error is not None:
            result["docs_unavailable"] = docs_error
        return ToolResult(result=result, meta=meta)

    def handlers(self) -> dict[str, Handler]:
        out: dict[str, Handler] = {UC_DESCRIBE: self.uc_describe}
        out.update({t.tool: self.mirrored(t) for t in MIRRORED})
        return out


_configured: DatabricksTools | None = None


def configure(
    executor: SqlExecutor, error_types: tuple[type[Exception], ...] = ()
) -> DatabricksTools:
    """Set the executor that ``tool_handler`` handlers use."""
    global _configured
    _configured = DatabricksTools(executor, error_types)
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
    "UC_DESCRIBE",
    "Context",
    "DatabricksTools",
    "MirroredTool",
    "SqlExecutor",
    "ToolInputError",
    "configure",
    "describe_result",
    "describe_sql",
    "docs_sql",
    "function_sql",
    "is_foreign_object",
    "literal",
    "tool_handler",
]
