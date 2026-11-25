"""Harness credential setup and frozen input checks."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from pharma_eval.agent import cli
from pharma_eval.agent.base_tools import TableCatalog
from pharma_eval.agent.config import (
    DATABRICKS_AUTH_TYPE,
    ConfigError,
    DatabricksCredentials,
    DatabricksEndpoint,
    FabricCredentials,
    Principal,
    load_harness_config,
    load_principals,
    normalize_host,
)
from pharma_eval.agent.registry import ToolError
from pharma_eval.agent.sql_backends import (
    databricks_backend,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, Role
from pharma_semantic.shared.tool_contract import Platform

from ._harness_fakes import HOST, SECRET, _run_args
from ._harness_fakes import no_credentials as no_credentials
from ._harness_fakes import offline_sdk as offline_sdk
from ._harness_fakes import prepared_harness as prepared_harness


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
