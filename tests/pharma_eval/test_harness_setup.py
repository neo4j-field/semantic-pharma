"""Setup paths of pharma-eval run: credentials, endpoints, frozen inputs, the catalog
and the arm adapters. Temporary files and fakes only; nothing reaches a network."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pharma_eval.agent import arm_adapters, cli
from pharma_eval.agent.base_tools import TableCatalog
from pharma_eval.agent.config import (
    DATABRICKS_AUTH_TYPE,
    ConfigError,
    DatabricksCredentials,
    FabricCredentials,
    HarnessConfig,
    Principal,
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


def test_require_credentials_names_every_missing_key(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    env = _role_env(principals)
    require_credentials(principals.values(), env)
    for key in (
        "AZURE_TENANT_ID",
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET",
        "PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID",
    ):
        del env[key]
    with pytest.raises(ConfigError) as exc:
        require_credentials(principals.values(), env)
    message = str(exc.value)
    assert message.startswith(
        "credentials not set: PHARMA_DBX_FIELD_SALES_CLIENT_SECRET, "
        "AZURE_TENANT_ID, PHARMA_FABRIC_SUPPLY_PLANNER_CLIENT_ID. "
    )
    assert "value-of-" not in message
    with pytest.raises(ConfigError) as empty:
        require_credentials(principals.values(), {})
    keys = {k for p in principals.values() for k in p.credential_keys}
    assert len(keys) == 17
    assert all(key in str(empty.value) for key in keys)


def test_resolve_application_ids(root: Path) -> None:
    principals = load_principals(root / "eval/config/principals.yaml")
    resolved = resolve_application_ids(principals, _role_env(principals))
    field_sales = resolved[Role.FIELD_SALES]
    assert field_sales.application_id == "value-of-PHARMA_DBX_FIELD_SALES_CLIENT_ID"
    assert field_sales.identities == (field_sales.application_id, field_sales.name)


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
