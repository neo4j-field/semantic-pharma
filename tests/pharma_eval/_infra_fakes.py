"""Driver errors and fake database connections for failure tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import mssql_python
from databricks.sdk import errors as sdk_errors
from databricks.sql import exc as dbsql

from pharma_eval.agent.config import (
    ConfigError,
    Principal,
)
from pharma_eval.agent.sql_backends import (
    DbApiBackend,
)
from pharma_semantic.shared.tool_contract import Platform


def _mssql(driver_error: str, sqlstate: str) -> mssql_python.Error:
    return mssql_python.OperationalError(driver_error, f"[{sqlstate}] fake")


# The exact error the driver gave on 2026-11-24 while the Fabric capacity was paused.
PAUSED_DDBC = (
    "[Microsoft][SQL Server]Unable to complete the action because this Fabric "
    "capacity is currently not active. Contact the capacity administrator for help. "
    "(https://learn.microsoft.com/fabric/data-warehouse/pause-resume)"
)


def _paused() -> mssql_python.Error:
    return mssql_python.ProgrammingError(
        "Syntax error or access violation", PAUSED_DDBC
    )


def _raised_from(outer: Exception, cause: Exception) -> Exception:
    try:
        raise outer from cause
    except Exception as exc:
        return exc


@dataclass
class FakeCursor:
    error: BaseException | None

    def execute(self, sql: str) -> None:
        if self.error is not None:
            raise self.error

    def fetchmany(self, size: int) -> list[Any]:
        return []

    @property
    def description(self) -> list[tuple[str]]:
        return [("n",)]

    def close(self) -> None:
        return None


@dataclass
class FakeConnection:
    error: BaseException | None
    closed: bool = False
    close_error: BaseException | None = None

    def cursor(self) -> FakeCursor:
        return FakeCursor(self.error)

    def close(self) -> None:
        if self.close_error is not None:
            raise self.close_error
        self.closed = True


@dataclass
class Connector:
    """Connects with an error queued for each statement, or fails to connect."""

    statement_error: BaseException | None = None
    connect_error: BaseException | None = None
    made: list[FakeConnection] = field(default_factory=list)

    def __call__(self, principal: Principal, timeout_s: int) -> FakeConnection:
        if self.connect_error is not None:
            raise self.connect_error
        conn = FakeConnection(self.statement_error)
        self.made.append(conn)
        return conn


def _databricks(connector: Connector) -> DbApiBackend:
    return DbApiBackend(
        platform=Platform.DATABRICKS,
        connect=connector,
        driver_errors=(dbsql.Error,),
        connect_errors=(ConfigError, sdk_errors.DatabricksError),
        connection_errors=(dbsql.InterfaceError, dbsql.OperationalError),
    )


def _fabric(connector: Connector) -> DbApiBackend:
    return DbApiBackend(
        platform=Platform.FABRIC,
        connect=connector,
        driver_errors=(mssql_python.Error,),
        connect_errors=(ConfigError,),
        connection_errors=(mssql_python.InterfaceError, mssql_python.OperationalError),
    )
