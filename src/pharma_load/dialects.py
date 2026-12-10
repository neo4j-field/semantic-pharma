"""SQL dialects for Databricks SQL, T-SQL and the local DuckDB stand-in.

The fingerprint query is the same on every dialect except for identifier
quoting. The dialects differ in DDL, catalog metadata queries and type names.
Every metadata query returns rows in one shape so the verify code can compare
them without knowing the platform.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from pharma_load.manifest import TableSpec
from pharma_load.sqltypes import SqlType


class Dialect:
    """Read-side SQL for one engine.

    ``columns_sql`` returns rows of (column name, type, numeric precision,
    numeric scale, column comment). ``list_tables_sql`` returns rows of
    (table name,).
    """

    name = "base"

    def quote(self, identifier: str) -> str:
        return '"' + identifier.replace('"', '""') + '"'

    def literal(self, value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    def table_ref(self, catalog: str, schema: str, table: str) -> str:
        return ".".join(self.quote(part) for part in (catalog, schema, table))

    def columns_sql(self, catalog: str, schema: str, table: str) -> str:
        raise NotImplementedError

    def list_tables_sql(self, catalog: str, schema: str) -> str:
        raise NotImplementedError

    def canonical_type(self, raw: str, precision: int | None, scale: int | None) -> str:
        """Map an engine's reported type to the manifest's Databricks name."""
        raise NotImplementedError

    # Write side. The T-SQL dialect is read-only because the Lakehouse SQL
    # analytics endpoint is read-only.

    def create_schema_sql(self, catalog: str, schema: str) -> str:
        raise NotImplementedError(f"{self.name} dialect is read-only")

    def create_table_sql(self, table: TableSpec) -> list[str]:
        raise NotImplementedError(f"{self.name} dialect is read-only")

    def insert_from_parquet_sql(self, table: TableSpec, staged_path: str) -> str:
        raise NotImplementedError(f"{self.name} dialect is read-only")


class DatabricksDialect(Dialect):
    """Databricks SQL on a SQL warehouse. Unity Catalog stores lower-case names."""

    name = "databricks"

    def quote(self, identifier: str) -> str:
        return "`" + identifier.replace("`", "``") + "`"

    def literal(self, value: str) -> str:
        # Databricks SQL escapes with backslashes. Two adjacent quotes would
        # concatenate two literals instead of escaping.
        escaped = value.replace("\\", "\\\\").replace("'", "\\'")
        return "'" + escaped + "'"

    def table_ref(self, catalog: str, schema: str, table: str) -> str:
        return super().table_ref(catalog.lower(), schema.lower(), table.lower())

    def columns_sql(self, catalog: str, schema: str, table: str) -> str:
        return (
            "SELECT column_name, full_data_type, numeric_precision, numeric_scale, "
            f"comment FROM {self.quote(catalog.lower())}.information_schema.columns "
            f"WHERE table_schema = {self.literal(schema.lower())} "
            f"AND table_name = {self.literal(table.lower())} "
            "ORDER BY ordinal_position"
        )

    def list_tables_sql(self, catalog: str, schema: str) -> str:
        return (
            f"SELECT table_name FROM {self.quote(catalog.lower())}"
            ".information_schema.tables "
            f"WHERE table_schema = {self.literal(schema.lower())}"
        )

    def canonical_type(self, raw: str, precision: int | None, scale: int | None) -> str:
        compact = re.sub(r"\s+", "", raw).upper()
        if compact == "DECIMAL" and precision is not None:
            return f"DECIMAL({precision},{scale or 0})"
        return compact

    def create_schema_sql(self, catalog: str, schema: str) -> str:
        return (
            "CREATE SCHEMA IF NOT EXISTS "
            f"{self.quote(catalog.lower())}.{self.quote(schema.lower())}"
        )

    def create_table_sql(self, table: TableSpec) -> list[str]:
        lines = []
        for column in table.columns:
            line = f"  {self.quote(column.name)} {column.type}"
            if column.comment:
                line += f" COMMENT {self.literal(column.comment)}"
            lines.append(line)
        ref = self.table_ref(table.catalog, table.schema, table.name)
        sql = f"CREATE OR REPLACE TABLE {ref} (\n" + ",\n".join(lines) + "\n)"
        if table.comment:
            sql += f"\nCOMMENT {self.literal(table.comment)}"
        return [sql]

    def insert_from_parquet_sql(self, table: TableSpec, staged_path: str) -> str:
        ref = self.table_ref(table.catalog, table.schema, table.name)
        select = ",\n  ".join(
            f"CAST({self.quote(c.name)} AS {c.type}) AS {self.quote(c.name)}"
            for c in table.columns
        )
        return (
            f"INSERT INTO {ref}\nSELECT\n  {select}\n"
            f"FROM read_files({self.literal(staged_path)}, format => 'parquet')"
        )


_SNOWFLAKE_TYPES: dict[str, str] = {
    "STRING": "VARCHAR",
    "INT": "NUMBER(10,0)",
    "BIGINT": "NUMBER(19,0)",
    "DOUBLE": "FLOAT",
    "DATE": "DATE",
    "TIMESTAMP": "TIMESTAMP_LTZ",
    "BOOLEAN": "BOOLEAN",
}
_SNOWFLAKE_INTEGERS: dict[tuple[int, int], str] = {(10, 0): "INT", (19, 0): "BIGINT"}
_SNOWFLAKE_NAMES: dict[str, str] = {
    "TEXT": "STRING",
    "VARCHAR": "STRING",
    "FLOAT": "DOUBLE",
    "TIMESTAMP_LTZ": "TIMESTAMP",
}


def snowflake_type(sql_type: SqlType) -> str:
    """The Snowflake type that holds a manifest column."""
    if sql_type.name == "DECIMAL":
        return f"NUMBER({sql_type.precision},{sql_type.scale})"
    return _SNOWFLAKE_TYPES[sql_type.name]


class SnowflakeDialect(Dialect):
    """Snowflake SQL on a virtual warehouse.

    Every object name is stored upper case and quoted, so agents can write
    unquoted names. Parquet is staged in an internal stage and copied in with
    one cast per column, which keeps the manifest's types exact.
    """

    name = "snowflake"

    def literal(self, value: str) -> str:
        # Snowflake treats a backslash in a string literal as an escape.
        return "'" + value.replace("\\", "\\\\").replace("'", "''") + "'"

    def table_ref(self, catalog: str, schema: str, table: str) -> str:
        return super().table_ref(catalog.upper(), schema.upper(), table.upper())

    def columns_sql(self, catalog: str, schema: str, table: str) -> str:
        return (
            "SELECT COLUMN_NAME, DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE, "
            f"COMMENT FROM {self.quote(catalog.upper())}.INFORMATION_SCHEMA.COLUMNS "
            f"WHERE TABLE_SCHEMA = {self.literal(schema.upper())} "
            f"AND TABLE_NAME = {self.literal(table.upper())} "
            "ORDER BY ORDINAL_POSITION"
        )

    def list_tables_sql(self, catalog: str, schema: str) -> str:
        return (
            f"SELECT TABLE_NAME FROM {self.quote(catalog.upper())}"
            ".INFORMATION_SCHEMA.TABLES "
            f"WHERE TABLE_SCHEMA = {self.literal(schema.upper())}"
        )

    def canonical_type(self, raw: str, precision: int | None, scale: int | None) -> str:
        base = raw.strip().upper()
        if base == "NUMBER" and precision is not None:
            known = _SNOWFLAKE_INTEGERS.get((precision, scale or 0))
            return known or f"DECIMAL({precision},{scale or 0})"
        return _SNOWFLAKE_NAMES.get(base, base)

    def create_database_sql(self, catalog: str) -> str:
        return f"CREATE DATABASE IF NOT EXISTS {self.quote(catalog.upper())}"

    def create_schema_sql(self, catalog: str, schema: str) -> str:
        return (
            f"CREATE SCHEMA IF NOT EXISTS {self.quote(catalog.upper())}."
            f"{self.quote(schema.upper())}"
        )

    def create_stage_sql(self, stage: str) -> str:
        parts = ".".join(self.quote(part.upper()) for part in stage.split("."))
        return f"CREATE STAGE IF NOT EXISTS {parts} FILE_FORMAT = (TYPE = PARQUET)"

    def put_sql(self, local_file: Path, staged_path: str) -> str:
        folder = staged_path.rsplit("/", 1)[0]
        return (
            f"PUT {self.literal('file://' + local_file.as_posix())} {folder} "
            "AUTO_COMPRESS = FALSE OVERWRITE = TRUE"
        )

    def create_table_sql(self, table: TableSpec) -> list[str]:
        lines = []
        for column in table.columns:
            line = f"  {self.quote(column.name.upper())} {snowflake_type(column.type)}"
            if column.comment:
                line += f" COMMENT {self.literal(column.comment)}"
            lines.append(line)
        ref = self.table_ref(table.catalog, table.schema, table.name)
        sql = f"CREATE OR REPLACE TABLE {ref} (\n" + ",\n".join(lines) + "\n)"
        if table.comment:
            sql += f"\nCOMMENT = {self.literal(table.comment)}"
        return [sql]

    def insert_from_parquet_sql(self, table: TableSpec, staged_path: str) -> str:
        ref = self.table_ref(table.catalog, table.schema, table.name)
        targets = ", ".join(self.quote(c.name.upper()) for c in table.columns)
        select = ", ".join(
            f"$1:{self.quote(c.name)}::{snowflake_type(c.type)}" for c in table.columns
        )
        return (
            f"COPY INTO {ref} ({targets}) FROM (\n"
            f"  SELECT {select}\n  FROM {staged_path}\n)\n"
            "FILE_FORMAT = (TYPE = PARQUET) FORCE = TRUE "
            "ON_ERROR = ABORT_STATEMENT"
        )


_TSQL_TYPES: dict[str, str] = {
    "varchar": "STRING",
    "nvarchar": "STRING",
    "char": "STRING",
    "nchar": "STRING",
    "int": "INT",
    "bigint": "BIGINT",
    "smallint": "SMALLINT",
    "tinyint": "TINYINT",
    "float": "DOUBLE",
    "real": "FLOAT",
    "date": "DATE",
    "datetime2": "TIMESTAMP",
    "datetime": "TIMESTAMP",
    "bit": "BOOLEAN",
}


class TsqlDialect(Dialect):
    """T-SQL on the Fabric Lakehouse SQL analytics endpoint. Read-only."""

    name = "tsql"

    def quote(self, identifier: str) -> str:
        return "[" + identifier.replace("]", "]]") + "]"

    def columns_sql(self, catalog: str, schema: str, table: str) -> str:
        return (
            "SELECT COLUMN_NAME, DATA_TYPE, NUMERIC_PRECISION, NUMERIC_SCALE, "
            f"NULL AS COLUMN_COMMENT FROM {self.quote(catalog)}"
            ".INFORMATION_SCHEMA.COLUMNS "
            f"WHERE TABLE_SCHEMA = {self.literal(schema)} "
            f"AND TABLE_NAME = {self.literal(table)} ORDER BY ORDINAL_POSITION"
        )

    def list_tables_sql(self, catalog: str, schema: str) -> str:
        return (
            f"SELECT TABLE_NAME FROM {self.quote(catalog)}.INFORMATION_SCHEMA.TABLES "
            f"WHERE TABLE_SCHEMA = {self.literal(schema)}"
        )

    def canonical_type(self, raw: str, precision: int | None, scale: int | None) -> str:
        base = raw.strip().lower()
        if base in ("decimal", "numeric"):
            return f"DECIMAL({precision},{scale or 0})"
        return _TSQL_TYPES.get(base, base.upper())


_DUCKDB_TYPES: dict[str, str] = {
    "VARCHAR": "STRING",
    "INTEGER": "INT",
    "BIGINT": "BIGINT",
    "SMALLINT": "SMALLINT",
    "TINYINT": "TINYINT",
    "DOUBLE": "DOUBLE",
    "FLOAT": "FLOAT",
    "DATE": "DATE",
    "TIMESTAMP WITH TIME ZONE": "TIMESTAMP",
    "TIMESTAMP": "TIMESTAMP_NTZ",
    "BOOLEAN": "BOOLEAN",
}

_TO_DUCKDB: dict[str, str] = {
    "STRING": "VARCHAR",
    "INT": "INTEGER",
    "TIMESTAMP": "TIMESTAMPTZ",
}


class DuckDbDialect(Dialect):
    """DuckDB, the local stand-in engine for both platforms.

    ``path_resolver`` maps a staged path, such as a UC volume path, to the
    local file DuckDB reads. Tests point it at the fake volume's folder.
    """

    name = "duckdb"

    def __init__(self, path_resolver: Callable[[str], str] | None = None) -> None:
        self._resolve = path_resolver or (lambda path: path)

    def columns_sql(self, catalog: str, schema: str, table: str) -> str:
        return (
            "SELECT column_name, data_type, numeric_precision, numeric_scale, "
            "comment FROM duckdb_columns() "
            f"WHERE lower(database_name) = lower({self.literal(catalog)}) "
            f"AND lower(schema_name) = lower({self.literal(schema)}) "
            f"AND lower(table_name) = lower({self.literal(table)}) "
            "ORDER BY column_index"
        )

    def list_tables_sql(self, catalog: str, schema: str) -> str:
        return (
            "SELECT table_name FROM duckdb_tables() "
            f"WHERE lower(database_name) = lower({self.literal(catalog)}) "
            f"AND lower(schema_name) = lower({self.literal(schema)})"
        )

    def canonical_type(self, raw: str, precision: int | None, scale: int | None) -> str:
        upper = raw.strip().upper()
        if upper.startswith("DECIMAL"):
            return re.sub(r"\s+", "", upper)
        return _DUCKDB_TYPES.get(upper, upper)

    @staticmethod
    def engine_type(sql_type: SqlType) -> str:
        return _TO_DUCKDB.get(sql_type.name, str(sql_type))

    def create_schema_sql(self, catalog: str, schema: str) -> str:
        return f"CREATE SCHEMA IF NOT EXISTS {self.quote(catalog)}.{self.quote(schema)}"

    def create_table_sql(self, table: TableSpec) -> list[str]:
        ref = self.table_ref(table.catalog, table.schema, table.name)
        columns = ", ".join(
            f"{self.quote(c.name)} {self.engine_type(c.type)}" for c in table.columns
        )
        statements = [f"CREATE OR REPLACE TABLE {ref} ({columns})"]
        if table.comment:
            statements.append(
                f"COMMENT ON TABLE {ref} IS {self.literal(table.comment)}"
            )
        statements.extend(
            f"COMMENT ON COLUMN {ref}.{self.quote(c.name)} IS {self.literal(c.comment)}"
            for c in table.columns
            if c.comment
        )
        return statements

    def insert_from_parquet_sql(self, table: TableSpec, staged_path: str) -> str:
        ref = self.table_ref(table.catalog, table.schema, table.name)
        select = ", ".join(
            f"CAST({self.quote(c.name)} AS {self.engine_type(c.type)}) "
            f"AS {self.quote(c.name)}"
            for c in table.columns
        )
        source = self.literal(self._resolve(staged_path))
        return f"INSERT INTO {ref} SELECT {select} FROM read_parquet({source})"
