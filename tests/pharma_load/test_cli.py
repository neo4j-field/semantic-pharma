"""The ``pharma-load`` CLI and its environment settings."""

from __future__ import annotations

import json
import re
from contextlib import AbstractContextManager
from functools import partial
from pathlib import Path

import pytest

from pharma_infra.core import sql as infra_sql
from pharma_load import cli, fabric_target
from pharma_load.cli import build_parser, default_clients, main
from pharma_load.config import (
    ENV_VARS,
    ConfigError,
    DatabricksSqlSettings,
    DatabricksStagingSettings,
    FabricSqlSettings,
    OneLakeApiSettings,
)
from pharma_load.engines import DuckDbEngine
from pharma_load.fabric_api import FABRIC_SCOPE, Pacing
from pharma_load.fabric_loader import OneLakeApiLoader
from pharma_load.manifest import load_manifest
from pharma_load.report import LoadError

from ._fabric_fakes import STORAGE_SCOPE


def _logs(log_dir: Path) -> list[dict[str, object]]:
    return [json.loads(path.read_text()) for path in sorted(log_dir.glob("*.json"))]


def test_cli_load_verify_twice(platforms, capsys) -> None:  # type: ignore[no-untyped-def]
    clients = platforms.clients()
    manifest = str(platforms.manifest_path)
    log_dir = platforms.root / "logs"
    common = ["--manifest", manifest, "--log-dir", str(log_dir)]
    for _ in range(2):
        assert main(["databricks", *common], clients) == 0
        assert main(["fabric", *common], clients) == 0
        assert main(["verify", *common, "--wait-seconds", "0"], clients) == 0
    captured = capsys.readouterr()
    out = captured.out
    assert "loaded 3 tables into databricks" in out
    assert captured.err.count("--var WAREHOUSE_ID=<warehouse id> --only metadata") == 2
    assert "0 failed" in out
    manifest_hash = json.loads(platforms.manifest_path.read_text())["manifest_hash"]
    logs = _logs(log_dir)
    assert logs
    assert {log["manifest_hash"] for log in logs} == {manifest_hash}
    verify_log = next(log for log in logs if log["command"] == "verify")
    assert verify_log["result"]["ok"] is True  # type: ignore[index]


def test_cli_verify_failure_exit_code(platforms, capsys) -> None:  # type: ignore[no-untyped-def]
    clients = platforms.clients()
    args = ["--manifest", str(platforms.manifest_path)]
    assert main(["databricks", *args], clients) == 0
    assert main(["verify", *args, "--platform", "databricks"], clients) == 0
    platforms.run_sql(platforms.dbx_db, "DELETE FROM pharma_demo.raw_3p.rxt_wkly")
    assert main(["verify", *args, "--platform", "databricks"], clients) == 1
    assert (
        "FAIL databricks pharma_demo.raw_3p.rxt_wkly row_count"
        in capsys.readouterr().out
    )
    assert (platforms.manifest_path.parent / "load-logs").is_dir()


def test_cli_verify_reports_governed_skips(platforms, capsys) -> None:  # type: ignore[no-untyped-def]
    clients = platforms.clients()
    log_dir = platforms.root / "logs"
    args = ["--manifest", str(platforms.manifest_path), "--log-dir", str(log_dir)]
    verify = ["verify", *args, "--platform", "databricks"]
    assert main(["databricks", *args], clients) == 0
    platforms.set_governance(
        row_filters=[("pharma_demo", "mart", "dc_fill_rate")],
        column_masks=[("pharma_demo", "core", "product", "ndc11")],
    )
    platforms.run_sql(
        platforms.dbx_db,
        "DELETE FROM pharma_demo.mart.dc_fill_rate",
        "UPDATE pharma_demo.core.product SET ndc11 = '***MASKED***'",
    )
    capsys.readouterr()

    assert main(verify, clients) == 0
    out = capsys.readouterr().out
    assert (
        "SKIP databricks pharma_demo.mart.dc_fill_rate row_count: "
        "governed (row filter)\n"
    ) in out
    assert (
        "SKIP databricks pharma_demo.mart.dc_fill_rate fingerprint: "
        "governed (row filter)\n"
    ) in out
    assert (
        "SKIP databricks pharma_demo.core.product fingerprint.ndc11: "
        "governed (column mask)\n"
    ) in out
    assert re.search(r"^\d+ checks, 0 failed, 3 skipped \(governed\)$", out, re.M)
    verify_log = next(log for log in _logs(log_dir) if log["command"] == "verify")
    checks = verify_log["result"]["checks"]  # type: ignore[index]
    assert sorted(c["skipped"] for c in checks if c["skipped"]) == [
        "governed: column mask",
        "governed: row filter",
        "governed: row filter",
    ]

    platforms.run_sql(
        platforms.dbx_db, "UPDATE pharma_demo.core.product SET list_price = 1"
    )
    assert main(verify, clients) == 1
    out = capsys.readouterr().out
    assert "FAIL databricks pharma_demo.core.product fingerprint: list_price" in out
    assert re.search(r"^\d+ checks, 1 failed, 3 skipped \(governed\)$", out, re.M)


