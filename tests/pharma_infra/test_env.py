"""``pharma-infra env migrate|check`` over a temporary secrets dir and .env."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_infra import cli, env
from pharma_infra.core.context import Completed
from pharma_settings import read_env_file

DATABRICKS_CFG = """\
[role_field_sales]
host = https://adb-1.azuredatabricks.net/
client_id = dbx-fs
client_secret = dbx-fs-secret

[role_comp_analyst]
host = https://adb-1.azuredatabricks.net/
client_id = dbx-ca
client_secret = dbx-ca-secret
"""


@pytest.fixture
def secrets(tmp_path: Path) -> Path:
    folder = tmp_path / "secrets"
    folder.mkdir()
    (folder / "databrickscfg").write_text(DATABRICKS_CFG)
    (folder / "fabric_principals.env").write_text(
        "AZURE_TENANT_ID=tenant-1\n"
        "PHARMA_FABRIC_FIELD_SALES_CLIENT_ID=fab-fs\n"
        "PHARMA_FABRIC_FIELD_SALES_CLIENT_SECRET=fab-fs-secret\n"
        "UNRELATED=skip\n"
    )
    (folder / "aura.env").write_text(
        "AURA_INSTANCE_ID=inst-1\nNEO4J_URI=neo4j+s://inst-1.databases.neo4j.io\n"
        "NEO4J_USERNAME=neo4j\nNEO4J_PASSWORD=aura-pw\n"
    )
    return folder


def test_migrate_copies_every_old_file(make_ctx, secrets, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert env.migrate(make_ctx(), secrets, overwrite=False) == 0
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == "dbx-fs"
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET"] == "dbx-ca-secret"
    assert values["DATABRICKS_HOST"] == "https://adb-1.azuredatabricks.net/"
    assert values["PHARMA_FABRIC_FIELD_SALES_CLIENT_SECRET"] == "fab-fs-secret"
    assert values["NEO4J_PASSWORD"] == "aura-pw"
    assert "UNRELATED" not in values
    assert (secrets / "aura.env").exists()
    captured = capsys.readouterr()
    assert "secret" not in captured.out
    assert "-secret" not in captured.err and "aura-pw" not in captured.err


def test_migrate_keeps_existing_values(make_ctx, secrets, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / ".env").write_text(
        "NEO4J_URI=bolt://127.0.0.1:47687\nNEO4J_PASSWORD=local-pw\n"
        "DATABRICKS_HOST=https://adb-2.azuredatabricks.net\n"
    )
    env.migrate(make_ctx(), secrets, overwrite=False)
    values = read_env_file(tmp_path / ".env")
    assert values["NEO4J_URI"] == "bolt://127.0.0.1:47687"
    assert values["NEO4J_PASSWORD"] == "local-pw"
    assert values["DATABRICKS_HOST"] == "https://adb-2.azuredatabricks.net"
    assert values["AURA_INSTANCE_ID"] == "inst-1"
    err = capsys.readouterr().err
    assert "Kept the values already in .env for: NEO4J_PASSWORD, NEO4J_URI" in err
    assert "differs from the role profiles' host" in err


def test_migrate_overwrite_replaces_values(make_ctx, secrets, tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / ".env").write_text("NEO4J_PASSWORD=local-pw\n")
    env.migrate(make_ctx(), secrets, overwrite=True)
    assert read_env_file(tmp_path / ".env")["NEO4J_PASSWORD"] == "aura-pw"


def test_migrate_dry_run_writes_nothing(make_ctx, secrets, tmp_path) -> None:  # type: ignore[no-untyped-def]
    env.migrate(make_ctx(dry_run=True), secrets, overwrite=False)
    assert not (tmp_path / ".env").exists()


def test_check_passes_a_private_ignored_file(make_ctx, shell, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / ".env").write_text("A=a\n")
    (tmp_path / ".env").chmod(0o600)
    shell.responses[("git",)] = Completed(0)
    ctx = make_ctx({"A": "shell", "PHARMA_SECRETS_DIR": str(tmp_path / "none")})
    assert env.check(ctx) == 0
    out = capsys.readouterr().out
    assert "The shell overrides these .env names: A" in out
    assert "shell" not in out.replace("The shell overrides", "")


def test_check_fails_a_loose_or_tracked_file(make_ctx, shell, tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / ".env").write_text("A=a\n")
    (tmp_path / ".env").chmod(0o644)
    shell.responses[("git",)] = Completed(1)
    assert env.check(make_ctx({"PHARMA_SECRETS_DIR": str(tmp_path)})) == 1


def test_check_fails_a_missing_file(make_ctx) -> None:  # type: ignore[no-untyped-def]
    assert env.check(make_ctx()) == 1


def test_cli_parses_env() -> None:
    args = cli.build_parser().parse_args(["env", "migrate", "--from", "/x"])
    assert (args.command, args.source) == ("migrate", Path("/x"))
