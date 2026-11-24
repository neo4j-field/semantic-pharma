"""``pharma-infra neo4j aura`` with a fake neo4j-cli."""

from __future__ import annotations

import json
import stat
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, InfraError
from pharma_infra.neo4j import aura
from pharma_settings import ENV_FILE_VAR, read_env_file, update_env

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
DELETE = ("neo4j-cli", "aura", "instance", "delete")
GET = ("neo4j-cli", "aura", "instance", "get")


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
    shell.responses[LIST] = _ok({"data": [{"name": "semantic-pharma", "id": INSTANCE}]})
    shell.responses[GET] = _ok({"data": {"id": INSTANCE, "connection_url": AURA_URI}})
    assert aura.run(make_ctx(env), "create") == 0
    assert not _calls(shell, *CREATE)
    assert _calls(shell, *GET) == [[*GET, INSTANCE, *SCOPE, "--format", "json"]]
    assert read_env_file(tmp_path / ".env") == {
        "AURA_INSTANCE_ID": INSTANCE,
        "NEO4J_URI": AURA_URI,
    }
    captured = capsys.readouterr()
    assert captured.out == f"AURA_INSTANCE_ID={INSTANCE}\nNEO4J_URI={AURA_URI}\n"
    assert f"already exists with id {INSTANCE}" in captured.err
    assert "NEO4J_PASSWORD" in captured.err