def test_cli_missing_env_names_the_variables(platforms, capsys) -> None:  # type: ignore[no-untyped-def]
    clients = default_clients(env={})
    code = main(["fabric", "--manifest", str(platforms.manifest_path)], clients)
    assert code == 2
    assert "FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_ID" in capsys.readouterr().err


def test_fabric_rejects_the_method_flag() -> None:
    with pytest.raises(SystemExit) as raised:
        build_parser().parse_args(["fabric", "--method", "api"])
    assert raised.value.code == 2


def test_default_clients_build_the_api_loader(  # type: ignore[no-untyped-def]
    platforms, monkeypatch
) -> None:
    monkeypatch.setattr(cli, "azure_auth", lambda _env: platforms.auth())
    env = {"FABRIC_WORKSPACE_ID": "ws", "FABRIC_LAKEHOUSE_ID": "lh"}
    assert isinstance(default_clients(env).fabric_loader(), OneLakeApiLoader)
    assert platforms.http.requests == []


def test_plain_fabric_loads_through_the_api(  # type: ignore[no-untyped-def]
    platforms, fabric_api_env
) -> None:
    argv = ["fabric", "--manifest", str(platforms.manifest_path)]
    assert main(argv, default_clients(fabric_api_env)) == 0
    loads = [url for _, url in platforms.http.requests if "/load?" in url]
    assert [url.split("/tables/")[1].split("/")[0] for url in loads] == [
        "MATERIAL_NDC_XREF",
        "DC_INV",
        "BOM",
    ]


@pytest.fixture
def fabric_api_env(platforms, monkeypatch) -> dict[str, str]:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(cli, "azure_auth", lambda _env: platforms.auth())
    monkeypatch.setattr(fabric_target, "azure_auth", lambda _env: platforms.auth())
    monkeypatch.setattr(
        cli,
        "OneLakeApiLoader",
        partial(OneLakeApiLoader, pacing=Pacing(sleep=platforms.sleeps.append)),
    )
    return {
        "FABRIC_WORKSPACE_ID": platforms.http.workspace_metadata["id"],
        "FABRIC_LAKEHOUSE_ID": platforms.http.lakehouse_metadata["id"],
    }


@pytest.mark.parametrize(
    ("workspace", "lakehouse", "error", "reads"),
    [
        (
            "semantic-pharma-pilot",
            "SUPPLY_DEMO",
            "Get Fabric workspace for FABRIC_WORKSPACE_ID: expected displayName",
            1,
        ),
        (
            "semantic-pharma",
            "PILOT_SUPPLY",
            "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID: expected displayName",
            2,
        ),
        ("", "PILOT_SUPPLY", "FABRIC_WORKSPACE_NAME.*required", 0),
    ],
)
def test_cli_fabric_api_rejects_stale_renamed_targets(  # type: ignore[no-untyped-def]
    platforms, monkeypatch, capsys, fabric_api_env, workspace, lakehouse, error, reads
) -> None:
    monkeypatch.setenv("FABRIC_LAKEHOUSE_NAME", lakehouse)
    clients = default_clients(
        fabric_api_env
        | {"FABRIC_WORKSPACE_NAME": workspace, "FABRIC_LAKEHOUSE_NAME": lakehouse}
    )

    assert main(["fabric", "--manifest", str(platforms.manifest_path)], clients) == 2

    assert re.search(error, capsys.readouterr().err)
    assert [method for method, _ in platforms.http.requests] == ["GET"] * reads
    assert platforms.tokens.scopes == ([FABRIC_SCOPE] if reads else [])
    assert not platforms.http.onelake.exists()


