"""SQL backends for the base tools. Each one runs a statement as a role principal.

Tests use fakes that satisfy SqlBackend. The real backends import their drivers lazily,
so importing this module never opens a connection.
"""

from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from pharma_eval.agent.config import ConfigError, Principal
from pharma_semantic.shared.tool_contract import Platform

FABRIC_SCOPE = "https://database.windows.net/.default"


class SqlExecutionError(Exception):
    """A statement failed on the platform. The message is shown to the model."""


class SqlTimeoutError(SqlExecutionError):
    """A statement ran past the time limit."""


@dataclass
class QueryResult:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


class SqlBackend(Protocol):
    platform: Platform

    def execute(
        self, sql: str, principal: Principal, max_rows: int, timeout_s: int
    ) -> QueryResult: ...


class DbApiCursor(Protocol):
    description: Any

    def execute(self, operation: str) -> Any: ...

    def fetchmany(self, size: int) -> list[Any]: ...

    def close(self) -> None: ...


class DbApiConnection(Protocol):
    def cursor(self) -> Any: ...

    def close(self) -> None: ...


def fetch_limited(cursor: DbApiCursor, sql: str, max_rows: int) -> QueryResult:
    """Execute and fetch at most max_rows rows; flag truncation."""
    cursor.execute(sql)
    columns = [col[0] for col in cursor.description or ()]
    fetched = cursor.fetchmany(max_rows + 1) if columns else []
    rows = [list(row) for row in fetched[:max_rows]]
    return QueryResult(columns=columns, rows=rows, truncated=len(fetched) > max_rows)


@dataclass
class DbApiBackend:
    """A backend over any DB-API connection factory keyed by principal."""

    platform: Platform
    connect: Callable[[Principal, int], DbApiConnection]
    driver_errors: tuple[type[BaseException], ...]
    timeout_markers: tuple[str, ...] = ("timeout", "timed out", "time limit")
    _connections: dict[str, DbApiConnection] = field(default_factory=dict)

    def _connection(self, principal: Principal, timeout_s: int) -> DbApiConnection:
        if principal.name not in self._connections:
            self._connections[principal.name] = self.connect(principal, timeout_s)
        return self._connections[principal.name]

    def execute(
        self, sql: str, principal: Principal, max_rows: int, timeout_s: int
    ) -> QueryResult:
        try:
            conn = self._connection(principal, timeout_s)
            with contextlib.closing(conn.cursor()) as cursor:
                return fetch_limited(cursor, sql, max_rows)
        except self.driver_errors as exc:
            message = str(exc)
            if any(marker in message.lower() for marker in self.timeout_markers):
                raise SqlTimeoutError(f"query timed out after {timeout_s} s") from exc
            raise SqlExecutionError(message) from exc

    def close(self) -> None:
        for conn in self._connections.values():
            conn.close()
        self._connections.clear()


def databricks_backend(host: str, http_path: str) -> DbApiBackend:
    """Databricks SQL warehouse via databricks-sql-connector and OAuth M2M."""
    from databricks import sql as dbsql
    from databricks.sdk.core import Config, oauth_service_principal

    def connect(principal: Principal, timeout_s: int) -> DbApiConnection:
        creds = principal.databricks
        if creds is None:
            raise ConfigError(
                f"principal {principal.name} has no Databricks credentials"
            )

        def credentials_provider() -> Any:
            config = Config(
                host=f"https://{host}",
                client_id=creds.client_id(),
                client_secret=creds.client_secret(),
            )
            return oauth_service_principal(config)

        conn: DbApiConnection = dbsql.connect(
            server_hostname=host,
            http_path=http_path,
            credentials_provider=credentials_provider,
            session_configuration={"STATEMENT_TIMEOUT": str(timeout_s)},
        )
        return conn

    return DbApiBackend(
        platform=Platform.DATABRICKS,
        connect=connect,
        driver_errors=(dbsql.exc.Error,),
    )


def fabric_backend(server: str, database: str) -> DbApiBackend:
    """Fabric Lakehouse SQL analytics endpoint via mssql-python and azure-identity."""
    import mssql_python
    from azure.identity import ClientSecretCredential

    def connect(principal: Principal, timeout_s: int) -> DbApiConnection:
        creds = principal.fabric
        if creds is None:
            raise ConfigError(f"principal {principal.name} has no Fabric credentials")
        credential = ClientSecretCredential(
            tenant_id=creds.tenant_id(),
            client_id=creds.client_id(),
            client_secret=creds.client_secret(),
        )
        conn = mssql_python.connect(
            f"Server={server},1433;Database={database};Encrypt=yes;",
            autocommit=True,
            token_provider=credential,
        )
        conn.timeout = timeout_s
        return conn

    return DbApiBackend(
        platform=Platform.FABRIC,
        connect=connect,
        driver_errors=(mssql_python.Error,),
    )


@contextlib.contextmanager
def closing_backends(backends: dict[Platform, Any]) -> Iterator[dict[Platform, Any]]:
    """Close every backend that has a close method on exit."""
    try:
        yield backends
    finally:
        for backend in backends.values():
            close = getattr(backend, "close", None)
            if callable(close):
                close()
