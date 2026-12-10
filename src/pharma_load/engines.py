"""SQL engines behind one small interface.

Databricks, Snowflake and Fabric are reached through DB-API connections. DuckDB is the
local stand-in for both in tests, and it computes the manifest-side
fingerprints over the parquet files.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import closing, contextmanager
from typing import Any, Protocol
from urllib.parse import urlparse

import duckdb

from pharma_load.config import (
    DatabricksSqlSettings,
    FabricSqlSettings,
    SnowflakeSettings,
)
from pharma_load.dialects import (
    DatabricksDialect,
    Dialect,
    DuckDbDialect,
    SnowflakeDialect,
    TsqlDialect,
)

Row = tuple[Any, ...]


class EngineError(RuntimeError):
    """A statement failed on an engine."""


class SqlEngine(Protocol):
    @property
    def dialect(self) -> Dialect: ...

    def query(self, sql: str) -> list[Row]: ...

    def execute(self, sql: str) -> None: ...


class DbApiEngine:
    """An engine over any DB-API 2 connection."""

    def __init__(
        self,
        connection: Any,
        dialect: Dialect,
        error_type: type[Exception],
    ) -> None:
        self._connection = connection
        self._dialect = dialect
        self._error_type = error_type

    @property
    def dialect(self) -> Dialect:
        return self._dialect

    def query(self, sql: str) -> list[Row]:
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.execute(sql)
                return [tuple(row) for row in cursor.fetchall()]
        except self._error_type as err:
            raise EngineError(f"{self._dialect.name}: {err}") from err

    def execute(self, sql: str) -> None:
        try:
            with closing(self._connection.cursor()) as cursor:
                cursor.execute(sql)
        except self._error_type as err:
            raise EngineError(f"{self._dialect.name}: {err}") from err


class DuckDbEngine:
    """DuckDB as an engine."""

    def __init__(
        self,
        connection: duckdb.DuckDBPyConnection,
        dialect: Dialect | None = None,
    ) -> None:
        self._connection = connection
        self._dialect = dialect or DuckDbDialect()

    @property
    def dialect(self) -> Dialect:
        return self._dialect

    def query(self, sql: str) -> list[Row]:
        try:
            return [tuple(row) for row in self._connection.execute(sql).fetchall()]
        except duckdb.Error as err:
            raise EngineError(f"duckdb: {err}") from err

    def execute(self, sql: str) -> None:
        try:
            self._connection.execute(sql)
        except duckdb.Error as err:
            raise EngineError(f"duckdb: {err}") from err


@contextmanager
def connect_databricks(settings: DatabricksSqlSettings) -> Iterator[DbApiEngine]:
    """Connect to the SQL warehouse with the Databricks SDK's unified auth.

    The SDK resolves the host and credentials from ``DATABRICKS_HOST`` and its
    standard auth variables or profile. The session time zone is UTC so
    timestamps compare the same on every engine.
    """
    from databricks import sql
    from databricks.sdk.core import Config

    config = Config()
    host = config.host or ""
    hostname = urlparse(host).netloc or host
    connection = sql.connect(
        server_hostname=hostname,
        http_path=f"/sql/1.0/warehouses/{settings.warehouse_id}",
        credentials_provider=lambda: config.authenticate,
        session_configuration={"TIMEZONE": "UTC"},
    )
    with closing(connection):
        yield DbApiEngine(connection, DatabricksDialect(), sql.exc.Error)


@contextmanager
def connect_fabric(settings: FabricSqlSettings, database: str) -> Iterator[DbApiEngine]:
    """Connect to the Lakehouse SQL analytics endpoint with an Entra token.

    ``DefaultAzureCredential`` supplies the token, so ``az login``, a managed
    identity or the standard ``AZURE_*`` service principal variables all work.
    """
    import mssql_python
    from azure.identity import DefaultAzureCredential

    connection_string = (
        f"Server={settings.sql_endpoint},1433;Database={database};"
        "Encrypt=yes;TrustServerCertificate=no"
    )
    connection = mssql_python.connect(
        connection_string, token_provider=DefaultAzureCredential()
    )
    with closing(connection):
        yield DbApiEngine(connection, TsqlDialect(), mssql_python.Error)


@contextmanager
def connect_snowflake(settings: SnowflakeSettings) -> Iterator[DbApiEngine]:
    """Connect with a named entry from the connector's ``connections.toml``.

    The connector resolves the account and credentials itself. The session time
    zone is UTC so timestamps compare the same on every engine.
    """
    import snowflake.connector

    overrides: dict[str, Any] = {"session_parameters": {"TIMEZONE": "UTC"}}
    if settings.warehouse:
        overrides["warehouse"] = settings.warehouse
    connection = snowflake.connector.connect(
        connection_name=settings.connection_name, **overrides
    )
    with closing(connection):
        yield DbApiEngine(connection, SnowflakeDialect(), snowflake.connector.Error)
