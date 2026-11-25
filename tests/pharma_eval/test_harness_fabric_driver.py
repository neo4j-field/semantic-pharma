"""Fabric SQL driver preflight and backend cleanup."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent import cli
from pharma_eval.agent.config import (
    ConfigError,
    FabricAuth,
    HarnessConfig,
    Principal,
    load_principals,
)
from pharma_eval.agent.fakes import (
    FakeSqlBackend,
)
from pharma_eval.agent.infra import InfraError
from pharma_eval.agent.llm import AnthropicMessagesClient
from pharma_eval.agent.sql_backends import (
    FABRIC_CHECK_SQL,
    OPENSSL_MISSING,
    DbApiBackend,
    check_fabric_connection,
)
from pharma_eval.records import Role
from pharma_semantic.shared.tool_contract import Platform

from ._harness_fakes import ENDPOINT_NAMES, HOST, SECRET, _run_args, _with_auth
from ._harness_fakes import no_credentials as no_credentials
from ._harness_fakes import prepared_harness as prepared_harness

OPENSSL_DRIVER_TEXT = (
    "Driver Error: Client unable to establish connection; DDBC Error: "
    f"[Microsoft]SSL Provider: [{OPENSSL_MISSING}, make sure OpenSSL 1.0, 1.1, "
    "or 3.0 is installed]"
)


class _DriverError(Exception):
    """Stands in for mssql_python.Error."""


def _fabric_principal(root: Path) -> Principal:
    return load_principals(root / "eval/config/principals.yaml")[Role.SUPPLY_PLANNER]


def test_driver_check_runs_one_select_as_the_given_principal(root: Path) -> None:
    backend = FakeSqlBackend(Platform.FABRIC)
    principal = _fabric_principal(root)
    check_fabric_connection(backend, principal)
    assert backend.calls == [(principal.name, FABRIC_CHECK_SQL)]


def _openssl_connect(principal: Principal, timeout_s: int) -> Any:
    raise _DriverError(OPENSSL_DRIVER_TEXT)


class _InfraBackend:
    """Raises the OpenSSL failure as InfraError, the way the live driver did."""

    platform = Platform.FABRIC

    def execute(
        self, sql: str, principal: Principal, max_rows: int, timeout_s: int
    ) -> Any:
        try:
            raise _DriverError(OPENSSL_DRIVER_TEXT)
        except _DriverError as exc:
            raise InfraError(f"fabric connect: OperationalError: {exc}") from exc


@pytest.mark.parametrize("as_infra", [False, True])
def test_driver_check_stops_when_openssl_cannot_load(
    root: Path, as_infra: bool
) -> None:
    backend: Any = (
        _InfraBackend()
        if as_infra
        else DbApiBackend(
            platform=Platform.FABRIC,
            connect=_openssl_connect,
            driver_errors=(_DriverError,),
        )
    )
    with pytest.raises(ConfigError) as exc:
        check_fabric_connection(backend, _fabric_principal(root))
    message = str(exc.value)
    assert "`direnv exec . uv run pharma-eval ...`" in message
    assert "openssl@3" in message
    assert "\N{EM DASH}" not in message


def test_driver_check_stops_when_the_capacity_is_paused(root: Path) -> None:
    import mssql_python

    paused = mssql_python.ProgrammingError(
        "Syntax error or access violation",
        "[Microsoft][SQL Server]Unable to complete the action because this Fabric "
        "capacity is currently not active.",
    )

    def connect(principal: Principal, timeout_s: int) -> Any:
        raise paused

    backend = DbApiBackend(
        platform=Platform.FABRIC, connect=connect, driver_errors=(mssql_python.Error,)
    )
    with pytest.raises(ConfigError) as exc:
        check_fabric_connection(backend, _fabric_principal(root))
    message = str(exc.value)
    assert "`uv run pharma-infra fabric capacity resume`" in message
    assert "\N{EM DASH}" not in message


def test_driver_check_logs_any_other_failure_and_goes_on(
    root: Path, caplog: pytest.LogCaptureFixture
) -> None:
    backend = FakeSqlBackend(Platform.FABRIC, fail_with="Login failed for user")
    with caplog.at_level("WARNING"):
        check_fabric_connection(backend, _fabric_principal(root))
    assert "Login failed for user" in caplog.text
    assert len(backend.calls) == 1


def test_cmd_run_stops_before_the_first_run_when_openssl_cannot_load(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
    prepared_harness: HarnessConfig,
) -> None:
    harness = _with_auth(prepared_harness, FabricAuth.AZURE_CLI)
    monkeypatch.setattr(cli, "load_harness_config", lambda path: harness)
    for key in {k for p in no_credentials.values() for k in p.credential_keys}:
        monkeypatch.setenv(key, SECRET)
    for name in ENDPOINT_NAMES:
        monkeypatch.setenv(name, SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setattr(cli, "probe_azure_cli_token", lambda: None)
    dbx = FakeSqlBackend(Platform.DATABRICKS)
    fabric = FakeSqlBackend(Platform.FABRIC, fail_with=OPENSSL_DRIVER_TEXT)
    monkeypatch.setattr(cli, "databricks_backend", lambda endpoint: dbx)
    monkeypatch.setattr(cli, "fabric_backend", lambda *args: fabric)
    monkeypatch.setattr(
        AnthropicMessagesClient, "for_gateway", lambda *args, **kwargs: object()
    )

    def runner(**kwargs: object) -> None:
        raise AssertionError("the runs started after the driver check failed")

    monkeypatch.setattr(cli, "Runner", runner)
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError, match="direnv exec"):
        cli.cmd_run(args)
    assert [sql for _, sql in fabric.calls] == [FABRIC_CHECK_SQL]


@dataclass
class _ClosingBackend(FakeSqlBackend):
    closed: bool = False

    def close(self) -> None:
        self.closed = True


def test_cmd_run_closes_the_backends_when_sign_in_fails(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
    prepared_harness: HarnessConfig,
) -> None:
    harness = _with_auth(prepared_harness, FabricAuth.AZURE_CLI)
    monkeypatch.setattr(cli, "load_harness_config", lambda path: harness)
    for key in {k for p in no_credentials.values() for k in p.credential_keys}:
        monkeypatch.setenv(key, SECRET)
    for name in ENDPOINT_NAMES:
        monkeypatch.setenv(name, SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setattr(cli, "probe_azure_cli_token", lambda: None)
    dbx = _ClosingBackend(Platform.DATABRICKS)
    fabric = _ClosingBackend(Platform.FABRIC)
    monkeypatch.setattr(cli, "databricks_backend", lambda endpoint: dbx)
    monkeypatch.setattr(cli, "fabric_backend", lambda *args: fabric)

    def signed_out(*args: object, **kwargs: object) -> object:
        raise ConfigError("Databricks profile operator cannot be used")

    monkeypatch.setattr(AnthropicMessagesClient, "for_gateway", signed_out)
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError, match="cannot be used"):
        cli.cmd_run(args)
    assert dbx.closed
    assert fabric.closed
