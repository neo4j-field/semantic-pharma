"""Databricks SDK clients and SQL statements for the infra commands.

The admin signs in with ``databricks auth login``. The workspace client uses
DATABRICKS_CONFIG_PROFILE (or DATABRICKS_HOST and the SDK's own variables).
The account client uses DATABRICKS_ACCOUNT_PROFILE. Its host and account id
come from that profile, so a workspace DATABRICKS_HOST in the environment does
not leak into account calls.

``run_sql`` runs one statement on a SQL warehouse through the Statement
Execution API. It waits 50 seconds, then polls every 3 seconds.

``role_workspace_client`` signs in as one role's service principal.
"""

from __future__ import annotations

import configparser
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pharma_infra.core.context import Context, InfraConfigError, InfraError

if TYPE_CHECKING:
    from databricks.sdk import AccountClient, WorkspaceClient

WAIT_TIMEOUT = "50s"
POLL_S = 3.0
MAX_POLLS = 200

Rows = list[list[Any]]

RoleClientFactory = Callable[[str, str, str], "WorkspaceClient"]


def role_workspace_client(
    host: str, client_id: str, client_secret: str
) -> WorkspaceClient:
    """A workspace client that signs in as one role's service principal.

    ``auth_type`` makes the SDK use these OAuth M2M credentials even when
    DATABRICKS_CONFIG_PROFILE or other auth settings are in the environment.
    """
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(
        host=host,
        client_id=client_id,
        client_secret=client_secret,
        auth_type="oauth-m2m",
    )


def config_file(env: Mapping[str, str]) -> Path:
    """The Databricks CLI config: DATABRICKS_CONFIG_FILE or ~/.databrickscfg."""
    return Path(env.get("DATABRICKS_CONFIG_FILE") or "~/.databrickscfg").expanduser()


def profile_section(env: Mapping[str, str], name: str) -> dict[str, str]:
    """One profile from the Databricks CLI config. Values stay in memory."""
    path = config_file(env)
    parser = configparser.ConfigParser(interpolation=None)
    parser.read(path)
    if not parser.has_section(name):
        raise InfraConfigError(
            f"{path} has no [{name}] profile. "
            f"Run: databricks auth login --profile {name}"
        )
    return dict(parser.items(name))


def workspace_client(env: Mapping[str, str]) -> WorkspaceClient:
    """The admin's workspace client from DATABRICKS_CONFIG_PROFILE."""
    from databricks.sdk import WorkspaceClient

    return WorkspaceClient(
        profile=env.get("DATABRICKS_CONFIG_PROFILE") or None,
        host=env.get("DATABRICKS_HOST") or None,
    )


def account_client(env: Mapping[str, str]) -> AccountClient:
    """The admin's account client from DATABRICKS_ACCOUNT_PROFILE."""
    from databricks.sdk import AccountClient

    name = env.get("DATABRICKS_ACCOUNT_PROFILE", "")
    if not name:
        raise InfraConfigError(
            "Set DATABRICKS_ACCOUNT_PROFILE in .env to an account-level profile"
        )
    section = profile_section(env, name)
    if not section.get("host") or not section.get("account_id"):
        raise InfraConfigError(f"Profile [{name}] needs host and account_id")
    return AccountClient(
        profile=name, host=section["host"], account_id=section["account_id"]
    )


def run_sql(
    ctx: Context,
    statement: str,
    *,
    warehouse_id: str,
    changes: bool = True,
    placeholder: Rows | None = None,
) -> Rows:
    """Run one statement and return its rows as text.

    ``changes=True`` marks DDL and grants: a dry run prints the statement and
    returns no rows. ``changes=False`` marks a read: a dry run returns
    ``placeholder``. A failed statement raises InfraError with its message.
    """
    from databricks.sdk.service.sql import (
        ExecuteStatementRequestOnWaitTimeout,
        StatementState,
    )

    label = f"SQL on warehouse {warehouse_id}: {' '.join(statement.split())}"
    ctx.log(f"+ {label}")
    if ctx.dry_run:
        return [] if changes else list(placeholder or [])
    api = ctx.workspace().statement_execution
    response = api.execute_statement(
        statement=statement,
        warehouse_id=warehouse_id,
        wait_timeout=WAIT_TIMEOUT,
        on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
    )
    statement_id = response.statement_id or ""
    waiting = {StatementState.PENDING, StatementState.RUNNING}
    for _ in range(MAX_POLLS):
        state = response.status.state if response.status else None
        if state not in waiting:
            break
        ctx.sleep(POLL_S)
        response = api.get_statement(statement_id)
    state = response.status.state if response.status else None
    if state in waiting:
        raise InfraError(
            f"SQL statement {statement_id} did not finish in "
            f"{MAX_POLLS * POLL_S:.0f} seconds of polling"
        )
    if state != StatementState.SUCCEEDED:
        error = response.status.error if response.status else None
        message = error.message if error and error.message else f"state {state}"
        raise InfraError(f"SQL statement {statement_id} failed: {message}")
    rows: Rows = list(response.result.data_array or []) if response.result else []
    chunks = response.manifest.total_chunk_count if response.manifest else None
    for index in range(1, chunks or 1):
        chunk = api.get_statement_result_chunk_n(statement_id, index)
        rows.extend(chunk.data_array or [])
    return rows