@pytest.mark.parametrize(
    ("workspace", "lakehouse", "verify"),
    [
        ("", "SUPPLY_DEMO", False),
        ("semantic-pharma", "SUPPLY_DEMO", True),
        ("semantic-pharma-pilot", "SUPPLY_DEMO", True),
        ("semantic-pharma-pilot", "PILOT_SUPPLY", True),
    ],
)
def test_cli_fabric_api_verifies_named_targets_before_writes(  # type: ignore[no-untyped-def]
    platforms, monkeypatch, fabric_api_env, workspace, lakehouse, verify
) -> None:
    env = fabric_api_env.copy()
    if workspace:
        env["FABRIC_WORKSPACE_NAME"] = workspace
        platforms.http.workspace_metadata["displayName"] = workspace
    if lakehouse == "SUPPLY_DEMO":
        monkeypatch.delenv("FABRIC_LAKEHOUSE_NAME", raising=False)
    else:
        env["FABRIC_LAKEHOUSE_NAME"] = lakehouse
        monkeypatch.setenv("FABRIC_LAKEHOUSE_NAME", lakehouse)
        platforms.http.lakehouse_metadata["displayName"] = lakehouse
    clients = default_clients(env)

    assert main(["fabric", "--manifest", str(platforms.manifest_path)], clients) == 0

    workspace_id = fabric_api_env["FABRIC_WORKSPACE_ID"]
    lakehouse_id = fabric_api_env["FABRIC_LAKEHOUSE_ID"]
    expected_reads = []
    if verify:
        scope = f"https://api.fabric.microsoft.com/v1/workspaces/{workspace_id}"
        expected_reads = [("GET", scope), ("GET", f"{scope}/lakehouses/{lakehouse_id}")]
    assert platforms.http.requests[: len(expected_reads)] == expected_reads
    put, url = platforms.http.requests[len(expected_reads)]
    assert put == "PUT"
    assert f"/{workspace_id}/{lakehouse_id}/" in url
    assert platforms.tokens.scopes[0] == (FABRIC_SCOPE if verify else STORAGE_SCOPE)


def test_cli_fabric_api_rejects_metadata_linked_to_a_different_workspace(  # type: ignore[no-untyped-def]
    platforms, capsys, fabric_api_env
) -> None:
    workspace = "semantic-pharma-pilot"
    platforms.http.workspace_metadata["displayName"] = workspace
    platforms.http.lakehouse_metadata["workspaceId"] = "different-workspace"
    clients = default_clients(fabric_api_env | {"FABRIC_WORKSPACE_NAME": workspace})

    assert main(["fabric", "--manifest", str(platforms.manifest_path)], clients) == 2

    assert "expected workspaceId" in capsys.readouterr().err
    assert [method for method, _ in platforms.http.requests] == ["GET", "GET"]
    assert not platforms.http.onelake.exists()


def test_cli_fabric_api_rejects_manifest_and_config_name_mismatch(  # type: ignore[no-untyped-def]
    platforms, monkeypatch, capsys, fabric_api_env
) -> None:
    monkeypatch.setenv("FABRIC_LAKEHOUSE_NAME", "MANIFEST_SUPPLY")
    clients = default_clients(
        fabric_api_env
        | {
            "FABRIC_WORKSPACE_NAME": "semantic-pharma",
            "FABRIC_LAKEHOUSE_NAME": "PILOT_SUPPLY",
        }
    )

    assert main(["fabric", "--manifest", str(platforms.manifest_path)], clients) == 2

    assert "does not match manifest Lakehouse" in capsys.readouterr().err
    assert platforms.http.requests == []


