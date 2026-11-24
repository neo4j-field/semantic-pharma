"""R2 item 13: platform failures end the run as infra, model mistakes stay tool errors.

Every case uses real exception classes from the drivers and fakes for the
connections, so nothing here touches a network.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import mssql_python
import pytest
from databricks.sdk import errors as sdk_errors
from databricks.sdk.config import Config as SdkConfig
from databricks.sql import exc as dbsql
from neo4j.exceptions import ConfigurationError, ServiceUnavailable, SessionExpired

from pharma_eval.agent import arm_adapters
from pharma_eval.agent.config import (
    ConfigError,
    HarnessConfig,
    Principal,
    load_harness_config,
    load_principals,
)
from pharma_eval.agent.fakes import ScriptedLLM, text_response, tool_response, tool_use
from pharma_eval.agent.genie import GenieAdapter, SdkGenieClient
from pharma_eval.agent.infra import (
    InfraError,
    error_text,
    infra_error,
    is_infra_failure,
)
from pharma_eval.agent.registry import ToolContext, ToolError, ToolRegistry, ToolSpec
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.agent.sql_backends import (
    DbApiBackend,
    SqlExecutionError,
    SqlTimeoutError,
    closing_backends,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, read_runs
from pharma_semantic.shared.tool_contract import Platform, ToolResult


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


GENIE_INPUT = {"question": "q", "role": "FIELD_SALES"}

INFRA = [
    pytest.param(dbsql.RequestError("retries ran out"), id="dbsql-request"),
    pytest.param(dbsql.InterfaceError("session closed"), id="dbsql-interface"),
    pytest.param(_mssql("Communication link failure", "08S01"), id="mssql-08S01"),
    pytest.param(_mssql("Connection timeout expired", "HYT01"), id="mssql-HYT01"),
    pytest.param(ServiceUnavailable("no route"), id="neo4j-unavailable"),
    pytest.param(SessionExpired("lost"), id="neo4j-session"),
    pytest.param(sdk_errors.TemporarilyUnavailable("503"), id="sdk-503"),
    pytest.param(sdk_errors.InternalError("500"), id="sdk-500"),
    pytest.param(sdk_errors.TooManyRequests("429"), id="sdk-429"),
    pytest.param(sdk_errors.ResourceExhausted("429 subclass"), id="sdk-429-sub"),
    pytest.param(ConnectionResetError("reset"), id="connection-reset"),
    pytest.param(_paused(), id="fabric-capacity-paused"),
    pytest.param(
        _raised_from(RuntimeError("wrapped"), _paused()), id="wrapped-capacity-paused"
    ),
    pytest.param(
        _raised_from(TimeoutError("retries timed out"), sdk_errors.DeadlineExceeded()),
        id="sdk-retry-timeout",
    ),
    pytest.param(
        _raised_from(
            RuntimeError("Exceeded max retry attempts"),
            sdk_errors.TooManyRequests("429"),
        ),
        id="sdk-retries-exhausted",
    ),
]

MODEL_MISTAKES = [
    pytest.param(dbsql.ServerOperationError("TABLE_OR_VIEW_NOT_FOUND"), id="dbsql"),
    pytest.param(dbsql.ProgrammingError("syntax error"), id="dbsql-programming"),
    pytest.param(_mssql("Syntax error or access violation", "42000"), id="mssql-42"),
    pytest.param(_mssql("Timeout expired", "HYT00"), id="mssql-statement-timeout"),
    pytest.param(
        mssql_python.ProgrammingError(
            "Syntax error or access violation",
            "[Microsoft][SQL Server]Incorrect syntax near 'this Fabric capacity is "
            "currently not active'.",
        ),
        id="mssql-sql-quotes-the-phrase",
    ),
    pytest.param(SqlExecutionError(PAUSED_DDBC), id="paused-text-not-from-driver"),
    pytest.param(sdk_errors.PermissionDenied("403"), id="sdk-403"),
    pytest.param(sdk_errors.NotFound("404"), id="sdk-404"),
    pytest.param(sdk_errors.BadRequest("400"), id="sdk-400"),
    pytest.param(ConfigurationError("bad config"), id="neo4j-config"),
    pytest.param(SqlExecutionError("only SELECT"), id="guard"),
    pytest.param(ValueError("bad input"), id="input"),
    pytest.param(
        _raised_from(RuntimeError("wrapped"), sdk_errors.PermissionDenied("403")),
        id="wrapped-403",
    ),
]


@pytest.mark.parametrize("exc", INFRA)
def test_platform_failures_are_infra(exc: Exception) -> None:
    assert is_infra_failure(exc)


@pytest.mark.parametrize("exc", MODEL_MISTAKES)
def test_model_mistakes_are_not_infra(exc: Exception) -> None:
    assert not is_infra_failure(exc)


# What the Databricks SDK raises when `databricks auth token` fails: the prefix, then
# the Go CLI's own message.
CLI = "cannot get access token: Error: "
TOKEN_URL = 'Post "https://adb-1.azuredatabricks.net/oidc/v1/token"'

CLI_NETWORK_FAILURES = [
    pytest.param(f"{TOKEN_URL}: dial tcp: lookup adb-1: no such host", id="dns"),
    pytest.param(f"{TOKEN_URL}: EOF", id="eof"),
    pytest.param(f"{TOKEN_URL}: unexpected EOF", id="unexpected-eof"),
    pytest.param(
        f"{TOKEN_URL}: write tcp 10.0.0.2:51234->20.1.2.3:443: write: broken pipe",
        id="broken-pipe",
    ),
    pytest.param(f"{TOKEN_URL}: http2: client connection lost", id="http2-lost"),
    pytest.param(
        "oauth2: cannot fetch token: 503 Service Unavailable\nResponse: upstream "
        "connect error",
        id="sign-in-server-503",
    ),
    pytest.param(
        "oauth2: cannot fetch token: 500 Internal Server Error\nResponse: {}",
        id="sign-in-server-500",
    ),
]

CLI_SIGN_IN_FAILURES = [
    pytest.param(
        "refresh token is invalid. Run `databricks auth login --profile operator`",
        id="expired-login",
    ),
    pytest.param(
        'oauth2: cannot fetch token: 400 Bad Request\nResponse: {"error":'
        '"invalid_grant"}',
        id="sign-in-server-400",
    ),
    pytest.param("profile operator not found in ~/.databrickscfg", id="no-profile"),
    # A profile name that starts with eof is not Go's io.EOF.
    pytest.param(
        "refresh token is invalid. Run `databricks auth login --profile: eof-prod`",
        id="profile-eof-prod",
    ),
    pytest.param('no login cache for "operator": eof-prod', id="quoted-eof-prod"),
]


@pytest.mark.parametrize("message", CLI_NETWORK_FAILURES)
def test_a_cli_token_refresh_that_lost_the_network_is_infra(message: str) -> None:
    assert is_infra_failure(OSError(CLI + message))


@pytest.mark.parametrize("message", CLI_SIGN_IN_FAILURES)
def test_a_cli_sign_in_failure_is_not_infra(message: str) -> None:
    assert not is_infra_failure(OSError(CLI + message))


def test_network_text_outside_a_cli_token_error_is_not_infra() -> None:
    assert not is_infra_failure(OSError("could not read the file: unexpected EOF"))
    assert not is_infra_failure(ValueError(CLI + f"{TOKEN_URL}: EOF"))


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


def test_databricks_network_error_is_infra_and_drops_the_connection(
    principal: Principal,
) -> None:
    connector = Connector(statement_error=dbsql.RequestError("connection reset"))
    backend = _databricks(connector)
    with pytest.raises(InfraError, match="databricks: RequestError: connection reset"):
        backend.execute("SELECT 1", principal, 10, 60)
    assert connector.made[0].closed
    assert backend._connections == {}


def test_databricks_sql_errors_stay_statement_errors(principal: Principal) -> None:
    bad_table = _databricks(
        Connector(statement_error=dbsql.ServerOperationError("TABLE_OR_VIEW_NOT_FOUND"))
    )
    with pytest.raises(SqlExecutionError, match="TABLE_OR_VIEW_NOT_FOUND"):
        bad_table.execute("SELECT * FROM nope", principal, 10, 60)
    slow = _databricks(
        Connector(statement_error=dbsql.ServerOperationError("Query timed out"))
    )
    with pytest.raises(SqlTimeoutError):
        slow.execute("SELECT 1", principal, 10, 60)


def test_databricks_connect_failures(principal: Principal) -> None:
    unreachable = _databricks(Connector(connect_error=dbsql.RequestError("no route")))
    with pytest.raises(InfraError, match="databricks connect"):
        unreachable.execute("SELECT 1", principal, 10, 60)
    throttled = _databricks(
        Connector(connect_error=sdk_errors.TooManyRequests("slow down"))
    )
    with pytest.raises(InfraError, match="TooManyRequests"):
        throttled.execute("SELECT 1", principal, 10, 60)
    denied = _databricks(Connector(connect_error=sdk_errors.PermissionDenied("403")))
    with pytest.raises(SqlExecutionError, match="could not connect"):
        denied.execute("SELECT 1", principal, 10, 60)


def test_fabric_link_failure_is_infra_and_statement_timeout_is_not(
    principal: Principal,
) -> None:
    link = _fabric(
        Connector(statement_error=_mssql("Communication link failure", "08S01"))
    )
    with pytest.raises(InfraError, match="fabric"):
        link.execute("SELECT 1", principal, 10, 60)
    timeout = _fabric(Connector(statement_error=_mssql("Timeout expired", "HYT00")))
    with pytest.raises(SqlTimeoutError):
        timeout.execute("SELECT 1", principal, 10, 60)
    denied = _fabric(
        Connector(statement_error=_mssql("Syntax error or access violation", "42000"))
    )
    with pytest.raises(SqlExecutionError):
        denied.execute("SELECT 1", principal, 10, 60)


def test_paused_fabric_capacity_is_infra_and_drops_the_connection(
    principal: Principal,
) -> None:
    at_connect = _fabric(Connector(connect_error=_paused()))
    with pytest.raises(InfraError, match="fabric connect: ProgrammingError"):
        at_connect.execute("SELECT 1", principal, 10, 60)
    connector = Connector(statement_error=_paused())
    mid_batch = _fabric(connector)
    with pytest.raises(InfraError, match="capacity is currently not active"):
        mid_batch.execute("SELECT 1", principal, 10, 60)
    assert connector.made[0].closed
    assert mid_batch._connections == {}


class RaisingGenieApi:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def start_conversation(self, **kwargs: Any) -> Any:
        raise self.error


def _genie(error: Exception) -> GenieAdapter:
    client = SdkGenieClient(SimpleNamespace(genie=RaisingGenieApi(error)))
    return GenieAdapter("space", lambda p: client)


def test_genie_platform_failures_are_infra(ctx: ToolContext) -> None:
    with pytest.raises(InfraError, match="genie: TemporarilyUnavailable"):
        _genie(sdk_errors.TemporarilyUnavailable("503")).handler(GENIE_INPUT, ctx)
    exhausted = _raised_from(
        TimeoutError("retries timed out"), sdk_errors.TooManyRequests("429")
    )
    with pytest.raises(InfraError, match="genie: TimeoutError"):
        _genie(exhausted).handler(GENIE_INPUT, ctx)


def test_genie_request_errors_stay_tool_errors(ctx: ToolContext) -> None:
    with pytest.raises(ToolError, match="Genie request failed"):
        _genie(sdk_errors.PermissionDenied("403")).handler(GENIE_INPUT, ctx)


class _SdkConfig:
    """Just enough of a databricks.sdk Config for its own debug formatting.

    A real Config with OAuth looks up the sign-in server over the network.
    """

    def __init__(self, **values: str) -> None:
        self.__dict__["values"] = values
        self.__dict__["debug_string"] = lambda: SdkConfig.debug_string(self)

    def __getattr__(self, name: str) -> Any:
        return self.__dict__["values"].get(name)


def _with_sdk_debug_info(message: str) -> str:
    """The message as the SDK sends it on a 401 or 403: with its config dump."""
    config = _SdkConfig(
        host="https://adb-1.2.azuredatabricks.net",
        client_id="sp-client-id",
        client_secret="sp-secret",
        profile="operator-profile",
        auth_type="oauth-m2m",
        warehouse_id="wh-1",
    )
    return SdkConfig.wrap_debug_info(config, message)  # type: ignore[arg-type]


SPACE_DENIED = (
    "Unable to get space [s1]. Caused by User u1 does not have read permission."
)


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        (SPACE_DENIED, SPACE_DENIED),
        ("request failed", "request failed."),
        ("Invalid access token.", "Invalid access token."),
    ],
)
def test_error_text_drops_the_sdk_config_dump(message: str, expected: str) -> None:
    sent = _with_sdk_debug_info(message)
    assert "Config: " in sent
    assert error_text(sdk_errors.PermissionDenied(sent)) == expected


def test_error_text_drops_an_env_only_dump() -> None:
    sent = "request failed. Env: DATABRICKS_HOST, DATABRICKS_CONFIG_PROFILE"
    assert error_text(sdk_errors.Unauthenticated(sent)) == "request failed."


def test_error_text_keeps_a_message_without_a_dump() -> None:
    assert error_text(ValueError("bad value: 3")) == "bad value: 3"


def test_genie_errors_hide_the_sdk_config_dump(ctx: ToolContext) -> None:
    denied = sdk_errors.PermissionDenied(_with_sdk_debug_info(SPACE_DENIED))
    with pytest.raises(ToolError) as caught:
        _genie(denied).handler(GENIE_INPUT, ctx)
    text = str(caught.value)
    assert SPACE_DENIED in text
    for leaked in ("Config:", "sp-client-id", "operator-profile", "adb-1.2"):
        assert leaked not in text


def test_infra_error_text_hides_the_sdk_config_dump() -> None:
    raised = OSError(
        _with_sdk_debug_info("cannot get access token: dial tcp: i/o timeout")
    )
    text = str(infra_error("genie connect", raised))
    assert (
        text
        == "genie connect: OSError: cannot get access token: dial tcp: i/o timeout."
    )


def test_sql_connect_errors_hide_the_sdk_config_dump(principal: Principal) -> None:
    denied = sdk_errors.PermissionDenied(_with_sdk_debug_info("Invalid access token."))
    backend = _databricks(Connector(connect_error=denied))
    with pytest.raises(SqlExecutionError) as caught:
        backend.execute("SELECT 1", principal, 10, 60)
    text = str(caught.value)
    assert text == f"could not connect as {principal.name}: Invalid access token."
    for leaked in ("Config:", "sp-client-id", "operator-profile", "adb-1.2"):
        assert leaked not in text


def test_sql_statement_errors_hide_the_sdk_config_dump(principal: Principal) -> None:
    raised = dbsql.ServerOperationError(_with_sdk_debug_info("TABLE_OR_VIEW_NOT_FOUND"))
    backend = _databricks(Connector(statement_error=raised))
    with pytest.raises(SqlExecutionError) as caught:
        backend.execute("SELECT * FROM nope", principal, 10, 60)
    assert str(caught.value) == "TABLE_OR_VIEW_NOT_FOUND."
    for leaked in ("Config:", "sp-client-id", "operator-profile", "adb-1.2"):
        assert leaked not in str(caught.value)


def test_neo4j_lost_connection_is_infra(
    ctx: ToolContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(tool_input: dict[str, Any]) -> ToolResult:
        raise ServiceUnavailable("no route to Aura")

    def misconfigured(tool_input: dict[str, Any]) -> ToolResult:
        raise ConfigurationError("bad option")

    monkeypatch.setattr(
        arm_adapters,
        "_neo_tools",
        {"list_tables": unavailable, "get_context": misconfigured},
    )
    with pytest.raises(InfraError, match="neo4j: ServiceUnavailable"):
        arm_adapters.neo_tool("list_tables")({}, ctx)
    with pytest.raises(ToolError, match="driver error"):
        arm_adapters.neo_tool("get_context")({}, ctx)


def test_registry_reports_tool_errors_and_passes_infra_through(
    ctx: ToolContext,
) -> None:
    def tool(tool_input: dict[str, Any], c: ToolContext) -> ToolResult:
        if tool_input["kind"] == "infra":
            raise InfraError("databricks: RequestError: reset")
        raise ToolError("bad SQL")

    registry = ToolRegistry()
    schema = {"type": "object", "properties": {"kind": {"type": "string"}}}
    registry.register(ToolSpec("probe", "probe", schema, tool))
    assert registry.dispatch("probe", {"kind": "model"}, ctx).error == "bad SQL"
    with pytest.raises(InfraError):
        registry.dispatch("probe", {"kind": "infra"}, ctx)


@dataclass
class FlakyTool:
    """Raises InfraError for the first `failures` calls, then answers."""

    failures: int
    calls: int = 0

    def __call__(self, tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        self.calls += 1
        if self.calls <= self.failures:
            raise InfraError("databricks: RequestError: connection reset")
        return ToolResult(result={"n": 1})


def _flaky_runner(
    root: Path, tmp_path: Path, tool: FlakyTool, llm: ScriptedLLM, retries: int
) -> Runner:
    registry = ToolRegistry()
    registry.register(ToolSpec("probe", "probe", {"type": "object"}, tool))
    return Runner(
        results_dir=tmp_path,
        harness=HarnessConfig(infra_retries=retries),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: registry},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=llm,  # type: ignore[arg-type]
        as_of="2026-10-01",
    )


def _spec(root: Path) -> RunSpec:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    return RunSpec("B1", Arm.WAREHOUSE, question, 2)


def test_runner_retries_infra_failures_and_records_each_attempt(
    root: Path, tmp_path: Path
) -> None:
    tool = FlakyTool(failures=1)
    llm = ScriptedLLM(
        [
            tool_response(tool_use("probe", {})),
            tool_response(tool_use("probe", {})),
            text_response("Done."),
        ]
    )
    runner = _flaky_runner(root, tmp_path, tool, llm, retries=2)
    seen: list[str | None] = []
    records = runner.run_all([_spec(root)], on_record=lambda r: seen.append(r.run_id))
    assert [r.run_id for r in records] == ["B1_W_Q1_r2", "B1_W_Q1_r2"]
    assert seen == ["B1_W_Q1_r2", "B1_W_Q1_r2"]
    first, second = records
    assert first.infra_error == "InfraError: databricks: RequestError: connection reset"
    assert second.infra_error is None
    assert second.replicate == first.replicate == 2
    assert first.transcript_path == "transcripts/B1_W_Q1_r2.json"
    assert second.transcript_path == "transcripts/B1_W_Q1_r2.attempt2.json"
    assert second.raw_path == "raw/B1_W_Q1_r2.attempt2.jsonl"
    attempts = [
        json.loads((tmp_path / r.transcript_path).read_text())["attempt"]
        for r in records
    ]
    assert attempts == [1, 2]
    assert len(read_runs(runner.runs_path)) == 2
    assert runner.failed_ids() == set()


def test_runner_stops_after_the_retry_budget(root: Path, tmp_path: Path) -> None:
    tool = FlakyTool(failures=10)
    llm = ScriptedLLM([tool_response(tool_use("probe", {}))] * 3)
    runner = _flaky_runner(root, tmp_path, tool, llm, retries=1)
    records = runner.run_all([_spec(root)])
    assert len(records) == 2
    assert all(r.infra_error for r in records)
    assert runner.failed_ids() == {"B1_W_Q1_r2"}
    # --rerun-infra numbers the next attempts after the ones already on disk.
    rerun = runner.run_all([_spec(root)], only_failed=True)
    assert [r.transcript_path for r in rerun] == [
        "transcripts/B1_W_Q1_r2.attempt3.json",
        "transcripts/B1_W_Q1_r2.attempt4.json",
    ]


def test_tool_errors_are_not_retried(root: Path, tmp_path: Path) -> None:
    def bad_sql(tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        raise ToolError("TABLE_OR_VIEW_NOT_FOUND")

    registry = ToolRegistry()
    registry.register(ToolSpec("probe", "probe", {"type": "object"}, bad_sql))
    llm = ScriptedLLM([tool_response(tool_use("probe", {})), text_response("Sorry.")])
    runner = _flaky_runner(root, tmp_path, FlakyTool(0), llm, retries=2)
    runner.registries[Arm.WAREHOUSE] = registry
    [record] = runner.run_all([_spec(root)])
    assert record.infra_error is None
    assert record.final_answer == "Sorry."


def test_infra_retries_config(root: Path, tmp_path: Path) -> None:
    assert load_harness_config(root / "eval/config/harness.yaml").infra_retries == 2
    path = tmp_path / "harness.yaml"
    path.write_text("infra_retries: -1\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="infra_retries"):
        load_harness_config(path)


# ------------------------------------------------------------ closing


@pytest.mark.parametrize(
    "error",
    [
        pytest.param(dbsql.OperationalError("socket closed"), id="driver-error"),
        pytest.param(OSError("socket closed"), id="non-driver-error"),
    ],
)
def test_a_connection_that_fails_to_close_does_not_stop_the_others(
    principal: Principal, caplog: pytest.LogCaptureFixture, error: Exception
) -> None:
    connector = Connector()
    backend = _databricks(connector)
    other = replace(principal, name="sp-test-other")
    for who in (principal, other):
        backend.execute("SELECT 1", who, 1, 30)
    first, second = connector.made
    # The backend closes the newest connection first, so that one fails.
    second.close_error = error
    with caplog.at_level(logging.WARNING, logger="pharma_eval.agent.sql_backends"):
        backend.close()
    assert first.closed
    assert f"connection for {other.name} failed: socket closed" in caplog.text
    # Nothing is left cached, so a later close does not try the broken one again.
    backend.close()


@dataclass
class _Closer:
    error: BaseException | None = None
    closed: bool = False

    def close(self) -> None:
        if self.error is not None:
            raise self.error
        self.closed = True


def test_a_backend_that_fails_to_close_keeps_the_real_error(
    caplog: pytest.LogCaptureFixture,
) -> None:
    broken = _Closer(OSError("network is unreachable"))
    fabric = _Closer()
    backends = {Platform.DATABRICKS: broken, Platform.FABRIC: fabric}
    with (
        caplog.at_level(logging.WARNING, logger="pharma_eval.agent.sql_backends"),
        pytest.raises(ConfigError, match="the real error"),
        closing_backends(backends),
    ):
        raise ConfigError("the real error")
    assert fabric.closed
    assert "closing the databricks backend failed" in caplog.text


def test_a_backend_that_fails_to_close_after_a_clean_run_is_only_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    fabric = _Closer()
    backends = {Platform.DATABRICKS: _Closer(OSError("reset")), Platform.FABRIC: fabric}
    with (
        caplog.at_level(logging.WARNING, logger="pharma_eval.agent.sql_backends"),
        closing_backends(backends),
    ):
        pass
    assert fabric.closed
    assert "closing the databricks backend failed" in caplog.text
