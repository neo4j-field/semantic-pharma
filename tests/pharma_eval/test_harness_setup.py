"""Setup paths of pharma-eval run: credentials, endpoints, frozen inputs, the catalog
and the arm adapters. Temporary files and fakes only; nothing reaches a network."""

from __future__ import annotations

import json
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pharma_eval.agent import arm_adapters, cli
from pharma_eval.agent.base_tools import TableCatalog
from pharma_eval.agent.config import (
    BASE_TOOL_PLATFORMS,
    DATABRICKS_AUTH_TYPE,
    NEO4J_KEYS,
    ArmConfig,
    ArmToolConfig,
    ConfigError,
    DatabricksCredentials,
    DatabricksEndpoint,
    FabricAuth,
    FabricCredentials,
    HarnessConfig,
    Principal,
    Service,
    arm_services,
    load_arms_config,
    load_harness_config,
    load_principals,
    needed_env,
    normalize_host,
    parse_fabric_auth,
    require_environment,
    resolve_application_ids,
)
from pharma_eval.agent.fakes import (
    FakeSqlBackend,
    ScriptedLLM,
    text_response,
    tool_response,
    tool_use,
)
from pharma_eval.agent.infra import InfraError
from pharma_eval.agent.registry import ToolContext, ToolError, ToolRegistry, ToolSpec
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.agent.sql_backends import (
    FABRIC_CHECK_SQL,
    FABRIC_SCOPE,
    OPENSSL_MISSING,
    DbApiBackend,
    SqlExecutionError,
    check_fabric_connection,
    databricks_backend,
    fabric_backend,
    probe_azure_cli_token,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import SCORES_COLUMNS, Arm, Role, RunRecord, read_runs
from pharma_semantic.databricks import tools as dbx_tools
from pharma_semantic.shared.knowledge import unknown_role_error
from pharma_semantic.shared.tool_contract import Platform, ToolResult

SECRET = "s3cr3t-value-never-logged"


# ------------------------------------------------------------ credentials


HOST = "https://adb-1.azuredatabricks.net"
# Auth settings a developer's shell may export. The SDK reads each of them.
SDK_AUTH_ENV = (
    "DATABRICKS_CONFIG_PROFILE",
    "DATABRICKS_CONFIG_FILE",
    "DATABRICKS_HOST",
    "DATABRICKS_TOKEN",
    "DATABRICKS_CLIENT_ID",
    "DATABRICKS_CLIENT_SECRET",
    "DATABRICKS_AUTH_TYPE",
)


def _role_env(principals: dict[Role, Principal]) -> dict[str, str]:
    """A value for every credential key, named after the key."""
    return {
        key: f"value-of-{key}" for p in principals.values() for key in p.credential_keys
    }


@pytest.fixture
def offline_sdk(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A databricks-sdk Config that builds without a network or the user's files.

    Host metadata discovery and the OIDC lookup are the only network calls a
    Config makes before its first request. The returned path is an empty
    databrickscfg the test may fill.
    """
    from databricks.sdk.config import Config
    from databricks.sdk.oauth import OidcEndpoints

    for name in SDK_AUTH_ENV:
        monkeypatch.delenv(name, raising=False)
    config_file = tmp_path / "databrickscfg"
    config_file.write_text("", encoding="utf-8")
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(config_file))
    monkeypatch.setattr(Config, "_resolve_host_metadata", lambda self: None)
    endpoints = OidcEndpoints(
        authorization_endpoint=f"{HOST}/oidc/v1/authorize",
        token_endpoint=f"{HOST}/oidc/v1/token",
    )
    monkeypatch.setattr(
        Config, "databricks_oidc_endpoints", property(lambda self: endpoints)
    )
    return config_file


def test_principals_yaml_names_env_keys(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    assert set(principals) == set(Role)
    for role, p in principals.items():
        assert p.databricks == DatabricksCredentials(
            f"PHARMA_DBX_{role.value}_CLIENT_ID",
            f"PHARMA_DBX_{role.value}_CLIENT_SECRET",
        )
        assert p.fabric == FabricCredentials(
            "AZURE_TENANT_ID",
            f"PHARMA_FABRIC_{role.value}_CLIENT_ID",
            f"PHARMA_FABRIC_{role.value}_CLIENT_SECRET",
        )


def test_principals_yaml_rejects_a_partial_block(tmp_path: Path) -> None:
    path = tmp_path / "principals.yaml"
    path.write_text(
        "principals:\n  FIELD_SALES:\n    name: sp\n    databricks: {client_id: ID}\n",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="needs client_id and client_secret"):
        load_principals(path)


def test_databricks_sdk_config_from_env(offline_sdk: Path) -> None:
    creds = DatabricksCredentials("ROLE_ID", "ROLE_SECRET")
    env = {"ROLE_ID": "0000-app-id", "ROLE_SECRET": SECRET, "DATABRICKS_HOST": HOST}
    config = creds.sdk_config(env=env)
    assert config.host == HOST
    assert config.client_id == "0000-app-id"
    assert config.client_secret == SECRET
    assert config.auth_type == DATABRICKS_AUTH_TYPE == "oauth-m2m"
    assert creds.sdk_config("https://other.azuredatabricks.net", env).host == (
        "https://other.azuredatabricks.net"
    )
    assert creds.client_id({"ROLE_ID": " 0000-app-id\n"}) == "0000-app-id"


def test_databricks_sdk_config_reads_os_environ(
    offline_sdk: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ROLE_ID", "0000-app-id")
    monkeypatch.setenv("ROLE_SECRET", SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", "adb-1.azuredatabricks.net/")
    config = DatabricksCredentials("ROLE_ID", "ROLE_SECRET").sdk_config()
    assert config.host == HOST
    assert config.client_id == "0000-app-id"


def test_role_config_ignores_an_exported_admin_profile(
    offline_sdk: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from databricks.sdk.core import Config

    offline_sdk.write_text(
        f"[admin]\nhost = https://admin.azuredatabricks.net\ntoken = {SECRET}-pat\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", "admin")
    monkeypatch.setenv("DATABRICKS_TOKEN", f"{SECRET}-token")
    env = {"ROLE_ID": "0000-app-id", "ROLE_SECRET": SECRET}
    # The control: without auth_type, the exported profile breaks a role config.
    with pytest.raises(ValueError, match="more than one authorization method"):
        Config(host=HOST, client_id="0000-app-id", client_secret=SECRET)
    config = DatabricksCredentials("ROLE_ID", "ROLE_SECRET").sdk_config(HOST, env)
    assert config.auth_type == "oauth-m2m"
    assert config.host == HOST
    assert config.client_id == "0000-app-id"


def test_databricks_config_errors_hide_the_sdk_config_dump(
    offline_sdk: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import databricks.sdk.core

    def refuses(**kwargs: Any) -> Any:
        raise ValueError(
            "validate: more than one authorization method configured: oauth and pat."
            f" Config: host={HOST}, client_id=0000-app-id, profile=admin"
        )

    monkeypatch.setattr(databricks.sdk.core, "Config", refuses)
    env = {"ROLE_ID": "0000-app-id", "ROLE_SECRET": SECRET}
    with pytest.raises(ConfigError) as exc:
        DatabricksCredentials("ROLE_ID", "ROLE_SECRET").sdk_config(HOST, env)
    message = str(exc.value)
    assert message == (
        "Databricks config for ROLE_ID: validate: more than one authorization"
        " method configured: oauth and pat."
    )
    for leaked in ("Config:", "0000-app-id", "admin", "adb-1"):
        assert leaked not in message


def test_databricks_backend_pins_the_data_catalog(
    offline_sdk: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import databricks.sql

    seen: dict[str, Any] = {}

    def connect(**kwargs: Any) -> Any:
        seen.update(kwargs)
        return SimpleNamespace()

    monkeypatch.setattr(databricks.sql, "connect", connect)
    monkeypatch.setenv("ROLE_ID", "0000-app-id")
    monkeypatch.setenv("ROLE_SECRET", SECRET)
    principal = Principal(
        role=Role.FIELD_SALES,
        name="sp-field-sales",
        databricks=DatabricksCredentials("ROLE_ID", "ROLE_SECRET"),
    )
    endpoint = DatabricksEndpoint("adb-1.azuredatabricks.net", "/sql/1.0/warehouses/w")
    databricks_backend(endpoint).connect(principal, 60)
    assert seen["catalog"] == "pharma_demo"
    assert seen["session_configuration"] == {"STATEMENT_TIMEOUT": "60"}


def test_missing_databricks_keys_are_named_without_values(offline_sdk: Path) -> None:
    creds = DatabricksCredentials("ROLE_ID", "ROLE_SECRET")
    with pytest.raises(ConfigError) as exc:
        creds.sdk_config(env={"ROLE_SECRET": SECRET, "ROLE_ID": "  "})
    message = str(exc.value)
    assert "ROLE_ID, DATABRICKS_HOST" in message
    assert "ROLE_SECRET" not in message
    assert SECRET not in message
    assert ".env.sample" in message
    with pytest.raises(ConfigError, match="credentials not set: ROLE_ID"):
        creds.client_id({})


def test_fabric_credentials_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    creds = FabricCredentials("T", "C", "S")
    monkeypatch.setenv("T", "tenant")
    monkeypatch.setenv("C", "client")
    monkeypatch.setenv("S", SECRET)
    assert creds.values() == ("tenant", "client", SECRET)
    assert creds.values({"T": "t", "C": "c", "S": "s"}) == ("t", "c", "s")
    with pytest.raises(ConfigError, match="credentials not set: C, S") as exc:
        creds.values({"T": "tenant"})
    assert "fabric principals create" in str(exc.value)
    assert SECRET not in str(exc.value)


EVERY_ROLE = frozenset(Role)
EVERYTHING: dict[Service, frozenset[Role]] = dict.fromkeys(Service, EVERY_ROLE)
# The endpoint settings harness.yaml names, and the AI Gateway's sign-in profile,
# each with a value named after it.
ENDPOINT_NAMES = (
    "DATABRICKS_HOST",
    "DATABRICKS_HTTP_PATH",
    "DATABRICKS_WAREHOUSE_ID",
    "PHARMA_GENIE_SPACE_ID",
    "FABRIC_SQL_ENDPOINT",
    "DATABRICKS_CONFIG_PROFILE",
)
ENDPOINTS = {name: f"value-of-{name}" for name in ENDPOINT_NAMES}
DBX_PATH = "DATABRICKS_HTTP_PATH or DATABRICKS_WAREHOUSE_ID"


def _keys_of(message: str) -> set[str]:
    """The names a missing_credentials_error from require_environment lists."""
    prefix = "environment variables not set: "
    assert message.startswith(prefix)
    listed = message.removeprefix(prefix).split(". ", 1)[0]
    return set(listed.split(", "))


def _with_auth(harness: HarnessConfig, auth: FabricAuth) -> HarnessConfig:
    return replace(harness, fabric={**harness.fabric, "auth": auth.value})


def _harness(
    root: Path, auth: FabricAuth = FabricAuth.SERVICE_PRINCIPAL
) -> HarnessConfig:
    """harness.yaml in one Fabric sign-in mode. The credential tests below check
    service_principal mode, whatever the committed file sets."""
    return _with_auth(load_harness_config(root / "eval/config/harness.yaml"), auth)


def test_require_environment_names_every_missing_key(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    harness = _harness(root)
    env = (
        _role_env(principals)
        | ENDPOINTS
        | {key: f"value-of-{key}" for key in NEO4J_KEYS}
    )
    require_environment(EVERYTHING, principals, harness, env)
    for key in (
        "AZURE_TENANT_ID",
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
        "NEO4J_PASSWORD",
        "DATABRICKS_HOST",
        "FABRIC_SQL_ENDPOINT",
    ):
        del env[key]
    with pytest.raises(ConfigError) as exc:
        require_environment(EVERYTHING, principals, harness, env)
    message = str(exc.value)
    # Each service's endpoint, then its keys, in Service order.
    assert message.startswith(
        "environment variables not set: DATABRICKS_HOST, "
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET, FABRIC_SQL_ENDPOINT, "
        "AZURE_TENANT_ID, PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID, NEO4J_PASSWORD. "
    )
    assert "value-of-" not in message
    with pytest.raises(ConfigError) as empty:
        require_environment(EVERYTHING, principals, harness, {})
    keys = {k for p in principals.values() for k in p.credential_keys}
    assert len(keys) == 17
    assert _keys_of(str(empty.value)) == keys | set(NEO4J_KEYS) | {
        "DATABRICKS_HOST",
        DBX_PATH,
        "PHARMA_GENIE_SPACE_ID",
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }


def test_endpoints_are_required_only_for_needed_services(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    harness = _harness(root)
    creds = _role_env(principals) | {key: SECRET for key in NEO4J_KEYS}
    cases = {
        Service.DATABRICKS_SQL: {"DATABRICKS_HOST", DBX_PATH},
        Service.GENIE: {"DATABRICKS_HOST", "PHARMA_GENIE_SPACE_ID"},
        Service.FABRIC_SQL: {"FABRIC_SQL_ENDPOINT"},
        Service.NEO4J: None,
        Service.AI_GATEWAY: {"DATABRICKS_HOST", "DATABRICKS_CONFIG_PROFILE"},
    }
    for service, expected in cases.items():
        needs = {service: EVERY_ROLE}
        if expected is None:
            require_environment(needs, principals, harness, creds)
            continue
        with pytest.raises(ConfigError) as exc:
            require_environment(needs, principals, harness, creds)
        # Exactly this service's endpoint names, none of another service's.
        assert _keys_of(str(exc.value)) == expected, service
        require_environment(needs, principals, harness, creds | ENDPOINTS)


@pytest.mark.parametrize(
    "path", [{"DATABRICKS_HTTP_PATH": "/sql/x"}, {"DATABRICKS_WAREHOUSE_ID": "abc"}]
)
def test_either_warehouse_setting_meets_the_path(
    root: Path, path: dict[str, str]
) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    env = _role_env(principals) | {"DATABRICKS_HOST": HOST} | path
    needs = {Service.DATABRICKS_SQL: EVERY_ROLE}
    require_environment(needs, principals, _harness(root), env)
    # A blank value counts as unset, as it does for credentials.
    blank = {key: "  " for key in path}
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, _harness(root), env | blank)
    assert _keys_of(str(exc.value)) == {DBX_PATH}


def test_endpoint_names_follow_harness_yaml(root: Path) -> None:
    harness = replace(
        _harness(root),
        databricks={"host_env": "MY_HOST", "genie_space_id_env": "MY_SPACE"},
        fabric={"server_env": "MY_FABRIC", "database": "D"},
    )
    assert harness.endpoint_env(Service.GENIE) == (("MY_HOST",), ("MY_SPACE",))
    assert harness.endpoint_env(Service.DATABRICKS_SQL) == (
        ("MY_HOST",),
        ("DATABRICKS_HTTP_PATH", "DATABRICKS_WAREHOUSE_ID"),
    )
    assert harness.endpoint_env(Service.FABRIC_SQL) == (("MY_FABRIC",),)
    assert harness.endpoint_env(Service.NEO4J) == ()
    assert harness.endpoint_env(Service.AI_GATEWAY) == (("MY_HOST",),)


def test_resolve_application_ids(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    resolved = resolve_application_ids(principals, _role_env(principals))
    field_sales = resolved[Role.FIELD_SALES]
    assert field_sales.application_id == "value-of-PHARMA_DBX_FIELD_SALES_CLIENT_ID"
    assert field_sales.identities == (field_sales.application_id, field_sales.name)


def test_resolve_application_ids_reads_only_the_given_roles(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    env = {"PHARMA_DBX_FIELD_SALES_CLIENT_ID": "0000-app-id"}
    resolved = resolve_application_ids(principals, env, roles={Role.FIELD_SALES})
    assert resolved[Role.FIELD_SALES].application_id == "0000-app-id"
    assert resolved[Role.SUPPLY_PLANNER].application_id is None


# ------------------------------------------------------------ needed services


def _arms(root: Path) -> dict[Arm, ArmConfig]:
    return load_arms_config(root / "eval/config/arms.yaml")


def test_every_arm_reaches_both_sql_platforms_through_its_base_tools(
    root: Path,
) -> None:
    """The platform map: the base tools take any platform, and every arm has them."""
    assert frozenset(Platform) == BASE_TOOL_PLATFORMS
    sql = {Service.DATABRICKS_SQL, Service.FABRIC_SQL}
    arms = _arms(root)
    assert arm_services(arms[Arm.WAREHOUSE]) == sql
    assert arm_services(arms[Arm.DATABRICKS]) == sql | {Service.GENIE}
    assert arm_services(arms[Arm.NEO4J]) == sql | {Service.NEO4J}


def test_run_needs_signs_in_as_the_question_roles(root: Path) -> None:
    roles = {Role.FIELD_SALES}
    # Every run calls the model through the AI Gateway, which signs in as no role.
    assert cli.run_needs(_arms(root), [Arm.WAREHOUSE], roles) == {
        Service.AI_GATEWAY: frozenset(),
        Service.DATABRICKS_SQL: frozenset(roles),
        Service.FABRIC_SQL: frozenset(roles),
    }
    # Arm D's governance guard reads Unity Catalog as every principal.
    assert cli.run_needs(_arms(root), [Arm.DATABRICKS], roles) == {
        Service.AI_GATEWAY: frozenset(),
        Service.DATABRICKS_SQL: EVERY_ROLE,
        Service.FABRIC_SQL: frozenset(roles),
        Service.GENIE: frozenset(roles),
    }
    assert Service.NEO4J in cli.run_needs(_arms(root), [Arm.NEO4J], roles)


def test_unneeded_services_need_no_keys(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    dbx_only = {
        k: "x"
        for p in principals.values()
        if p.databricks is not None
        for k in p.databricks.keys
    }
    dbx_only |= ENDPOINTS
    harness = _harness(root)
    require_environment(
        {Service.DATABRICKS_SQL: EVERY_ROLE}, principals, harness, dbx_only
    )
    with pytest.raises(ConfigError, match="AZURE_TENANT_ID"):
        require_environment(
            {Service.FABRIC_SQL: EVERY_ROLE}, principals, harness, dbx_only
        )


def test_arm_d_without_fabric_keys_fails_and_lists_them(root: Path) -> None:
    """Arm D's base tools reach Fabric, so a run of arm D needs the Fabric keys of
    its question roles, and only those."""
    principals = load_principals(root / "eval/config/principals.yaml")
    needs = cli.run_needs(_arms(root), [Arm.DATABRICKS], {Role.SUPPLY_PLANNER})
    env = {
        k: SECRET
        for p in principals.values()
        if p.databricks is not None
        for k in p.databricks.keys
    } | {name: SECRET for name in ENDPOINT_NAMES if name != "FABRIC_SQL_ENDPOINT"}
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, _harness(root), env)
    message = str(exc.value)
    assert _keys_of(message) == {
        "FABRIC_SQL_ENDPOINT",
        "AZURE_TENANT_ID",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_SECRET",
    }
    assert SECRET not in message


def test_arm_n_lists_the_missing_neo4j_keys(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    needs = cli.run_needs(_arms(root), [Arm.NEO4J], {Role.FIELD_SALES})
    env = _role_env(principals) | ENDPOINTS | {"NEO4J_PASSWORD": SECRET}
    harness = _harness(root)
    with pytest.raises(ConfigError) as exc:
        require_environment(needs, principals, harness, env)
    message = str(exc.value)
    assert _keys_of(message) == {"NEO4J_URI", "NEO4J_USERNAME"}
    assert SECRET not in message
    assert "value-of-" not in message
    # Arms W and D never connect to Neo4j.
    no_neo = cli.run_needs(_arms(root), [Arm.WAREHOUSE, Arm.DATABRICKS], EVERY_ROLE)
    require_environment(no_neo, principals, harness, _role_env(principals) | ENDPOINTS)


@pytest.mark.parametrize("missing", NEO4J_KEYS)
def test_neo4j_keys_match_what_the_graph_settings_require(missing: str) -> None:
    env = {key: "x" for key in NEO4J_KEYS if key != missing}
    with pytest.raises(ConfigError, match=missing):
        arm_adapters.neo4j_settings(env)


def test_needed_services_follow_the_arms_config(root: Path, tmp_path: Path) -> None:
    path = tmp_path / "arms.yaml"
    path.write_text(
        "arms:\n"
        "  W:\n    prompt: warehouse\n    tools:\n"
        "      - {name: genie_ask, impl: genie}\n"
        "  D:\n    prompt: databricks\n    tools:\n"
        "      - {name: get_context, impl: stub}\n"
        "  N:\n    prompt: neo4j\n    tools: []\n",
        encoding="utf-8",
    )
    arms = load_arms_config(path)
    roles = {Role.COMP_ANALYST}
    assert Service.GENIE in cli.run_needs(arms, [Arm.WAREHOUSE], roles)
    assert Service.GENIE not in cli.run_needs(arms, [Arm.DATABRICKS], roles)
    # Arm N reads its catalog from Neo4j at start-up, with or without its tools.
    assert Service.NEO4J in cli.run_needs(arms, [Arm.NEO4J], roles)
    unknown = ArmConfig(
        Arm.WAREHOUSE, "warehouse", (ArmToolConfig("x", "py:some.module:factory"),)
    )
    with pytest.raises(ConfigError, match="TOOL_IMPL_SERVICES"):
        cli.run_needs({Arm.WAREHOUSE: unknown}, [Arm.WAREHOUSE], roles)


def test_a_principal_without_a_needed_block_is_named(
    root: Path, principal: Principal
) -> None:
    with pytest.raises(ConfigError, match=f"{principal.name} for the Fabric"):
        require_environment(
            {Service.FABRIC_SQL: frozenset({principal.role})},
            {principal.role: principal},
            _harness(root),
            {},
        )


class _PassedCheckError(Exception):
    """Raised where cmd_run would build its first backend."""


def _run_args(root: Path, tmp_path: Path, *extra: str) -> Any:
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"layer_snapshot": "abc"}), encoding="utf-8")
    return cli.build_parser().parse_args(
        [
            "run",
            "--batch",
            "B1",
            "--questions",
            str(root / "eval/questions/questions.yaml"),
            "--dbx-snapshot",
            str(snapshot),
            "--layer-snapshot",
            "D=abc",
            *extra,
        ]
    )


@pytest.fixture
def no_credentials(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> dict[Role, Principal]:
    """cmd_run up to its environment check: frozen inputs pass, and no endpoint
    setting or key is set."""
    principals = load_principals(root / "eval/config/principals.yaml")
    for key in {k for p in principals.values() for k in p.credential_keys}:
        monkeypatch.delenv(key, raising=False)
    for key in (*NEO4J_KEYS, *ENDPOINT_NAMES):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setattr(cli, "frozen_manifest_hash", lambda manifest, golden: "h1")
    catalog = tmp_path / "tables.json"
    catalog.write_text(json.dumps({"tables": []}), encoding="utf-8")
    harness = replace(_harness(root), table_catalog=str(catalog))
    monkeypatch.setattr(cli, "load_harness_config", lambda path: harness)
    return principals


def test_cmd_run_requires_only_what_the_run_uses(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
) -> None:
    """An arm W run of one question needs the two SQL endpoints, that role's keys
    and the AI Gateway profile, and nothing else: no Genie space and no Neo4j."""
    role = load_questions(root / "eval/questions/questions.yaml").by_id("Q1").role
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    keys = {*no_credentials[role].credential_keys}
    assert _keys_of(str(exc.value)) == keys | {
        "DATABRICKS_HOST",
        DBX_PATH,
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }
    # With them set, the check passes and the run goes on to build its backends.
    for key in keys | {
        "DATABRICKS_WAREHOUSE_ID",
        "FABRIC_SQL_ENDPOINT",
        "DATABRICKS_CONFIG_PROFILE",
    }:
        monkeypatch.setenv(key, SECRET)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)

    def passed_the_check(endpoint: object) -> None:
        raise _PassedCheckError

    monkeypatch.setattr(cli, "databricks_backend", passed_the_check)
    with pytest.raises(_PassedCheckError):
        cli.cmd_run(args)


HOLDOUT_IDS = [f"H{i}" for i in range(1, 7)]


def _holdout_key(root: Path) -> dict[str, Any]:
    """The committed holdout key, moved onto the fake data's manifest hash h1."""
    key: dict[str, Any] = json.loads(
        (root / "eval/golden/holdout_answers.json").read_text(encoding="utf-8")
    )
    key["manifest_hash"] = "h1"
    return key


def _holdout_run(
    root: Path, tmp_path: Path, key: dict[str, Any] | None, *extra: str
) -> Any:
    """Run args for arm W on Q1 plus a holdout file, with key as the holdout key.
    A key of None leaves no file at the --holdout-golden path. no_credentials
    makes the data's manifest hash h1."""
    path = tmp_path / "holdout_answers.json"
    if key is not None:
        path.write_text(json.dumps(key), encoding="utf-8")
    holdout = str(root / "eval/questions/holdout.yaml")
    return _run_args(
        root,
        tmp_path,
        *("--arms", "W", "--holdout-questions", holdout),
        *("--holdout-golden", str(path)),
        *extra,
    )


def test_cmd_run_accepts_the_committed_holdout_key(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    """The key check passes and the run reaches its env check."""
    args = _holdout_run(root, tmp_path, _holdout_key(root))
    with pytest.raises(ConfigError, match="DATABRICKS_CONFIG_PROFILE"):
        cli.cmd_run(args)


def test_cmd_run_refuses_a_holdout_key_from_other_data(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    key = {**_holdout_key(root), "manifest_hash": "h2"}
    args = _holdout_run(root, tmp_path, key)
    with pytest.raises(ConfigError, match="built from manifest hash h2"):
        cli.cmd_run(args)


def test_cmd_run_refuses_a_holdout_key_without_every_question(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    key = _holdout_key(root)
    del key["answers"]["H6"]
    args = _holdout_run(root, tmp_path, key)
    with pytest.raises(ConfigError, match=r"no key entry for \['H6'\]") as exc:
        cli.cmd_run(args)
    assert "Rebuild it with `pharma-data golden --holdout`." in str(exc.value)


def test_cmd_run_refuses_a_holdout_key_with_extra_ids(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    key = _holdout_key(root)
    key["answers"]["H7"] = key["answers"]["H1"]
    args = _holdout_run(root, tmp_path, key)
    with pytest.raises(
        ConfigError, match=r"\['H7'\] .*not in the question file"
    ) as exc:
        cli.cmd_run(args)
    assert "Rebuild it with `pharma-data golden --holdout`." in str(exc.value)


def test_cmd_run_refuses_a_missing_holdout_key(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    args = _holdout_run(root, tmp_path, None)
    with pytest.raises(ConfigError, match=r"holdout_answers\.json does not exist"):
        cli.cmd_run(args)


def test_cmd_run_refuses_a_holdout_key_with_no_answers(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    args = _holdout_run(root, tmp_path, {**_holdout_key(root), "answers": {}})
    with pytest.raises(ConfigError, match="answers: the key has no answers"):
        cli.cmd_run(args)


def test_cmd_run_refuses_a_holdout_key_without_a_version(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    key = _holdout_key(root)
    del key["version"]
    args = _holdout_run(root, tmp_path, key)
    with pytest.raises(ConfigError, match="version: missing"):
        cli.cmd_run(args)


def test_cmd_run_refuses_a_stale_holdout_key(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    """The holdout file was rewritten as version 3, but the key is still for 2."""
    text = (root / "eval/questions/holdout.yaml").read_text(encoding="utf-8")
    assert "\nversion: 2\n" in text
    rewritten = tmp_path / "holdout_v3.yaml"
    rewritten.write_text(text.replace("\nversion: 2\n", "\nversion: 3\n"))
    args = _holdout_run(root, tmp_path, _holdout_key(root))
    args.holdout_questions = [rewritten]
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    message = str(exc.value)
    assert "holdout version 2" in message
    assert f"{rewritten} is version 3" in message


def test_cmd_run_refuses_a_holdout_key_with_changed_check_text(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    key = _holdout_key(root)
    key["answers"]["H2"]["check"] = "an older rule"
    key["answers"]["H5"]["check"] += " (edited)"
    args = _holdout_run(root, tmp_path, key)
    with pytest.raises(ConfigError, match=r"check text differs .* \['H2', 'H5'\]"):
        cli.cmd_run(args)


def test_cmd_run_without_holdout_questions_skips_the_holdout_key(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    missing = tmp_path / "absent.json"
    args = _run_args(root, tmp_path, "--arms", "W", "--holdout-golden", str(missing))
    with pytest.raises(ConfigError, match="DATABRICKS_CONFIG_PROFILE"):
        cli.cmd_run(args)


def test_cmd_run_arm_n_lists_neo4j_keys(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    args = _run_args(root, tmp_path, "--arms", "N", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    listed = _keys_of(str(exc.value))
    assert set(NEO4J_KEYS) <= listed
    assert "PHARMA_GENIE_SPACE_ID" not in listed


def test_cmd_run_arm_d_lists_the_genie_space_without_values(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
) -> None:
    """Endpoint names go in the same error as the credentials, and a set value
    is never shown."""
    for name in ("DATABRICKS_HOST", "DATABRICKS_HTTP_PATH", "FABRIC_SQL_ENDPOINT"):
        monkeypatch.setenv(name, SECRET)
    args = _run_args(root, tmp_path, "--arms", "D", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    message = str(exc.value)
    listed = _keys_of(message)
    assert "PHARMA_GENIE_SPACE_ID" in listed
    assert {"DATABRICKS_HOST", DBX_PATH, "FABRIC_SQL_ENDPOINT"}.isdisjoint(listed)
    # Arm D's guard signs in to the warehouse as every role.
    every_dbx_key = {
        k
        for p in no_credentials.values()
        if p.databricks is not None
        for k in p.databricks.keys
    }
    assert every_dbx_key <= listed
    assert SECRET not in message


# ------------------------------------------------------------ endpoint


@pytest.mark.parametrize(
    "value",
    [
        "adb-1.azuredatabricks.net",
        "https://adb-1.azuredatabricks.net",
        "https://adb-1.azuredatabricks.net/",
        " HTTPS://adb-1.azuredatabricks.net ",
    ],
)
def test_normalize_host(value: str) -> None:
    assert normalize_host(value) == "adb-1.azuredatabricks.net"


def test_normalize_host_rejects_paths() -> None:
    with pytest.raises(ConfigError):
        normalize_host("https://adb-1.azuredatabricks.net/sql/1.0")


def test_http_path_falls_back_to_warehouse_id(root: Path) -> None:
    harness = load_harness_config(root / "eval/config/harness.yaml")
    host = "https://adb-1.azuredatabricks.net/"
    built = harness.databricks_endpoint(
        {"DATABRICKS_HOST": host, "DATABRICKS_WAREHOUSE_ID": "abc123"}
    )
    assert built.http_path == "/sql/1.0/warehouses/abc123"
    assert built.url == "https://adb-1.azuredatabricks.net"
    given = harness.databricks_endpoint(
        {
            "DATABRICKS_HOST": host,
            "DATABRICKS_HTTP_PATH": "/sql/1.0/warehouses/xyz",
            "DATABRICKS_WAREHOUSE_ID": "abc123",
        }
    )
    assert given.http_path == "/sql/1.0/warehouses/xyz"
    with pytest.raises(ConfigError, match="DATABRICKS_HTTP_PATH or"):
        harness.databricks_endpoint({"DATABRICKS_HOST": host})


# ------------------------------------------------------------ frozen inputs


def test_frozen_manifest_hash(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        cli, "load_manifest", lambda path: SimpleNamespace(manifest_hash="h1")
    )
    golden = tmp_path / "golden.json"
    golden.write_text(json.dumps({"manifest_hash": "h1"}), encoding="utf-8")
    assert cli.frozen_manifest_hash(tmp_path / "manifest.json", golden) == "h1"
    golden.write_text(json.dumps({"manifest_hash": "h2"}), encoding="utf-8")
    with pytest.raises(ConfigError, match="one seed"):
        cli.frozen_manifest_hash(tmp_path / "manifest.json", golden)


def test_frozen_manifest_hash_missing_manifest(tmp_path: Path) -> None:
    golden = tmp_path / "golden.json"
    golden.write_text(json.dumps({"manifest_hash": "h1"}), encoding="utf-8")
    with pytest.raises(ConfigError, match="does not exist"):
        cli.frozen_manifest_hash(tmp_path / "manifest.json", golden)


def test_check_layer_snapshots(tmp_path: Path) -> None:
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps({"layer_snapshot": "abc"}), encoding="utf-8")
    cli.check_layer_snapshots({}, [Arm.WAREHOUSE, Arm.NEO4J], snapshot)
    cli.check_layer_snapshots({Arm.DATABRICKS: "abc"}, [Arm.DATABRICKS], snapshot)
    with pytest.raises(ConfigError, match="needs --layer-snapshot"):
        cli.check_layer_snapshots({}, [Arm.DATABRICKS], snapshot)
    with pytest.raises(ConfigError, match="does not match"):
        cli.check_layer_snapshots({Arm.DATABRICKS: "zzz"}, [Arm.DATABRICKS], snapshot)


def test_load_question_files_marks_holdout_and_refuses_duplicates(
    root: Path,
) -> None:
    questions_file = root / "eval/questions/questions.yaml"
    holdout_file = root / "eval/questions/holdout.yaml"
    as_of, questions = cli.load_question_files([questions_file], [holdout_file])
    assert as_of == load_questions(questions_file).as_of
    holdout = {q.id for q in questions if q.holdout}
    assert holdout == {q.id for q in load_questions(holdout_file).questions}
    assert not any(q.holdout for q in questions if q.id not in holdout)
    with pytest.raises(ConfigError, match="more than one file"):
        cli.load_question_files([questions_file, questions_file], [])


# ------------------------------------------------------------ table catalog


def test_catalog_reads_fq_name_nullable_and_display_names() -> None:
    catalog = TableCatalog.from_dict(
        {
            "tables": [
                {
                    "platform": "databricks",
                    "fq_name": "pharma_demo.core.account",
                    "name": "account",
                    "columns": [
                        {"name": "acct_id", "type": "string", "nullable": "NO"},
                        {"name": "nm", "type": "string", "nullable": "YES"},
                    ],
                },
                {
                    "platform": "databricks",
                    "fq_name": "pharma_demo.sandbox.account",
                    "name": "account",
                },
                {"platform": "fabric", "fq_name": "SUPPLY_DEMO.dbo.BOM", "name": "BOM"},
            ]
        }
    )
    core = catalog.find(Platform.DATABRICKS, "core.account")
    assert core.name == "pharma_demo.core.account"
    assert core.display_name == "core.account"
    assert [c.nullable for c in core.columns] == [False, True]
    assert catalog.find(Platform.FABRIC, "bom").display_name == "BOM"
    with pytest.raises(ToolError, match="ambiguous"):
        catalog.find(Platform.DATABRICKS, "account")


# ------------------------------------------------------------ arm adapters


def test_guarded_executor_refuses_writes(principal: Principal) -> None:
    backend = FakeSqlBackend(platform=Platform.DATABRICKS)
    guarded = arm_adapters.GuardedExecutor(backend)
    with pytest.raises(SqlExecutionError):
        guarded.execute("DROP TABLE pharma_demo.core.account", principal, 10, 60)
    assert backend.calls == []
    guarded.execute("SELECT 1", principal, 10, 60)
    assert backend.calls == [(principal.name, "SELECT 1")]


# The exact error uc_check_policy gave on 2026-11-24 for an unknown role.
LIVE_ROLE_ERROR = (
    "[USER_RAISED_EXCEPTION] unknown role NOT_A_ROLE; known roles: "
    "COMMERCIAL_ANALYST, COMP_ANALYST, FIELD_SALES, MARKET_ACCESS, SUPPLY_PLANNER "
    "SQLSTATE: P0001"
)


def test_guarded_executor_unwraps_a_uc_function_error(
    ctx: ToolContext, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(dbx_tools, "_configured", None)
    arm_adapters.configure_arm_d(
        FakeSqlBackend(platform=Platform.DATABRICKS, fail_with=LIVE_ROLE_ERROR)
    )
    out = dbx_tools.tool_handler("uc_check_policy")(
        {"tables": [], "role": "NOT_A_ROLE", "purpose": "rank reps by bonus"}, ctx
    )
    plain = unknown_role_error(
        "NOT_A_ROLE",
        [
            "SUPPLY_PLANNER",
            "COMMERCIAL_ANALYST",
            "FIELD_SALES",
            "MARKET_ACCESS",
            "COMP_ANALYST",
        ],
    )
    assert out.error == plain
    assert [s.error for s in out.meta.sql] == [plain]


@pytest.mark.parametrize(
    "message",
    [
        "[TABLE_OR_VIEW_NOT_FOUND] The table cannot be found. SQLSTATE: 42P01",
        "[USER_RAISED_EXCEPTION] unknown role X SQLSTATE: 42000",
        "near [USER_RAISED_EXCEPTION] x SQLSTATE: P0001 in the query",
    ],
)
def test_guarded_executor_keeps_any_other_error(
    principal: Principal, message: str
) -> None:
    backend = FakeSqlBackend(platform=Platform.DATABRICKS, fail_with=message)
    with pytest.raises(SqlExecutionError) as exc:
        arm_adapters.GuardedExecutor(backend).execute("SELECT 1", principal, 10, 60)
    assert str(exc.value) == message


def test_neo_tool_without_a_graph(ctx: ToolContext) -> None:
    arm_adapters.configure_neo(None)
    out = arm_adapters.neo_tool("get_context")({"question": "q", "role": "R"}, ctx)
    assert out.result is None
    assert "no Neo4j graph" in str(out.error)


def test_neo4j_settings_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    env = {
        "NEO4J_URI": "neo4j+s://x.databases.neo4j.io",
        "NEO4J_USERNAME": "neo4j",
        "NEO4J_PASSWORD": SECRET,
    }
    settings = arm_adapters.neo4j_settings(env)
    assert settings.uri == "neo4j+s://x.databases.neo4j.io"
    assert SECRET not in repr(settings)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert arm_adapters.neo4j_settings() == settings
    with pytest.raises(ConfigError, match="NEO4J_PASSWORD") as exc:
        arm_adapters.neo4j_settings({"NEO4J_URI": "bolt://x", "NEO4J_USERNAME": "u"})
    assert ".env.sample" in str(exc.value)


# ------------------------------------------------------------ runner safety net


def test_runner_safety_net_records_unmapped_errors(root: Path, tmp_path: Path) -> None:
    def broken(tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
        raise KeyError("driver bug")

    registry = ToolRegistry()
    registry.register(ToolSpec("probe", "probe", {"type": "object"}, broken))

    runner = Runner(
        results_dir=tmp_path,
        harness=HarnessConfig(infra_retries=0),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: registry},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=ScriptedLLM([tool_response(tool_use("probe", {}))]),  # type: ignore[arg-type]
        as_of="2026-10-01",
    )
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    [record] = runner.run_all([RunSpec("B1", Arm.WAREHOUSE, question, 1)])
    assert record.infra_error == "KeyError: 'driver bug'"
    assert runner.failed_ids() == {record.run_id}


# ------------------------------------------------------------ Fabric sign-in mode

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
) -> None:
    harness = _with_auth(cli.load_harness_config(Path()), FabricAuth.AZURE_CLI)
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
) -> None:
    from azure.identity import CredentialUnavailableError

    harness = _with_auth(cli.load_harness_config(Path()), FabricAuth.AZURE_CLI)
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


# The text the bundled ODBC driver gave live when Homebrew's openssl pointed to 4.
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
) -> None:
    harness = _with_auth(cli.load_harness_config(Path()), FabricAuth.AZURE_CLI)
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
        cli.AnthropicMessagesClient, "for_gateway", lambda *args, **kwargs: object()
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
) -> None:
    harness = _with_auth(cli.load_harness_config(Path()), FabricAuth.AZURE_CLI)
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

    monkeypatch.setattr(cli.AnthropicMessagesClient, "for_gateway", signed_out)
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError, match="cannot be used"):
        cli.cmd_run(args)
    assert dbx.closed
    assert fabric.closed


def _auth_runner(root: Path, tmp_path: Path, auth: FabricAuth) -> Runner:
    return Runner(
        results_dir=tmp_path,
        harness=_with_auth(HarnessConfig(), auth),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: ToolRegistry()},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=ScriptedLLM([text_response("Done.")]),  # type: ignore[arg-type]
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