@pytest.mark.parametrize(
    ("binding", "metadata_endpoint", "configured_endpoint", "exit_code"),
    [
        ("named", "pilot.example", "main.example", 2),
        ("named", "pilot.example", "PILOT.example.", 0),
        ("named", None, "pilot.example", 2),
        ("endpoint-only", "pilot.example", "main.example", 0),
    ],
)
def test_fabric_verify_checks_the_named_sql_target(  # type: ignore[no-untyped-def]
    platforms,
    monkeypatch,
    capsys,
    fabric_api_env,
    binding,
    metadata_endpoint,
    configured_endpoint,
    exit_code,
) -> None:
    platforms.api_loader().load(load_manifest(platforms.manifest_path))
    platforms.http.requests.clear()
    platforms.http.workspace_metadata["displayName"] = "dedicated-pilot"
    platforms.http.sql_endpoint = metadata_endpoint
    connections = []

    def connect(
        settings: FabricSqlSettings, database: str
    ) -> AbstractContextManager[DuckDbEngine]:
        connections.append((settings.sql_endpoint, database))
        # Main and pilot can hold identical data, so either endpoint can pass.
        engine: AbstractContextManager[DuckDbEngine] = platforms.fabric_engine(database)
        return engine

    monkeypatch.setattr(cli, "connect_fabric", connect)
    env = {
        "FABRIC_WORKSPACE_NAME": "dedicated-pilot",
        "FABRIC_SQL_ENDPOINT": configured_endpoint,
    }
    if binding == "named":
        env.update(fabric_api_env)
    args = [
        "verify",
        "--manifest",
        str(platforms.manifest_path),
        "--platform",
        "fabric",
    ]
    assert main(args, default_clients(env)) == exit_code

    if exit_code:
        assert connections == []
        assert "FABRIC_SQL_ENDPOINT" in capsys.readouterr().err
    else:
        assert connections == [(configured_endpoint, "SUPPLY_DEMO")]
    assert [method for method, _ in platforms.http.requests] == (
        ["GET", "GET"] if binding == "named" else []
    )


def test_infra_fabric_sql_stops_before_connecting_to_a_stale_endpoint(  # type: ignore[no-untyped-def]
    platforms, monkeypatch, fabric_api_env
) -> None:
    def connect(*args: object) -> None:
        pytest.fail("the SQL connection was opened before checking its target")

    monkeypatch.setattr(infra_sql, "connect_fabric", connect)
    platforms.http.workspace_metadata["displayName"] = "dedicated-pilot"
    env = fabric_api_env | {
        "FABRIC_WORKSPACE_NAME": "dedicated-pilot",
        "FABRIC_LAKEHOUSE_NAME": "SUPPLY_DEMO",
        "FABRIC_SQL_ENDPOINT": "main.example",
    }
    with (
        pytest.raises(LoadError, match="FABRIC_SQL_ENDPOINT"),
        infra_sql.fabric_sql(env),
    ):
        pass
    assert [method for method, _ in platforms.http.requests] == ["GET", "GET"]


def test_cli_bad_manifest(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["verify", "--manifest", str(tmp_path / "nope.json")]) == 2
    assert "cannot read manifest" in capsys.readouterr().err


def test_parser_defaults() -> None:
    args = build_parser().parse_args(["verify"])
    assert args.manifest == Path("data/manifest.json")
    assert (args.platform, args.no_foreign, args.wait_seconds) == ("all", False, 600)
    with pytest.raises(SystemExit):
        build_parser().parse_args(["bogus"])


def test_settings_from_env() -> None:
    env = {
        "DATABRICKS_WAREHOUSE_ID": "abc123",
        "PHARMA_STAGING_VOLUME_PATH": "/Volumes/pharma_demo/staging/load/",
        "SNOWFLAKE_CONNECTION_NAME": "pharma",
        "SNOWFLAKE_WAREHOUSE": "PHARMA_WH",
        "PHARMA_SNOWFLAKE_STAGE": "PHARMA_DEMO.STAGING.LOAD",
        "FABRIC_WORKSPACE_NAME": "semantic-pharma",
        "FABRIC_WORKSPACE_ID": "ws",
        "FABRIC_LAKEHOUSE_ID": "lh",
        "FABRIC_SQL_ENDPOINT": "x.datawarehouse.fabric.microsoft.com",
    }
    assert set(env) == set(ENV_VARS)
    assert DatabricksSqlSettings.from_env(env).warehouse_id == "abc123"
    assert (
        DatabricksStagingSettings.from_env(env).staging_volume
        == "/Volumes/pharma_demo/staging/load"
    )
    assert OneLakeApiSettings.from_env(env) == OneLakeApiSettings(
        "ws", "lh", workspace_name="semantic-pharma"
    )
    assert FabricSqlSettings.from_env(env).sql_endpoint.startswith("x.")


def test_staging_volume_must_be_a_volume() -> None:
    with pytest.raises(ConfigError, match="/Volumes/<catalog>/<schema>/<volume>"):
        DatabricksStagingSettings.from_env({"PHARMA_STAGING_VOLUME_PATH": "/tmp/load"})
    with pytest.raises(ConfigError, match="DATABRICKS_WAREHOUSE_ID"):
        DatabricksSqlSettings.from_env({"DATABRICKS_WAREHOUSE_ID": "  "})
