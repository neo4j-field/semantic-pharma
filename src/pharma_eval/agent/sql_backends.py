"""SQL backends for the base tools. Each one runs a statement as a role principal.

Tests use fakes that satisfy SqlBackend. The real backends import their drivers lazily,
so importing this module never opens a connection.
"""

from __future__ import annotations

import contextlib
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol

from pharma_eval.agent.config import (
    ConfigError,
    DatabricksEndpoint,
    FabricAuth,
    Principal,
)
from pharma_eval.agent.infra import (
    InfraError,
    error_text,
    fabric_capacity_paused,
    infra_error,
    is_infra_failure,
)
from pharma_semantic.shared.manifest import DATABRICKS_PREFIX
from pharma_semantic.shared.tool_contract import TIMEOUT_S, Platform, trim_rows

FABRIC_SCOPE = "https://database.windows.net/.default"
FABRIC_CHECK_SQL = "SELECT 1"
OPENSSL_MISSING = "OpenSSL library could not be loaded"
"""The text mssql-python's bundled ODBC driver gives when it finds no OpenSSL it
can load. It loads only OpenSSL 1.0, 1.1 or 3."""
OPENSSL_HINT = (
    "the Fabric SQL driver could not load OpenSSL. mssql-python's bundled ODBC "
    "driver loads only OpenSSL 1.0, 1.1 or 3, and Homebrew's openssl now points "
    "to 4. Start the run with `direnv exec . uv run pharma-eval ...`: .envrc points "
    "DYLD_LIBRARY_PATH at openssl@3. Install it with `brew install openssl@3` if "
    "it is missing."
)
CAPACITY_PAUSED_HINT = (
    "the Fabric capacity is paused, so every Fabric query would fail. Run "
    "`uv run pharma-infra fabric capacity resume`, then start the run again."
)

log = logging.getLogger(__name__)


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
    kept, truncated = trim_rows(fetched, max_rows)
    rows = [list(row) for row in kept]
    return QueryResult(columns=columns, rows=rows, truncated=truncated)


@dataclass
class DbApiBackend:
    """A backend over any DB-API connection factory keyed by principal.

    driver_errors fail one statement. connect_errors cover credentials, auth and
    driver failures while opening a connection. connection_errors, and any
    infrastructure failure, mean the cached connection may be broken, so it is closed
    and dropped and the next call reconnects.

    pharma_eval.agent.infra decides which errors are infrastructure failures. Those
    raise InfraError and end the run. The rest are statement errors the model sees.
    """

    platform: Platform
    connect: Callable[[Principal, int], DbApiConnection]
    driver_errors: tuple[type[BaseException], ...]
    connect_errors: tuple[type[BaseException], ...] = (ConfigError,)
    connection_errors: tuple[type[BaseException], ...] = ()
    timeout_markers: tuple[str, ...] = ("timeout", "timed out", "time limit")
    _connections: dict[str, DbApiConnection] = field(default_factory=dict)

    def _connection(self, principal: Principal, timeout_s: int) -> DbApiConnection:
        if principal.name not in self._connections:
            try:
                conn = self.connect(principal, timeout_s)
            except (*self.connect_errors, *self.driver_errors) as exc:
                if is_infra_failure(exc):
                    raise infra_error(f"{self.platform} connect", exc) from exc
                raise SqlExecutionError(
                    f"could not connect as {principal.name}: {error_text(exc)}"
                ) from exc
            self._connections[principal.name] = conn
        return self._connections[principal.name]

    def _drop(self, principal: Principal) -> None:
        conn = self._connections.pop(principal.name, None)
        if conn is None:
            return
        try:
            conn.close()
        except self.driver_errors:
            log.warning("closing a broken %s connection failed", self.platform)

    def classify(self, exc: BaseException, timeout_s: int) -> Exception:
        """How a driver error is reported: InfraError or a statement error.

        is_infra_failure is the rule. A statement that runs past the time limit is
        the model's to handle, so it stays a SqlTimeoutError.
        """
        if is_infra_failure(exc):
            return infra_error(str(self.platform), exc)
        message = str(exc)
        if any(marker in message.lower() for marker in self.timeout_markers):
            return SqlTimeoutError(f"query timed out after {timeout_s} s")
        return SqlExecutionError(error_text(exc))

    def execute(
        self, sql: str, principal: Principal, max_rows: int, timeout_s: int
    ) -> QueryResult:
        conn = self._connection(principal, timeout_s)
        try:
            with contextlib.closing(conn.cursor()) as cursor:
                return fetch_limited(cursor, sql, max_rows)
        except self.driver_errors as exc:
            if isinstance(exc, self.connection_errors) or is_infra_failure(exc):
                self._drop(principal)
            raise self.classify(exc, timeout_s) from exc

    def close(self) -> None:
        """Close every cached connection. A connection that fails to close is
        logged and skipped, so the others still close."""
        while self._connections:
            name, conn = self._connections.popitem()
            # The cleanup boundary: a dead socket can raise an OSError or another
            # non-driver error here, and the other connections must still close.
            try:
                conn.close()
            except Exception as exc:
                log.warning(
                    "closing the %s connection for %s failed: %s",
                    self.platform,
                    name,
                    exc,
                )


