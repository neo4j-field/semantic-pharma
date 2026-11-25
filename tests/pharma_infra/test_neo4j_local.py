"""``pharma-infra neo4j local`` with a fake docker."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, Context, InfraError
from pharma_infra.neo4j import local
from pharma_settings import read_env_file, update_env

PASSWORD = "local-pw-5e1b2d"
INSPECT = ("docker", "container", "inspect")
NO_SUCH = Completed(1, "", "Error: No such container: semantic-pharma-neo4j\n")
RUN_ARGS = [
    "docker", "run", "--detach", "--name", "semantic-pharma-neo4j",
    "--publish", "127.0.0.1:47687:7687",
    "--publish", "127.0.0.1:47474:7474",
    "--env", "NEO4J_AUTH",
    "--env", "NEO4J_ACCEPT_LICENSE_AGREEMENT=yes",
    "--volume", "semantic-pharma-neo4j:/data",
    "neo4j:2026.06.0-enterprise",
]  # fmt: skip


@dataclass
class EnvRecorder:
    """Wraps the fake shell and keeps the environment of every command."""

    inner: Any
    envs: list[dict[str, str]] = field(default_factory=list)

    def __call__(
        self, args: Sequence[str], env: Mapping[str, str], *, capture: bool
    ) -> Completed:
        self.envs.append(dict(env))
        result: Completed = self.inner(args, env, capture=capture)
        return result


@pytest.fixture
def env(make_ctx, tmp_path: Path) -> dict[str, str]:  # type: ignore[no-untyped-def]
    """Stub docker on PATH and the password."""
    stub = tmp_path / "bin" / "docker"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    return {"NEO4J_PASSWORD": PASSWORD}


def _state(shell, state: str | None) -> None:  # type: ignore[no-untyped-def]
    shell.responses[INSPECT] = NO_SUCH if state is None else Completed(0, state + "\n")


def _recording(ctx: Context) -> EnvRecorder:
    recorder = EnvRecorder(ctx.shell)
    ctx.shell = recorder
    return recorder


# start


def test_start_runs_a_new_container(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    _state(shell, None)
    ctx = make_ctx({**env, "NEO4J_URI": "bolt://127.0.0.1:47687"})
    recorder = _recording(ctx)
    assert local.run(ctx, "start") == 0
    assert shell.calls[1] == RUN_ARGS
    assert recorder.envs[1]["NEO4J_AUTH"] == f"neo4j/{PASSWORD}"
    assert "NEO4J_AUTH" not in ctx.env
    captured = capsys.readouterr()
    assert PASSWORD not in captured.out + captured.err
    assert "+ docker run --detach --name semantic-pharma-neo4j" in captured.err


def test_start_uses_the_username_setting(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    _state(shell, None)
    ctx = make_ctx({**env, "NEO4J_USERNAME": "admin", "NEO4J_URI": "bolt://x"})
    recorder = _recording(ctx)
    local.run(ctx, "start")
    assert recorder.envs[1]["NEO4J_AUTH"] == f"admin/{PASSWORD}"


def test_start_needs_a_password_for_a_new_container(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    _state(shell, None)
    with pytest.raises(InfraError, match="NEO4J_PASSWORD"):
        local.run(make_ctx({"NEO4J_URI": "bolt://x"}), "start")
    assert not shell.ran("docker", "run")


@pytest.mark.parametrize(
    ("state", "command"),
    [("exited", "start"), ("created", "start"), ("paused", "unpause")],
)
def test_start_reuses_a_stopped_container(make_ctx, shell, env, state, command) -> None:  # type: ignore[no-untyped-def]
    _state(shell, state)
    local.run(make_ctx({"NEO4J_URI": "bolt://x"}), "start")
    assert shell.calls[1] == ["docker", command, "semantic-pharma-neo4j"]
    assert not shell.ran("docker", "run")


def test_start_leaves_a_running_container_alone(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    _state(shell, "running")
    local.run(make_ctx({**env, "NEO4J_URI": "bolt://x"}), "start")
    assert len(shell.calls) == 1
    assert "already running" in capsys.readouterr().err


def test_start_stops_on_a_dead_container(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    _state(shell, "dead")
    with pytest.raises(InfraError, match="docker rm semantic-pharma-neo4j"):
        local.run(make_ctx(env), "start")


def test_start_reports_a_docker_error(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    shell.responses[INSPECT] = Completed(1, "", "Cannot connect to the Docker daemon\n")
    with pytest.raises(InfraError, match="Cannot connect to the Docker daemon"):
        local.run(make_ctx(env), "start")
    assert len(shell.calls) == 1


def test_start_fails_when_docker_run_fails(make_ctx, shell, env) -> None:  # type: ignore[no-untyped-def]
    _state(shell, None)
    shell.responses[("docker", "run")] = Completed(125)
    with pytest.raises(InfraError, match="docker run failed with exit code 125"):
        local.run(make_ctx({**env, "NEO4J_URI": "bolt://x"}), "start")


# the .env offer


def test_start_writes_the_uri_when_env_has_none(make_ctx, shell, env, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _state(shell, None)
    update_env({"NEO4J_PASSWORD": PASSWORD, "OTHER": "kept"}, tmp_path / ".env")
    local.run(make_ctx(), "start")
    assert read_env_file(tmp_path / ".env") == {
        "NEO4J_PASSWORD": PASSWORD,
        "OTHER": "kept",
        "NEO4J_URI": "bolt://127.0.0.1:47687",
        "NEO4J_USERNAME": "neo4j",
    }


def test_start_never_replaces_a_uri(make_ctx, shell, env, asker, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _state(shell, "running")
    aura = {"NEO4J_URI": "neo4j+s://abc.databases.neo4j.io", "NEO4J_USERNAME": "x"}
    update_env(aura, tmp_path / ".env")
    local.run(make_ctx(assume_yes=False), "start")
    assert asker.prompts == []
    assert read_env_file(tmp_path / ".env") == aura


def test_start_keeps_running_when_the_offer_is_declined(  # type: ignore[no-untyped-def]
    make_ctx, shell, env, asker, tmp_path, capsys
) -> None:
    _state(shell, "exited")
    asker.answer = "no"
    assert local.run(make_ctx(env, assume_yes=False), "start") == 0
    assert "has no NEO4J_URI" in asker.prompts[0]
    assert not (tmp_path / ".env").exists()
    assert "NEO4J_URI=bolt://127.0.0.1:47687" in capsys.readouterr().err


def test_start_offer_without_a_terminal_prints_the_lines(  # type: ignore[no-untyped-def]
    make_ctx, shell, env, tmp_path, capsys
) -> None:
    _state(shell, "running")
    local.run(make_ctx(env, assume_yes=False, interactive=False), "start")
    assert not (tmp_path / ".env").exists()
    assert "Add these lines by hand" in capsys.readouterr().err


def test_start_dry_run_changes_nothing(make_ctx, shell, env, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert local.run(make_ctx(env, dry_run=True), "start") == 0
    assert shell.calls == []
    assert not (tmp_path / ".env").exists()
    captured = capsys.readouterr()
    assert "+ docker run --detach" in captured.err
    assert "[dry-run] Would write NEO4J_URI, NEO4J_USERNAME" in captured.err
    assert PASSWORD not in captured.out + captured.err


# stop and status


def test_stop_keeps_the_volume(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    _state(shell, "running")
    local.run(make_ctx(), "stop")
    assert shell.calls[1] == ["docker", "stop", "semantic-pharma-neo4j"]
    assert not shell.ran("docker", "rm")
    assert not shell.ran("docker", "volume")
    assert "keeps the data" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("state", "text"), [(None, "does not exist"), ("exited", "already stopped")]
)
def test_stop_does_nothing_when_not_running(  # type: ignore[no-untyped-def]
    make_ctx, shell, env, capsys, state, text
) -> None:
    _state(shell, state)
    local.run(make_ctx(), "stop")
    assert len(shell.calls) == 1
    assert text in capsys.readouterr().err


def test_stop_dry_run_prints_the_stop(make_ctx, shell, env, capsys) -> None:  # type: ignore[no-untyped-def]
    local.run(make_ctx(dry_run=True), "stop")
    assert shell.calls == []
    assert "+ docker stop semantic-pharma-neo4j" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("state", "shown"), [("running", "running"), (None, "missing")]
)
def test_status_prints_the_state_and_uri(  # type: ignore[no-untyped-def]
    make_ctx, shell, env, capsys, state, shown
) -> None:
    _state(shell, state)
    assert local.run(make_ctx(), "status") == 0
    assert capsys.readouterr().out == (
        f"semantic-pharma-neo4j: {shown}\nBolt URI: bolt://127.0.0.1:47687\n"
    )


def test_needs_docker(make_ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="docker is not installed"):
        local.run(make_ctx(), "status")


def test_cli_parses_local() -> None:
    args = cli.build_parser().parse_args(["neo4j", "local", "status"])
    assert (args.command, args.action) == ("local", "status")
