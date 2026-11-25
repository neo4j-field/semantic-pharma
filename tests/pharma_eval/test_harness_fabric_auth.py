"""Fabric credentials, token preflight, and run metadata."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pharma_eval.agent import cli
from pharma_eval.agent.config import (
    ConfigError,
    FabricAuth,
    HarnessConfig,
    Principal,
    Service,
    load_harness_config,
    load_principals,
    needed_env,
    parse_fabric_auth,
    require_environment,
)
from pharma_eval.agent.fakes import (
    ScriptedLLM,
    text_response,
)
from pharma_eval.agent.registry import ToolRegistry
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.agent.sql_backends import (
    FABRIC_SCOPE,
    fabric_backend,
    probe_azure_cli_token,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import SCORES_COLUMNS, Arm, Role, RunRecord, read_runs

from ._harness_fakes import (
    DBX_PATH,
    ENDPOINT_NAMES,
    ENDPOINTS,
    EVERY_ROLE,
    HOST,
    SECRET,
    _harness,
    _keys_of,
    _PassedCheckError,
    _run_args,
    _with_auth,
)
from ._harness_fakes import no_credentials as no_credentials
from ._harness_fakes import prepared_harness as prepared_harness

FABRIC_ROLE_KEYS = {
    "AZURE_TENANT_ID",
    *(f"PHARMA_FABRIC_{role.value}_CLIENT_ID" for role in Role),
    *(f"PHARMA_FABRIC_{role.value}_CLIENT_SECRET" for role in Role),
}


def test_fabric_auth_parses_both_modes_and_defaults_to_service_principal(
    root: Path, tmp_path: Path
) -> None:
    assert parse_fabric_auth(None) is FabricAuth.SERVICE_PRINCIPAL
    assert parse_fabric_auth("azure_cli") is FabricAuth.AZURE_CLI
    assert parse_fabric_auth("service_principal") is FabricAuth.SERVICE_PRINCIPAL
    assert HarnessConfig().fabric_auth is FabricAuth.SERVICE_PRINCIPAL
    committed = load_harness_config(root / "eval/config/harness.yaml")
    assert committed.fabric_auth is FabricAuth.AZURE_CLI
    path = tmp_path / "harness.yaml"
    path.write_text("fabric:\n  server_env: F\n  database: D\n", encoding="utf-8")
    assert load_harness_config(path).fabric_auth is FabricAuth.SERVICE_PRINCIPAL


def test_an_unknown_fabric_auth_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="azure_cli, service_principal"):
        parse_fabric_auth("managed_identity")
    path = tmp_path / "harness.yaml"
    path.write_text("fabric:\n  auth: managed_identity\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"fabric\.auth is 'managed_identity'"):
        load_harness_config(path)


def test_needed_env_follows_the_fabric_auth(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    needs = {Service.FABRIC_SQL: EVERY_ROLE}
    cli_mode = needed_env(needs, principals, _harness(root, FabricAuth.AZURE_CLI))
    assert cli_mode == [("FABRIC_SQL_ENDPOINT",)]
    sp_mode = needed_env(needs, principals, _harness(root))
    assert sp_mode[0] == ("FABRIC_SQL_ENDPOINT",)
    assert {key for (key,) in sp_mode[1:]} == FABRIC_ROLE_KEYS
    # In azure_cli mode the endpoint alone meets the check.
    harness = _harness(root, FabricAuth.AZURE_CLI)
    require_environment(needs, principals, harness, ENDPOINTS)
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, harness, {})
    assert _keys_of(str(exc.value)) == {"FABRIC_SQL_ENDPOINT"}


def test_azure_cli_mode_needs_no_fabric_block(root: Path, principal: Principal) -> None:
    needs = {Service.FABRIC_SQL: frozenset({principal.role})}
    harness = _harness(root, FabricAuth.AZURE_CLI)
    assert needed_env(needs, {principal.role: principal}, harness) == [
        ("FABRIC_SQL_ENDPOINT",)
    ]


@pytest.fixture
def fake_mssql(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """mssql_python.connect replaced by a recorder. No connection is opened."""
    import mssql_python

    calls: list[dict[str, Any]] = []

    def connect(connection_string: str, **kwargs: Any) -> SimpleNamespace:
        calls.append({"connection_string": connection_string, **kwargs})
        return SimpleNamespace()

    monkeypatch.setattr(mssql_python, "connect", connect)
    return calls


def test_fabric_backend_signs_in_with_the_az_login_in_azure_cli_mode(
    root: Path, fake_mssql: list[dict[str, Any]]
) -> None:
    from azure.identity import AzureCliCredential

    principals = load_principals(root / "eval/config/principals.yaml")
    backend = fabric_backend("server", "db", FabricAuth.AZURE_CLI)
    # No PHARMA_FABRIC_* key is set, and none is read.
    backend.connect(principals[Role.FIELD_SALES], 30)
    backend.connect(principals[Role.SUPPLY_PLANNER], 30)
    first, second = (call["token_provider"] for call in fake_mssql)
    assert isinstance(first, AzureCliCredential)
    assert first is second


def test_fabric_backend_signs_in_as_the_role_in_service_principal_mode(
    root: Path, fake_mssql: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    from azure.identity import ClientSecretCredential

    principals = load_principals(root / "eval/config/principals.yaml")
    role = principals[Role.FIELD_SALES]
    assert role.fabric is not None
    monkeypatch.setenv(role.fabric.tenant_id_key, "tenant-id")
    monkeypatch.setenv(role.fabric.client_id_key, "client-id")
    monkeypatch.setenv(role.fabric.client_secret_key, SECRET)
    for backend in (
        fabric_backend("server", "db"),
        fabric_backend("server", "db", FabricAuth.SERVICE_PRINCIPAL),
    ):
        backend.connect(role, 30)
    assert len(fake_mssql) == 2
    assert all(
        isinstance(call["token_provider"], ClientSecretCredential)
        for call in fake_mssql
    )
    no_block = Principal(role=Role.FIELD_SALES, name="sp-without-fabric")
    with pytest.raises(ConfigError, match="no Fabric credentials"):
        fabric_backend("server", "db").connect(no_block, 30)


class _FakeCliCredential:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.scopes: list[str] = []

    def get_token(self, *scopes: str) -> Any:
        self.scopes += scopes
        if self.error is not None:
            raise self.error
        return SimpleNamespace(token=SECRET, expires_on=0)


def test_token_probe_asks_for_the_fabric_scope() -> None:
    credential = _FakeCliCredential()
    probe_azure_cli_token(credential)
    assert credential.scopes == [FABRIC_SCOPE]


@pytest.mark.parametrize("unavailable", [True, False])
def test_token_probe_failure_names_az_login_without_a_secret(
    unavailable: bool,
) -> None:
    from azure.core.exceptions import ClientAuthenticationError
    from azure.identity import CredentialUnavailableError

    error = (
        CredentialUnavailableError(f"az said {SECRET}")
        if unavailable
        else ClientAuthenticationError(f"token {SECRET} refused")
    )
    with pytest.raises(ConfigError) as exc:
        probe_azure_cli_token(_FakeCliCredential(error))
    message = str(exc.value)
    assert "`az login`" in message
    assert SECRET not in message


@pytest.mark.parametrize(
    ("auth", "service", "warned"),
    [
        (FabricAuth.AZURE_CLI, Service.FABRIC_SQL, True),
        (FabricAuth.AZURE_CLI, Service.NEO4J, False),
        (FabricAuth.SERVICE_PRINCIPAL, Service.FABRIC_SQL, False),
    ],
)
def test_azure_cli_warning_prints_only_when_fabric_runs_as_the_az_login(
    root: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    auth: FabricAuth,
    service: Service,
    warned: bool,
) -> None:
    probes: list[None] = []
    monkeypatch.setattr(cli, "probe_azure_cli_token", lambda: probes.append(None))
    cli.check_fabric_sign_in({service: EVERY_ROLE}, _harness(root, auth))
    captured = capsys.readouterr()
    assert captured.out == ""
    if warned:
        assert captured.err == cli.AZURE_CLI_WARNING + "\n"
        assert "az login" in captured.err
        assert "\N{EM DASH}" not in captured.err
        assert len(probes) == 1
    else:
        assert captured.err == ""
        assert probes == []


def test_cmd_run_arm_w_in_azure_cli_mode_needs_no_fabric_keys(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
    prepared_harness: HarnessConfig,
) -> None:
    harness = _with_auth(prepared_harness, FabricAuth.AZURE_CLI)
    monkeypatch.setattr(cli, "load_harness_config", lambda path: harness)
    role = load_questions(root / "eval/questions/questions.yaml").by_id("Q1").role
    dbx = no_credentials[role].databricks
    assert dbx is not None
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    assert _keys_of(str(exc.value)) == {*dbx.keys} | {
        "DATABRICKS_HOST",
        DBX_PATH,
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }
    # With only the Databricks keys, the endpoints and the profile set, the run
    # probes the az login and then goes on to build its backends.
    for key in {
        *dbx.keys,
        "DATABRICKS_WAREHOUSE_ID",
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }:
        monkeypatch.setenv(key, SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    steps: list[str] = []
    monkeypatch.setattr(cli, "probe_azure_cli_token", lambda: steps.append("probe"))

    def passed_the_check(endpoint: object) -> None:
        steps.append("backend")
        raise _PassedCheckError

    monkeypatch.setattr(cli, "databricks_backend", passed_the_check)
    with pytest.raises(_PassedCheckError):
        cli.cmd_run(args)
    assert steps == ["probe", "backend"]


def test_cmd_run_stops_before_any_backend_when_the_probe_fails(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
    prepared_harness: HarnessConfig,
) -> None:
    from azure.identity import CredentialUnavailableError

    harness = _with_auth(prepared_harness, FabricAuth.AZURE_CLI)
    monkeypatch.setattr(cli, "load_harness_config", lambda path: harness)
    for key in {k for p in no_credentials.values() for k in p.credential_keys}:
        monkeypatch.setenv(key, SECRET)
    for name in ENDPOINT_NAMES:
        monkeypatch.setenv(name, SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    failing = _FakeCliCredential(CredentialUnavailableError("not logged in"))
    monkeypatch.setattr(
        cli, "probe_azure_cli_token", lambda: probe_azure_cli_token(failing)
    )

    def built(*args: object) -> None:
        raise AssertionError("a backend was built before the probe")

    monkeypatch.setattr(cli, "databricks_backend", built)
    monkeypatch.setattr(cli, "fabric_backend", built)
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError, match="az login"):
        cli.cmd_run(args)


def _auth_runner(root: Path, tmp_path: Path, auth: FabricAuth) -> Runner:
    return Runner(
        results_dir=tmp_path,
        harness=_with_auth(HarnessConfig(), auth),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: ToolRegistry()},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=ScriptedLLM([text_response("Done.")]),
        as_of="2026-10-01",
    )


@pytest.mark.parametrize("auth", list(FabricAuth))
def test_runner_records_the_fabric_auth(
    root: Path, tmp_path: Path, auth: FabricAuth
) -> None:
    runner = _auth_runner(root, tmp_path, auth)
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    assert record.fabric_auth == auth.value
    assert json.loads(record.to_json())["fabric_auth"] == auth.value
    assert read_runs(runner.runs_path) == [record]


def test_old_records_read_as_service_principal(root: Path, tmp_path: Path) -> None:
    runner = _auth_runner(root, tmp_path, FabricAuth.AZURE_CLI)
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    old = json.loads(record.to_json())
    del old["fabric_auth"]
    assert RunRecord.from_dict(old).fabric_auth == FabricAuth.SERVICE_PRINCIPAL
    assert "fabric_auth" not in SCORES_COLUMNS
