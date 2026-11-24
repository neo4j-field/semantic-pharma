"""The ``pharma-load`` CLI and its environment settings."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from pharma_load.cli import build_parser, default_clients, main
from pharma_load.config import (
    ENV_VARS,
    ConfigError,
    DatabricksSqlSettings,
    DatabricksStagingSettings,
    FabCliSettings,
    FabricSqlSettings,
    OneLakeApiSettings,
)


def _logs(log_dir: Path) -> list[dict[str, object]]:
    return [json.loads(path.read_text()) for path in sorted(log_dir.glob("*.json"))]


def test_cli_load_verify_twice(platforms, capsys) -> None:  # type: ignore[no-untyped-def]
    clients = platforms.clients()
    manifest = str(platforms.manifest_path)
    log_dir = platforms.root / "logs"
    common = ["--manifest", manifest, "--log-dir", str(log_dir)]
    for _ in range(2):
        assert main(["databricks", *common], clients) == 0
        assert main(["fabric", *common, "--method", "api"], clients) == 0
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
    code = main(
        ["fabric", "--manifest", str(platforms.manifest_path), "--method", "fab"],
        clients,
    )
    assert code == 2
    assert "FABRIC_WORKSPACE_NAME" in capsys.readouterr().err
    code = main(
        ["fabric", "--manifest", str(platforms.manifest_path), "--method", "api"],
        clients,
    )
    assert code == 2
    assert "FABRIC_WORKSPACE_ID, FABRIC_LAKEHOUSE_ID" in capsys.readouterr().err


def test_cli_bad_manifest(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert main(["verify", "--manifest", str(tmp_path / "nope.json")]) == 2
    assert "cannot read manifest" in capsys.readouterr().err


def test_parser_defaults() -> None:
    args = build_parser().parse_args(["verify"])
    assert args.manifest == Path("data/manifest.json")
    assert (args.platform, args.no_foreign, args.wait_seconds) == ("all", False, 600)
    assert build_parser().parse_args(["fabric"]).method == "api"
    with pytest.raises(SystemExit):
        build_parser().parse_args(["snowflake"])


def test_settings_from_env() -> None:
    env = {
        "DATABRICKS_WAREHOUSE_ID": "abc123",
        "PHARMA_STAGING_VOLUME_PATH": "/Volumes/pharma_demo/staging/load/",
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
    assert FabCliSettings.from_env(env).workspace == "semantic-pharma"
    assert OneLakeApiSettings.from_env(env) == OneLakeApiSettings("ws", "lh")
    assert FabricSqlSettings.from_env(env).sql_endpoint.startswith("x.")


def test_staging_volume_must_be_a_volume() -> None:
    with pytest.raises(ConfigError, match="/Volumes/<catalog>/<schema>/<volume>"):
        DatabricksStagingSettings.from_env({"PHARMA_STAGING_VOLUME_PATH": "/tmp/load"})
    with pytest.raises(ConfigError, match="DATABRICKS_WAREHOUSE_ID"):
        DatabricksSqlSettings.from_env({"DATABRICKS_WAREHOUSE_ID": "  "})
