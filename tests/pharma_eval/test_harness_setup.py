"""Setup paths of pharma-eval run: credentials, endpoints, frozen inputs, the catalog
and the arm adapters. Temporary files and fakes only; nothing reaches a network."""

from __future__ import annotations

import json
from dataclasses import replace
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
    FabricCredentials,
    HarnessConfig,
    Principal,
    Service,
    arm_services,
    load_arms_config,
    load_harness_config,
    load_principals,
    normalize_host,
    require_credentials,
    resolve_application_ids,
)
from pharma_eval.agent.fakes import (
    FakeSqlBackend,
    ScriptedLLM,
    tool_response,
    tool_use,
)
from pharma_eval.agent.registry import ToolContext, ToolError, ToolRegistry, ToolSpec
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.agent.sql_backends import SqlExecutionError
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, Role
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


def _keys_of(message: str) -> set[str]:
    """The key names a missing_credentials_error lists."""
    listed = message.removeprefix("credentials not set: ").split(". ", 1)[0]
    return set(listed.split(", "))


def test_require_credentials_names_every_missing_key(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    env = _role_env(principals) | {key: f"value-of-{key}" for key in NEO4J_KEYS}
    require_credentials(EVERYTHING, principals, env)
    for key in (
        "AZURE_TENANT_ID",
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
        "NEO4J_PASSWORD",
    ):
        del env[key]
    with pytest.raises(ConfigError) as exc:
        require_credentials(EVERYTHING, principals, env)
    message = str(exc.value)
    assert message.startswith(
        "credentials not set: PHARMA_DBX_FIELD_SALES_CLIENT_SECRET, "
        "AZURE_TENANT_ID, PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID, NEO4J_PASSWORD. "
    )
    assert "value-of-" not in message
    with pytest.raises(ConfigError) as empty:
        require_credentials(EVERYTHING, principals, {})
    keys = {k for p in principals.values() for k in p.credential_keys}
    assert len(keys) == 17
    assert _keys_of(str(empty.value)) == keys | set(NEO4J_KEYS)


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
    assert cli.run_needs(_arms(root), [Arm.WAREHOUSE], roles) == {
        Service.DATABRICKS_SQL: frozenset(roles),
        Service.FABRIC_SQL: frozenset(roles),
    }
    # Arm D's governance guard reads Unity Catalog as every principal.
    assert cli.run_needs(_arms(root), [Arm.DATABRICKS], roles) == {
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
    require_credentials({Service.DATABRICKS_SQL: EVERY_ROLE}, principals, dbx_only)
    with pytest.raises(ConfigError, match="AZURE_TENANT_ID"):
        require_credentials({Service.FABRIC_SQL: EVERY_ROLE}, principals, dbx_only)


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
    }
    with pytest.raises(ConfigError) as exc:
        require_credentials(needs, principals, env)
    message = str(exc.value)
    assert _keys_of(message) == {
        "AZURE_TENANT_ID",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_SECRET",
    }
    assert SECRET not in message


def test_arm_n_lists_the_missing_neo4j_keys(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    needs = cli.run_needs(_arms(root), [Arm.NEO4J], {Role.FIELD_SALES})
    env = _role_env(principals) | {"NEO4J_PASSWORD": SECRET}
    with pytest.raises(ConfigError) as exc:
        require_credentials(needs, principals, env)
    message = str(exc.value)
    assert _keys_of(message) == {"NEO4J_URI", "NEO4J_USERNAME"}
    assert SECRET not in message
    assert "value-of-" not in message
    # Arms W and D never connect to Neo4j.
    no_neo = cli.run_needs(_arms(root), [Arm.WAREHOUSE, Arm.DATABRICKS], EVERY_ROLE)
    require_credentials(no_neo, principals, _role_env(principals))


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


def test_a_principal_without_a_needed_block_is_named(principal: Principal) -> None:
    with pytest.raises(ConfigError, match=f"{principal.name} for the Fabric"):
        require_credentials(
            {Service.FABRIC_SQL: frozenset({principal.role})},
            {principal.role: principal},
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
    """cmd_run up to its credential check: frozen inputs pass, no key is set."""
    principals = load_principals(root / "eval/config/principals.yaml")
    for key in {k for p in principals.values() for k in p.credential_keys}:
        monkeypatch.delenv(key, raising=False)
    for key in NEO4J_KEYS:
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv("DATABRICKS_HOST", HOST)
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "abc123")
    monkeypatch.setattr(cli, "frozen_manifest_hash", lambda manifest, golden: "h1")
    catalog = tmp_path / "tables.json"
    catalog.write_text(json.dumps({"tables": []}), encoding="utf-8")
    harness = replace(
        load_harness_config(root / "eval/config/harness.yaml"),
        table_catalog=str(catalog),
    )
    monkeypatch.setattr(cli, "load_harness_config", lambda path: harness)
    return principals


def test_cmd_run_requires_only_what_the_run_uses(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    no_credentials: dict[Role, Principal],
) -> None:
    """An arm W run of one question needs that role's keys and nothing else."""
    role = load_questions(root / "eval/questions/questions.yaml").by_id("Q1").role
    args = _run_args(root, tmp_path, "--arms", "W", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    expected = {*no_credentials[role].credential_keys}
    assert _keys_of(str(exc.value)) == expected
    # With them set, the check passes and the run goes on to build its backends.
    for key in expected:
        monkeypatch.setenv(key, SECRET)

    def passed_the_check(endpoint: object) -> None:
        raise _PassedCheckError

    monkeypatch.setattr(cli, "databricks_backend", passed_the_check)
    with pytest.raises(_PassedCheckError):
        cli.cmd_run(args)


def test_cmd_run_arm_n_lists_neo4j_keys(
    root: Path, tmp_path: Path, no_credentials: dict[Role, Principal]
) -> None:
    args = _run_args(root, tmp_path, "--arms", "N", "--ids", "Q1")
    with pytest.raises(ConfigError) as exc:
        cli.cmd_run(args)
    assert set(NEO4J_KEYS) <= _keys_of(str(exc.value))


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
    dev_file = root / "eval/questions/dev.yaml"
    as_of, questions = cli.load_question_files([questions_file], [dev_file])
    assert as_of == load_questions(questions_file).as_of
    holdout = {q.id for q in questions if q.holdout}
    assert holdout == {q.id for q in load_questions(dev_file).questions}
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
