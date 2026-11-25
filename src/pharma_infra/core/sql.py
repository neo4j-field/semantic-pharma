"""SQL connections for the smoke tests.

Fabric goes through mssql-python and Databricks through databricks-sql-connector,
the same clients pharma_load and pharma_eval use. Each command takes the
connection as an argument, so tests pass a fake engine instead.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import AbstractContextManager, ExitStack, closing, contextmanager
from urllib.parse import urlparse

from pharma_infra.core.context import Context, InfraError
from pharma_load.config import FabricSqlSettings
from pharma_load.dialects import DatabricksDialect
from pharma_load.engines import DbApiEngine, EngineError, SqlEngine, connect_fabric
from pharma_load.fabric_target import verify_fabric_sql_target

Connect = Callable[[Mapping[str, str]], AbstractContextManager[SqlEngine]]


@contextmanager
def fabric_sql(env: Mapping[str, str]) -> Iterator[SqlEngine]:
    """The Lakehouse SQL analytics endpoint, signed in with DefaultAzureCredential.

    ``az login`` is enough. Needs FABRIC_SQL_ENDPOINT and FABRIC_LAKEHOUSE_NAME.
    """
    import mssql_python
    from azure.core.exceptions import ClientAuthenticationError

    settings = FabricSqlSettings.from_env(env)
    database = env["FABRIC_LAKEHOUSE_NAME"]
    verify_fabric_sql_target(env, database, settings.sql_endpoint)
    with ExitStack() as stack:
        try:
            engine = stack.enter_context(connect_fabric(settings, database))
        except (mssql_python.Error, ClientAuthenticationError) as err:
            raise InfraError(
                f"Could not connect to {settings.sql_endpoint}: {err}"
            ) from err
        yield engine


@contextmanager
def databricks_sql(env: Mapping[str, str]) -> Iterator[SqlEngine]:
    """The SQL warehouse DATABRICKS_WAREHOUSE_ID, with Databricks unified auth.

    The profile comes from DATABRICKS_CONFIG_PROFILE, or the host and auth
    variables from the environment, as with the Databricks CLI.
    """
    from databricks import sql
    from databricks.sdk.core import Config
    from databricks.sdk.errors.base import DatabricksError

    try:
        config = Config(
            profile=env.get("DATABRICKS_CONFIG_PROFILE") or None,
            host=env.get("DATABRICKS_HOST") or None,
        )
        hostname = urlparse(config.host or "").netloc or (config.host or "")
        connection = sql.connect(
            server_hostname=hostname,
            http_path=f"/sql/1.0/warehouses/{env['DATABRICKS_WAREHOUSE_ID']}",
            credentials_provider=lambda: config.authenticate,
            session_configuration={"TIMEZONE": "UTC"},
        )
    except (DatabricksError, ValueError, sql.exc.Error) as err:
        raise InfraError(f"Could not connect to the SQL warehouse: {err}") from err
    with closing(connection):
        yield DbApiEngine(connection, DatabricksDialect(), sql.exc.Error)


def scalar(ctx: Context, engine: SqlEngine, query: str) -> str:
    """The first cell of the first row as text, or ``error`` after a warning."""
    try:
        rows = engine.query(query)
    except EngineError as err:
        ctx.warn(f"Query failed: {err}")
        return "error"
    return str(rows[0][0]) if rows and rows[0] else ""
