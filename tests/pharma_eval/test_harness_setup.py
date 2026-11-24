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
    ConfigError,
    DatabricksProfile,
    FabricCredentials,
    HarnessConfig,
    Principal,
    load_harness_config,
    load_principals,
    normalize_host,
    read_env_file,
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


def test_databricks_profile_client_id(tmp_path: Path) -> None:
    cfg = tmp_path / "databrickscfg"
    cfg.write_text(
        "[role_field_sales]\n"
        "host = https://example.cloud.databricks.com\n"
        "client_id = 0000-app-id\n"
        f"client_secret = {SECRET}\n"
        "[role_empty]\nhost = h\n",
        encoding="utf-8",
    )
    assert DatabricksProfile("role_field_sales", cfg).client_id() == "0000-app-id"
    with pytest.raises(ConfigError, match="no client_id") as empty:
        DatabricksProfile("role_empty", cfg).client_id()
    with pytest.raises(ConfigError, match=r"no profile \[role_missing\]") as missing:
        DatabricksProfile("role_missing", cfg).client_id()
    with pytest.raises(ConfigError, match="is missing"):
        DatabricksProfile("role_field_sales", tmp_path / "nope").client_id()
    assert SECRET not in str(empty.value) + str(missing.value)


def test_resolve_application_ids(root: Path, tmp_path: Path) -> None:
    lines = []
    principals = load_principals(
        root / "eval/config/principals.yaml", env={"PHARMA_SECRETS_DIR": str(tmp_path)}
    )
    for p in principals.values():
        assert p.databricks is not None
        lines.append(f"[{p.databricks.profile}]\nclient_id = id-{p.role.value}\n")
    (tmp_path / "databrickscfg").write_text("".join(lines), encoding="utf-8")
    resolved = resolve_application_ids(principals)
    field_sales = resolved[Role.FIELD_SALES]
    assert field_sales.application_id == f"id-{Role.FIELD_SALES.value}"
    assert field_sales.identities == (field_sales.application_id, field_sales.name)


def test_read_env_file_formats_and_errors_without_values(tmp_path: Path) -> None:
    env = tmp_path / "fabric_principals.env"
    env.write_text(
        "# comment\n\nexport TENANT='t-1'\nCLIENT=\"c-1\"\nSECRET = plain\n",
        encoding="utf-8",
    )
    assert read_env_file(env) == {"TENANT": "t-1", "CLIENT": "c-1", "SECRET": "plain"}
    bad = tmp_path / "bad.env"
    bad.write_text(f"TENANT=t\n{SECRET}\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"bad.env:2 is not a KEY=VALUE") as exc:
        read_env_file(bad)
    assert SECRET not in str(exc.value)
    with pytest.raises(ConfigError, match="is missing"):
        read_env_file(tmp_path / "absent.env")


def test_fabric_credentials_values_and_missing_keys(tmp_path: Path) -> None:
    env = tmp_path / "fabric.env"
    env.write_text(f"T=tenant\nC=client\nS={SECRET}\n", encoding="utf-8")
    assert FabricCredentials(env, "T", "C", "S").values() == (
        "tenant",
        "client",
        SECRET,
    )
    with pytest.raises(ConfigError, match="does not set X") as exc:
        FabricCredentials(env, "T", "C", "X").values()
    assert SECRET not in str(exc.value)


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


def test_neo4j_settings_from_aura_env(tmp_path: Path) -> None:
    (tmp_path / "aura.env").write_text(
        f"NEO4J_URI=neo4j+s://x.databases.neo4j.io\nNEO4J_USERNAME=neo4j\n"
        f"NEO4J_PASSWORD={SECRET}\n",
        encoding="utf-8",
    )
    settings = arm_adapters.neo4j_settings(tmp_path, env={"NEO4J_URI": "bolt://old"})
    assert settings.uri == "neo4j+s://x.databases.neo4j.io"
    assert SECRET not in repr(settings)
    with pytest.raises(ConfigError, match="NEO4J_PASSWORD"):
        arm_adapters.neo4j_settings(tmp_path / "empty", env={})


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
