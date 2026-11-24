"""``pharma-infra neo4j aura`` with a fake neo4j-cli."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, InfraError
from pharma_infra.neo4j import aura
from pharma_settings import read_env_file, update_env

PASSWORD = "initial-pw-7f3a9c"
INSTANCE = "a1b2c3d4"
AURA_URI = f"neo4j+s://{INSTANCE}.databases.neo4j.io"
LOCAL = {
    "NEO4J_URI": "bolt://127.0.0.1:47687",
    "NEO4J_USERNAME": "neo4j",
    "NEO4J_PASSWORD": "local-pw",
}
SCOPE = ["--organization-id", "org", "--project-id", "proj"]
LIST = ("neo4j-cli", "aura", "instance", "list")
CREATE = ("neo4j-cli", "aura", "instance", "create")


def _ok(payload: object) -> Completed:
    return Completed(0, json.dumps(payload) + "\n")


def _created(wrapped: bool = True) -> Completed:
    body = {
        "id": INSTANCE,
        "connection_url": AURA_URI,
        "username": "neo4j",
        "password": PASSWORD,
    }
    return _ok({"data": body} if wrapped else body)


@pytest.fixture
def env(make_ctx, tmp_path: Path) -> dict[str, str]:  # type: ignore[no-untyped-def]
    """Stub neo4j-cli on PATH and the Aura scope settings."""
    stub = tmp_path / "bin" / "neo4j-cli"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    return {"AURA_ORGANIZATION_ID": "org", "AURA_PROJECT_ID": "proj"}


@pytest.fixture
def cloud(shell):  # type: ignore[no-untyped-def]
    """No instance yet. create returns the new login."""
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = _created()
    return shell


def _calls(shell, *prefix: str) -> list[list[str]]:  # type: ignore[no-untyped-def]
    return [c for c in shell.calls if tuple(c[: len(prefix)]) == prefix]


def _after(command: list[str], flag: str) -> str:
    return command[command.index(flag) + 1]


# create


def test_create_writes_the_login_to_env(make_ctx, cloud, env, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert aura.run(make_ctx(env), "create") == 0
    env_file = tmp_path / ".env"
    values = read_env_file(env_file)
    assert values == {
        "AURA_INSTANCE_ID": INSTANCE,
        "NEO4J_URI": AURA_URI,
        "NEO4J_USERNAME": "neo4j",
        "NEO4J_PASSWORD": PASSWORD,
    }
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    create = _calls(cloud, *CREATE)[0]
    assert create[4:8] == SCOPE
    assert _after(create, "--type") == "free"
    assert _after(create, "--name") == "semantic-pharma"
    assert _after(create, "--credential-name") == "semantic-pharma-aura"
    assert "--region" not in create
    out = capsys.readouterr().out
    assert f"AURA_INSTANCE_ID={INSTANCE}\nNEO4J_URI={AURA_URI}\n" in out


def test_create_never_prints_the_password(
    make_ctx, cloud, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(env)
    aura.run(ctx, "create")
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    assert "NEO4J_PASSWORD" in captured.err
    for log in ctx.log_dir.glob("*.log"):
        assert PASSWORD not in log.read_text()


def test_create_reads_the_flat_response_shape(make_ctx, shell, env, tmp_path) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok([{"name": "other", "id": "x"}])
    shell.responses[CREATE] = Completed(
        0, json.dumps({"id": INSTANCE, "connection_url": AURA_URI, "password": "p"})
    )
    aura.run(make_ctx(env), "create")
    values = read_env_file(tmp_path / ".env")
    assert values["AURA_INSTANCE_ID"] == INSTANCE
    assert values["NEO4J_USERNAME"] == "neo4j"
    assert values["NEO4J_PASSWORD"] == "p"


def test_create_reuses_an_instance_with_the_same_name(
    make_ctx, shell, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": [{"name": "semantic-pharma", "id": "old"}]})
    assert aura.run(make_ctx(env), "create") == 0
    assert not _calls(shell, *CREATE)
    assert not (tmp_path / ".env").exists()
    captured = capsys.readouterr()
    assert captured.out == "AURA_INSTANCE_ID=old\n"
    assert "already exists with id old" in captured.err


def test_create_asks_before_replacing_local_settings(
    make_ctx, cloud, env, asker, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    update_env(LOCAL, tmp_path / ".env")
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        aura.run(make_ctx(env, assume_yes=False), "create")
    assert "NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD" in asker.prompts[0]
    assert "local Docker" in asker.prompts[0]
    assert not _calls(cloud, *CREATE)
    assert read_env_file(tmp_path / ".env") == LOCAL


def test_create_replaces_local_settings_after_yes(
    make_ctx, cloud, env, asker, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    update_env({**LOCAL, "OTHER": "kept"}, tmp_path / ".env")
    aura.run(make_ctx(env, assume_yes=False), "create")
    assert len(asker.prompts) == 2
    values = read_env_file(tmp_path / ".env")
    assert values["NEO4J_URI"] == AURA_URI
    assert values["NEO4J_PASSWORD"] == PASSWORD
    assert values["OTHER"] == "kept"


def test_create_without_local_settings_asks_once(make_ctx, cloud, env, asker) -> None:  # type: ignore[no-untyped-def]
    aura.run(make_ctx(env, assume_yes=False), "create")
    assert len(asker.prompts) == 1
    assert "Aura Free costs nothing" in asker.prompts[0]


def test_create_professional_needs_a_region(make_ctx, cloud, env) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="AURA_REGION"):
        aura.run(make_ctx({**env, "AURA_TIER": "professional"}), "create")
    assert not _calls(cloud, *CREATE)


def test_create_professional_passes_the_size(make_ctx, cloud, env, asker) -> None:  # type: ignore[no-untyped-def]
    settings = {**env, "AURA_TIER": "professional", "AURA_REGION": "eastus"}
    aura.run(make_ctx(settings, assume_yes=False), "create")
    create = _calls(cloud, *CREATE)[0]
    assert create[-6:] == ["--cloud-provider", "azure", "--region", "eastus",
                           "--memory", "1GB"]  # fmt: skip
    assert "$65 per GB per month" in asker.prompts[0]


def test_create_passes_the_client_credential(make_ctx, cloud, env) -> None:  # type: ignore[no-untyped-def]
    aura.run(make_ctx({**env, "AURA_CLIENT_CREDENTIAL": "client"}), "create")
    assert _calls(cloud, *LIST)[0][4:10] == [*SCOPE, "--credential", "client"]


def test_create_error_never_quotes_the_output(
    make_ctx, shell, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = Completed(0, f"password: {PASSWORD}\n")
    with pytest.raises(InfraError) as caught:
        aura.run(make_ctx(env), "create")
    assert PASSWORD not in str(caught.value)
    assert caught.value.__cause__ is None
    assert "may exist now" in str(caught.value)
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    assert not (tmp_path / ".env").exists()


def test_create_failure_never_prints_stdout(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = Completed(1, PASSWORD, "quota reached\n")
    with pytest.raises(InfraError) as caught:
        aura.run(make_ctx(env), "create")
    assert PASSWORD not in str(caught.value)
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    assert "quota reached" in captured.err


def test_create_through_the_cli_never_prints_the_password(
    make_ctx, cloud, env, capsys
) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(env)
    assert cli.main(["neo4j", "aura", "create", "--yes"], lambda **_: ctx) == 0
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err


def test_create_dry_run_changes_nothing(make_ctx, shell, env, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert aura.run(make_ctx(env, dry_run=True), "create") == 0
    assert shell.calls == []
    assert not (tmp_path / ".env").exists()
    captured = capsys.readouterr()
    assert "+ neo4j-cli aura instance create --organization-id org" in captured.err
    assert "[dry-run] Would write AURA_INSTANCE_ID, NEO4J_PASSWORD" in captured.err
    assert "<secret>" not in captured.out + captured.err
    assert "AURA_INSTANCE_ID=<instance-id>" in captured.out


# show, pause, resume


def test_show_pause_resume_need_the_instance_id(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    for action in ("show", "pause", "resume", "delete"):
        with pytest.raises(InfraError, match="AURA_INSTANCE_ID"):
            aura.run(make_ctx(env), action)
    assert shell.calls == []


def test_show_pause_resume_commands(make_ctx, shell, env, asker) -> None:  # type: ignore[no-untyped-def]
    settings = {**env, "AURA_INSTANCE_ID": INSTANCE}
    aura.run(make_ctx(settings), "show")
    aura.run(make_ctx(settings), "pause")
    aura.run(make_ctx(settings, assume_yes=False), "resume")
    assert shell.calls == [
        ["neo4j-cli", "aura", "instance", "get", INSTANCE, *SCOPE, "--format", "json"],
        ["neo4j-cli", "aura", "instance", "pause", INSTANCE, *SCOPE, "--rw"],
        ["neo4j-cli", "aura", "instance", "resume", INSTANCE, *SCOPE, "--wait",
         "--rw"],
    ]  # fmt: skip
    assert len(asker.prompts) == 1
    assert "bills at the full rate again" in asker.prompts[0]


# smoke


def test_smoke_passes_and_writes_a_log(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("neo4j-cli", "query")] = _ok({"rows": [{"ok": 1}]})
    ctx = make_ctx(env)
    assert aura.run(ctx, "smoke") == 0
    assert shell.calls == [["neo4j-cli", "query", "RETURN 1 AS ok", "--credential",
                            "semantic-pharma-aura", "--format", "json"]]  # fmt: skip
    assert "RESULT PASS" in capsys.readouterr().out
    assert len(list(ctx.log_dir.glob("neo4j_smoke_aura_*.log"))) == 1


def test_smoke_fails_on_a_paused_instance(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("neo4j-cli", "query")] = Completed(1, "", "connection refused\n")
    assert aura.run(make_ctx(env), "smoke") == 1
    out = capsys.readouterr().out
    assert "RESULT FAIL" in out
    assert "pharma-infra neo4j aura resume" in out


# delete


def test_delete_empties_the_aura_settings(make_ctx, cloud, env, tmp_path) -> None:  # type: ignore[no-untyped-def]
    aura.run(make_ctx(env), "create")
    update_env({"NEO4J_DATABASE": "neo4j"}, tmp_path / ".env")
    cloud.calls.clear()
    assert aura.run(make_ctx(env), "delete") == 0
    assert cloud.calls == [["neo4j-cli", "aura", "instance", "delete", INSTANCE,
                            *SCOPE, "--rw", "--yes", "--force"]]  # fmt: skip
    values = read_env_file(tmp_path / ".env")
    assert values == {
        "AURA_INSTANCE_ID": "",
        "NEO4J_URI": "",
        "NEO4J_USERNAME": "",
        "NEO4J_PASSWORD": "",
        "NEO4J_DATABASE": "neo4j",
    }


def test_delete_keeps_local_docker_settings(
    make_ctx, shell, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    update_env({**LOCAL, "AURA_INSTANCE_ID": INSTANCE}, tmp_path / ".env")
    assert aura.run(make_ctx(env), "delete") == 0
    values = read_env_file(tmp_path / ".env")
    assert values == {**LOCAL, "AURA_INSTANCE_ID": ""}
    assert "Keeping the NEO4J_* settings" in capsys.readouterr().err


def test_delete_keeps_an_id_set_only_in_the_shell(
    make_ctx, shell, env, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    update_env({**LOCAL, "AURA_INSTANCE_ID": "other"}, tmp_path / ".env")
    aura.run(make_ctx({**env, "AURA_INSTANCE_ID": INSTANCE}), "delete")
    assert _after(shell.calls[0], "delete") == INSTANCE
    assert read_env_file(tmp_path / ".env") == {**LOCAL, "AURA_INSTANCE_ID": "other"}


def test_delete_asks_first(make_ctx, shell, env, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    settings = {**env, "AURA_INSTANCE_ID": INSTANCE}
    with pytest.raises(InfraError, match="Stopped by user"):
        aura.run(make_ctx(settings, assume_yes=False), "delete")
    assert shell.calls == []
    assert "all its data" in asker.prompts[0]


# setup


def test_needs_the_aura_scope(make_ctx, env) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="AURA_ORGANIZATION_ID AURA_PROJECT_ID"):
        aura.run(make_ctx(), "show")


def test_needs_neo4j_cli(make_ctx, tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="neo4j-cli is not installed"):
        aura.run(
            make_ctx({"AURA_ORGANIZATION_ID": "o", "AURA_PROJECT_ID": "p"}), "show"
        )


def test_cli_parses_aura() -> None:
    args = cli.build_parser().parse_args(["neo4j", "aura", "smoke", "--dry-run"])
    assert (args.command, args.action, args.dry_run) == ("aura", "smoke", True)