def test_create_reuse_keeps_a_different_uri(
    make_ctx, shell, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    update_env(LOCAL, tmp_path / ".env")
    shell.responses[LIST] = _ok({"data": [{"name": "semantic-pharma", "id": INSTANCE}]})
    shell.responses[GET] = _ok({"data": {"id": INSTANCE, "connection_url": AURA_URI}})
    aura.run(make_ctx(env), "create")
    assert read_env_file(tmp_path / ".env") == {**LOCAL, "AURA_INSTANCE_ID": INSTANCE}
    err = capsys.readouterr().err
    assert "WARN: NEO4J_URI in" in err
    assert LOCAL["NEO4J_URI"] not in err
    assert AURA_URI not in err


def test_create_reuse_dry_run_only_prints_the_get(
    make_ctx, shell, env, tmp_path, capsys, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(
        aura, "LIST_PLACEHOLDER", '{"data":[{"name":"semantic-pharma","id":"x"}]}'
    )
    assert aura.run(make_ctx(env, dry_run=True), "create") == 0
    assert shell.calls == []
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    assert "+ neo4j-cli aura instance get x --organization-id org" in err
    assert "[dry-run] Would write AURA_INSTANCE_ID to" in err
    assert "[dry-run] Would write NEO4J_URI to" in err


@pytest.mark.parametrize(
    ("reply", "error"),
    [
        (Completed(1, "", "Error: unauthorized\n"), "exit code 1"),
        (Completed(0, "not json\n"), "did not print JSON"),
    ],
)
def test_create_reuse_saves_the_id_when_get_fails(
    make_ctx, shell, env, tmp_path, capsys, reply, error
) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": [{"name": "semantic-pharma", "id": INSTANCE}]})
    shell.responses[GET] = reply
    with pytest.raises(InfraError, match=error):
        aura.run(make_ctx(env), "create")
    assert read_env_file(tmp_path / ".env") == {"AURA_INSTANCE_ID": INSTANCE}
    assert "WARN: Saved AURA_INSTANCE_ID" in capsys.readouterr().err


def test_create_main_exits_1_when_reuse_get_fails(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": [{"name": "semantic-pharma", "id": INSTANCE}]})
    shell.responses[GET] = Completed(1, "", "Error: unauthorized\n")
    ctx = make_ctx(env)
    assert cli.main(["neo4j", "aura", "create", "--yes"], lambda **_: ctx) == 1


def test_create_reuse_skips_an_instance_without_an_id(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": [{"name": "semantic-pharma", "id": None}]})
    shell.responses[CREATE] = _created()
    aura.run(make_ctx(env), "create")
    assert _calls(shell, *CREATE)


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
    assert "did not print JSON" in str(caught.value)
    assert "may exist now" in str(caught.value)
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    assert not (tmp_path / ".env").exists()
    _assert_saved_output(tmp_path, str(caught.value), f"password: {PASSWORD}\n")


def _assert_saved_output(tmp_path: Path, message: str, text: str) -> None:
    """One mode 600 output file next to .env, named in ``message``."""
    (saved,) = tmp_path.glob(".aura-create-*.json")
    assert str(saved) in message
    assert "password" in message
    assert "Copy NEO4J_URI, NEO4J_USERNAME and NEO4J_PASSWORD" in message
    assert saved.read_text() == text
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600


class _FixedTime(datetime):
    """``datetime.now`` frozen, so two saves land in the same second."""

    @classmethod
    def now(cls, tz=None):  # type: ignore[no-untyped-def]
        return datetime(2026, 11, 24, tzinfo=UTC)


def test_save_output_takes_a_new_name_on_a_clash(
    make_ctx, shell, env, tmp_path, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(aura, "datetime", _FixedTime)
    taken = tmp_path / ".aura-create-20261124T000000Z.json"
    taken.write_text("earlier")
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = Completed(0, f"password: {PASSWORD}\n")
    with pytest.raises(InfraError) as caught:
        aura.run(make_ctx(env), "create")
    assert taken.read_text() == "earlier"
    (saved,) = tmp_path.glob(".aura-create-20261124T000000Z-*.json")
    assert str(saved) in str(caught.value)
    assert saved.read_text() == f"password: {PASSWORD}\n"
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600


def test_save_output_failure_names_the_reason_not_the_output(
    make_ctx, shell, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    blocker = tmp_path / "blocker"
    blocker.write_text("")
    settings = {**env, ENV_FILE_VAR: str(blocker / ".env")}
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = Completed(0, f"password: {PASSWORD}\n")
    with pytest.raises(InfraError) as caught:
        aura.run(make_ctx(settings), "create")
    message = str(caught.value)
    assert message.startswith("Could not save the neo4j-cli aura instance create")
    assert "(File exists)" in message
    assert "may exist now" in message
    assert PASSWORD not in message
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err


@pytest.mark.parametrize(
    ("body", "missing"),
    [
        ({"id": INSTANCE, "connection_url": AURA_URI}, "password"),
        ({"id": INSTANCE, "connection_url": None, "password": PASSWORD},
         "connection_url"),
        ({"data": {"password": PASSWORD}}, "id, connection_url"),
    ],
)  # fmt: skip
def test_create_never_writes_a_missing_field(
    make_ctx, shell, env, tmp_path, capsys, body, missing
) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = _ok(body)
    with pytest.raises(InfraError, match=f"printed no {missing}\\.") as caught:
        aura.run(make_ctx(env), "create")
    assert not (tmp_path / ".env").exists()
    assert PASSWORD not in str(caught.value)
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    _assert_saved_output(tmp_path, str(caught.value), json.dumps(body) + "\n")


def test_create_failure_saves_stdout(make_ctx, shell, env, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = Completed(1, PASSWORD, "quota reached\n")
    with pytest.raises(InfraError, match="exit code 1") as caught:
        aura.run(make_ctx(env), "create")
    assert PASSWORD not in str(caught.value)
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    assert "quota reached" in captured.err
    assert not (tmp_path / ".env").exists()
    _assert_saved_output(tmp_path, str(caught.value), PASSWORD)


def test_create_failure_without_stdout_saves_nothing(
    make_ctx, shell, env, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    shell.responses[LIST] = _ok({"data": []})
    shell.responses[CREATE] = Completed(1, "\n", "quota reached\n")
    with pytest.raises(InfraError) as caught:
        aura.run(make_ctx(env), "create")
    assert str(caught.value) == "neo4j-cli failed with exit code 1"
    assert not list(tmp_path.glob(".aura-create-*"))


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
    assert not list(tmp_path.glob(".aura-create-*"))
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


def test_delete_counts_a_missing_instance_as_deleted(
    make_ctx, shell, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    update_env(
        {"AURA_INSTANCE_ID": INSTANCE, "NEO4J_URI": AURA_URI, "NEO4J_PASSWORD": "p"},
        tmp_path / ".env",
    )
    shell.responses[DELETE] = Completed(
        3, "", f"Error: instance {INSTANCE} not found\n"
    )
    assert aura.run(make_ctx(env), "delete") == 0
    assert read_env_file(tmp_path / ".env") == {
        "AURA_INSTANCE_ID": "",
        "NEO4J_URI": "",
        "NEO4J_PASSWORD": "",
    }
    assert "already deleted" in capsys.readouterr().err


@pytest.mark.parametrize(
    "reply",
    [
        Completed(1, "", f"Error: instance {INSTANCE} not found\n"),
        Completed(3, "", "Error: project proj not found\n"),
        Completed(3, "", f"Error: instance {INSTANCE} has an operation running\n"),
        Completed(1, "", "Error: unauthorized\n"),
    ],
)
def test_delete_fails_on_any_other_error(make_ctx, shell, env, tmp_path, reply) -> None:  # type: ignore[no-untyped-def]
    stored = {"AURA_INSTANCE_ID": INSTANCE, "NEO4J_URI": AURA_URI}
    update_env(stored, tmp_path / ".env")
    shell.responses[DELETE] = reply
    with pytest.raises(InfraError) as caught:
        aura.run(make_ctx(env), "delete")
    assert str(caught.value) == (
        f"neo4j-cli failed with exit code {reply.returncode}: {reply.stderr.strip()}"
    )
    assert read_env_file(tmp_path / ".env") == stored


def test_delete_asks_first(make_ctx, shell, env, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    settings = {**env, "AURA_INSTANCE_ID": INSTANCE}
    with pytest.raises(InfraError, match="Stopped by user"):
        aura.run(make_ctx(settings, assume_yes=False), "delete")
    assert shell.calls == []
    assert "all its data" in asker.prompts[0]


# setup


def test_create_needs_the_aura_scope(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="AURA_ORGANIZATION_ID AURA_PROJECT_ID"):
        aura.run(make_ctx(), "create")
    assert shell.calls == []


def test_other_actions_pass_only_the_scope_flags_that_are_set(
    make_ctx, shell, env
) -> None:  # type: ignore[no-untyped-def]
    for settings, scope in (
        ({}, []),
        ({"AURA_PROJECT_ID": "proj"}, ["--project-id", "proj"]),
        ({**env, "AURA_CLIENT_CREDENTIAL": "client"},
         [*SCOPE, "--credential", "client"]),
    ):  # fmt: skip
        shell.calls.clear()
        ctx = make_ctx({**settings, "AURA_INSTANCE_ID": INSTANCE})
        for action in ("show", "pause", "resume", "delete"):
            assert aura.run(ctx, action) == 0
        assert shell.calls == [
            [*GET, INSTANCE, *scope, "--format", "json"],
            ["neo4j-cli", "aura", "instance", "pause", INSTANCE, *scope, "--rw"],
            ["neo4j-cli", "aura", "instance", "resume", INSTANCE, *scope, "--wait",
             "--rw"],
            [*DELETE, INSTANCE, *scope, "--rw", "--yes", "--force"],
        ]  # fmt: skip


def test_smoke_needs_no_aura_scope(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("neo4j-cli", "query")] = _ok({"rows": [{"ok": 1}]})
    assert aura.run(make_ctx(), "smoke") == 0


def test_needs_neo4j_cli(make_ctx, tmp_path) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="neo4j-cli is not installed"):
        aura.run(
            make_ctx({"AURA_ORGANIZATION_ID": "o", "AURA_PROJECT_ID": "p"}), "show"
        )


def test_cli_parses_aura() -> None:
    args = cli.build_parser().parse_args(["neo4j", "aura", "smoke", "--dry-run"])
    assert (args.command, args.action, args.dry_run) == ("aura", "smoke", True)
