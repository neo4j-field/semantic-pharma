"""Base tools for every arm: list_tables, describe_table and run_sql on both platforms.

list_tables and describe_table serve the frozen, original-level metadata in
contracts/tables.json, so no arm reads the richer UC comments that arm D writes.
describe_table adds a few sample rows fetched through the run's principal.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pharma_eval.agent.registry import ToolContext, ToolError, ToolRegistry, ToolSpec
from pharma_eval.agent.sql_backends import SqlBackend, SqlExecutionError
from pharma_eval.agent.sql_guard import ReadOnlyViolationError, check_read_only
from pharma_semantic.shared.tool_contract import (
    ROW_LIMIT,
    TIMEOUT_S,
    Platform,
    SqlStatement,
    ToolMeta,
    ToolResult,
    utc_timestamp,
)

DATABRICKS_CATALOG = "pharma_demo"
FABRIC_DATABASE = "SUPPLY_DEMO"


@dataclass(frozen=True)
class ColumnInfo:
    name: str
    type: str
    nullable: bool = True
    comment: str | None = None


@dataclass(frozen=True)
class TableInfo:
    """One table in the frozen catalog. name is the full platform name."""

    platform: Platform
    name: str
    comment: str | None = None
    row_count: int | None = None
    columns: tuple[ColumnInfo, ...] = ()

    @property
    def short_name(self) -> str:
        """schema.table, the form used in SQL against the default catalog."""
        return ".".join(self.name.split(".")[-2:])


def _norm(name: str) -> str:
    return name.strip().strip('"`[]').lower()


@dataclass
class TableCatalog:
    """The frozen table metadata from contracts/tables.json.

    Assumed shape, pending WS-KNOW's C1 file:
    {"tables": [{"platform", "name", "comment", "row_count",
                 "columns": [{"name", "type", "nullable", "comment"}]}]}
    """

    tables: list[TableInfo] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TableCatalog:
        tables = [
            TableInfo(
                platform=Platform(t["platform"]),
                name=str(t["name"]),
                comment=t.get("comment"),
                row_count=t.get("row_count"),
                columns=tuple(
                    ColumnInfo(
                        name=str(c["name"]),
                        type=str(c["type"]),
                        nullable=bool(c.get("nullable", True)),
                        comment=c.get("comment"),
                    )
                    for c in t.get("columns", ())
                ),
            )
            for t in data.get("tables", ())
        ]
        return cls(tables=tables)

    @classmethod
    def load(cls, path: Path) -> TableCatalog:
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def on(self, platform: Platform) -> list[TableInfo]:
        return [t for t in self.tables if t.platform == platform]

    def find(self, platform: Platform, table: str) -> TableInfo:
        """Match a full, schema-qualified or bare table name, ignoring case."""
        wanted = [p for p in (_norm(part) for part in table.split(".")) if p]
        for info in self.on(platform):
            parts = [p.lower() for p in info.name.split(".")]
            if wanted and parts[-len(wanted) :] == wanted:
                return info
        raise ToolError(f"table {table} not found on {platform}")


def sample_sql(info: TableInfo, rows: int) -> str:
    if info.platform == Platform.FABRIC:
        return f"SELECT TOP {rows} * FROM {info.short_name}"
    return f"SELECT * FROM {info.name} LIMIT {rows}"


PLATFORM_PROPERTY = {
    "type": "string",
    "enum": [p.value for p in Platform],
    "description": "databricks for the commercial data, fabric for the supply data.",
}


@dataclass
class BaseTools:
    """Handlers for the three base tools.

    They share one catalog and one backend per platform.
    """

    catalog: TableCatalog
    backends: dict[Platform, SqlBackend]
    describe_sample_rows: int = 3

    def _backend(self, platform: Platform) -> SqlBackend:
        backend = self.backends.get(platform)
        if backend is None:
            raise ToolError(f"platform {platform} is not configured")
        return backend

    def list_tables(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        platform = Platform(tool_input["platform"])
        tables = [
            {"table_name": t.name, "row_count": t.row_count, "comment": t.comment}
            for t in self.catalog.on(platform)
        ]
        return ToolResult(
            result=tables, meta=ToolMeta(platform=platform, rows_returned=len(tables))
        )

    def describe_table(
        self, tool_input: dict[str, Any], ctx: ToolContext
    ) -> ToolResult:
        platform = Platform(tool_input["platform"])
        info = self.catalog.find(platform, str(tool_input["table"]))
        result: dict[str, Any] = {
            "table": info.name,
            "comment": info.comment,
            "columns": [
                {
                    "column_name": c.name,
                    "data_type": c.type,
                    "is_nullable": "YES" if c.nullable else "NO",
                    "comment": c.comment,
                }
                for c in info.columns
            ],
        }
        meta = ToolMeta(platform=platform)
        if self.describe_sample_rows > 0:
            sql = sample_sql(info, self.describe_sample_rows)
            started_at = utc_timestamp()
            try:
                sample = self._backend(platform).execute(
                    sql, ctx.principal, self.describe_sample_rows, TIMEOUT_S
                )
            except SqlExecutionError as exc:
                result["sample_rows"] = []
                result["sample_error"] = str(exc)
                meta.sql.append(
                    SqlStatement(
                        platform=platform,
                        sql=sql,
                        error=str(exc),
                        principal=ctx.principal.name,
                        started_at=started_at,
                    )
                )
            else:
                result["sample_rows"] = [
                    dict(zip(sample.columns, row, strict=False)) for row in sample.rows
                ]
                meta.rows_returned = len(sample.rows)
                meta.sql.append(
                    SqlStatement(
                        platform=platform,
                        sql=sql,
                        rows_returned=len(sample.rows),
                        principal=ctx.principal.name,
                        started_at=started_at,
                    )
                )
        return ToolResult(result=result, meta=meta)

    def run_sql(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        platform = Platform(tool_input["platform"])
        sql = str(tool_input["sql"])
        try:
            check_read_only(sql)
        except ReadOnlyViolationError as exc:
            raise ToolError(str(exc)) from exc
        meta = ToolMeta(platform=platform)
        started_at = utc_timestamp()
        try:
            out = self._backend(platform).execute(
                sql, ctx.principal, ROW_LIMIT, TIMEOUT_S
            )
        except SqlExecutionError as exc:
            meta.sql.append(
                SqlStatement(
                    platform=platform,
                    sql=sql,
                    error=str(exc),
                    principal=ctx.principal.name,
                    started_at=started_at,
                )
            )
            return ToolResult(result=None, meta=meta, error=str(exc))
        meta.rows_returned = len(out.rows)
        meta.truncated = out.truncated
        meta.sql.append(
            SqlStatement(
                platform=platform,
                sql=sql,
                rows_returned=len(out.rows),
                principal=ctx.principal.name,
                started_at=started_at,
            )
        )
        result = {
            "platform": platform.value,
            "columns": out.columns,
            "rows": out.rows,
            "row_count": len(out.rows),
            "truncated": out.truncated,
        }
        return ToolResult(result=result, meta=meta)

    def register(self, registry: ToolRegistry) -> None:
        registry.register(
            ToolSpec(
                name="list_tables",
                description=(
                    "List the tables on one platform with row counts and table "
                    "comments."
                ),
                input_schema={
                    "type": "object",
                    "properties": {"platform": PLATFORM_PROPERTY},
                    "required": ["platform"],
                    "additionalProperties": False,
                },
                handler=self.list_tables,
            )
        )
        registry.register(
            ToolSpec(
                name="describe_table",
                description=(
                    "Describe one table: its columns, types, comments and a few "
                    "sample rows."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "platform": PLATFORM_PROPERTY,
                        "table": {
                            "type": "string",
                            "description": (
                                "Table name, for example mart.pyr_shr_wk or BOM."
                            ),
                        },
                    },
                    "required": ["platform", "table"],
                    "additionalProperties": False,
                },
                handler=self.describe_table,
            )
        )
        registry.register(
            ToolSpec(
                name="run_sql",
                description=(
                    "Run one read-only SQL query. Databricks uses Spark SQL; "
                    "Fabric uses "
                    f"T-SQL. Returns at most {ROW_LIMIT} rows and times out after "
                    f"{TIMEOUT_S} seconds."
                ),
                input_schema={
                    "type": "object",
                    "properties": {
                        "platform": PLATFORM_PROPERTY,
                        "sql": {"type": "string", "description": "One SELECT query."},
                    },
                    "required": ["platform", "sql"],
                    "additionalProperties": False,
                },
                handler=self.run_sql,
            )
        )