def databricks_backend(endpoint: DatabricksEndpoint) -> DbApiBackend:
    """Databricks SQL warehouse via databricks-sql-connector and OAuth M2M.

    Each principal signs in with its role's client id and secret from the environment.
    """
    from databricks import sql as dbsql
    from databricks.sdk.core import oauth_service_principal
    from databricks.sdk.errors.base import DatabricksError

    def connect(principal: Principal, timeout_s: int) -> DbApiConnection:
        profile = principal.databricks
        if profile is None:
            raise ConfigError(
                f"principal {principal.name} has no Databricks credentials"
            )
        config = profile.sdk_config(endpoint.url)

        def credentials_provider() -> Any:
            return oauth_service_principal(config)

        conn: DbApiConnection = dbsql.connect(
            server_hostname=endpoint.host,
            http_path=endpoint.http_path,
            credentials_provider=credentials_provider,
            # Pin the default catalog, so a two-part name such as metrics.x never
            # resolves into pharma_semantic, whatever the workspace default is.
            catalog=DATABRICKS_PREFIX,
            session_configuration={"STATEMENT_TIMEOUT": str(timeout_s)},
        )
        return conn

    return DbApiBackend(
        platform=Platform.DATABRICKS,
        connect=connect,
        driver_errors=(dbsql.exc.Error,),
        connect_errors=(ConfigError, DatabricksError),
        connection_errors=(dbsql.exc.InterfaceError, dbsql.exc.OperationalError),
    )


def fabric_backend(
    server: str,
    database: str,
    auth: FabricAuth = FabricAuth.SERVICE_PRINCIPAL,
) -> DbApiBackend:
    """Fabric Lakehouse SQL analytics endpoint via mssql-python and azure-identity.

    In service_principal mode each principal signs in with its role's Entra app
    registration. In azure_cli mode every principal signs in as the operator's
    az login. The backend still keeps one connection per principal name.
    """
    import mssql_python
    from azure.core.exceptions import ClientAuthenticationError
    from azure.identity import AzureCliCredential, ClientSecretCredential

    cli_credential = AzureCliCredential() if auth is FabricAuth.AZURE_CLI else None

    def connect(principal: Principal, timeout_s: int) -> DbApiConnection:
        credential: AzureCliCredential | ClientSecretCredential
        if cli_credential is not None:
            credential = cli_credential
        else:
            creds = principal.fabric
            if creds is None:
                raise ConfigError(
                    f"principal {principal.name} has no Fabric credentials"
                )
            tenant_id, client_id, client_secret = creds.values()
            credential = ClientSecretCredential(
                tenant_id=tenant_id, client_id=client_id, client_secret=client_secret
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
        connect_errors=(ConfigError, ClientAuthenticationError),
        connection_errors=(mssql_python.InterfaceError, mssql_python.OperationalError),
    )


class TokenCredential(Protocol):
    def get_token(self, *scopes: str) -> Any: ...


def probe_azure_cli_token(credential: TokenCredential | None = None) -> None:
    """Get one Fabric token from the operator's az login, or raise ConfigError.

    The token is dropped at once. The error never holds a token or the CLI output,
    only the azure-identity error type.
    """
    from azure.core.exceptions import ClientAuthenticationError
    from azure.identity import AzureCliCredential, CredentialUnavailableError

    probe = AzureCliCredential() if credential is None else credential
    try:
        probe.get_token(FABRIC_SCOPE)
    except (CredentialUnavailableError, ClientAuthenticationError) as exc:
        raise ConfigError(
            "fabric.auth is azure_cli, but the Azure CLI gave no token for "
            f"{FABRIC_SCOPE} ({type(exc).__name__}). Run `az login`, then start "
            "the run again."
        ) from exc


def _openssl_missing(exc: BaseException) -> bool:
    """True when exc, or an error it was raised from, is the OpenSSL load failure."""
    current: BaseException | None = exc
    while current is not None:
        if OPENSSL_MISSING in str(current):
            return True
        current = current.__cause__
    return False


def check_fabric_connection(backend: SqlBackend, principal: Principal) -> None:
    """Open the first Fabric connection before any run.

    When the driver cannot load OpenSSL, or the capacity is paused, every Fabric
    query in the batch would fail. Then this raises ConfigError and the run stops
    before it calls the model. Any other failure is only logged. The runs meet it
    as before, and the batch goes on.
    """
    try:
        backend.execute(FABRIC_CHECK_SQL, principal, 1, TIMEOUT_S)
    except (InfraError, SqlExecutionError) as exc:
        if _openssl_missing(exc):
            raise ConfigError(OPENSSL_HINT) from exc
        if fabric_capacity_paused(exc):
            raise ConfigError(CAPACITY_PAUSED_HINT) from exc
        log.warning("the Fabric start-up connection failed: %s", exc)


@contextlib.contextmanager
def closing_backends(backends: dict[Platform, Any]) -> Iterator[dict[Platform, Any]]:
    """Close every backend that has a close method on exit.

    A backend that fails to close is logged and skipped. The others still close, and
    an error raised inside the block is not replaced by the close error, so the run
    keeps its own message and exit code.
    """
    try:
        yield backends
    finally:
        for platform, backend in backends.items():
            close = getattr(backend, "close", None)
            if not callable(close):
                continue
            # The cleanup boundary: a backend can be any driver, so any close
            # failure is logged here rather than raised.
            try:
                close()
            except Exception:
                log.warning("closing the %s backend failed", platform, exc_info=True)
