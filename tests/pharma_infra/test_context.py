"""Shared ``pharma-infra`` behavior in ``pharma_infra.core.context``."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_infra.core.context import Completed, Context, InfraError
from pharma_settings import read_env_file


def test_create_with_environ_reads_no_file(tmp_path: Path) -> None:
    env_file = tmp_path / "custom.env"
    env_file.write_text("AZURE_LOCATION=westus3\n")
    ctx = Context.create(
        dry_run=False,
        assume_yes=False,
        environ={"PHARMA_ENV_FILE": str(env_file), "OTHER": "kept"},
    )
    assert ctx.get("AZURE_LOCATION") == ""
    assert ctx.get("OTHER") == "kept"
    assert ctx.env_file == env_file


def test_create_loads_the_file_and_the_shell_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / "custom.env"
    env_file.write_text("AZURE_LOCATION=westus3\nFABRIC_CAPACITY_SKU=F2\n")
    monkeypatch.setenv("PHARMA_ENV_FILE", str(env_file))
    monkeypatch.setenv("AZURE_LOCATION", "eastus")
    monkeypatch.delenv("FABRIC_CAPACITY_SKU", raising=False)
    ctx = Context.create(dry_run=False, assume_yes=False)
    assert ctx.get("AZURE_LOCATION") == "eastus"
    assert ctx.get("FABRIC_CAPACITY_SKU") == "F2"


def test_save_env_writes_the_file_and_the_context(make_ctx, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx()
    ctx.save_env({"NEW_ID": "id-1"}, "note")
    assert read_env_file(tmp_path / ".env") == {"NEW_ID": "id-1"}
    assert ctx.get("NEW_ID") == "id-1"
    err = capsys.readouterr().err
    assert "Wrote NEW_ID to" in err and "id-1" not in err


def test_save_env_dry_run_writes_nothing(make_ctx, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(dry_run=True)
    ctx.save_env({"NEW_ID": "id-1"}, "note")
    assert not (tmp_path / ".env").exists()
    assert ctx.get("NEW_ID") == ""
    assert "[dry-run] Would write NEW_ID" in capsys.readouterr().err


def test_read_and_change_skip_the_call_in_a_dry_run(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    calls: list[str] = []
    ctx = make_ctx(dry_run=True)
    assert ctx.read("get x", lambda: calls.append("read") or "real", "fake") == "fake"
    assert ctx.change("make x", lambda: calls.append("change")) is None
    assert calls == []
    err = capsys.readouterr().err
    assert "+ get x" in err and "+ make x" in err
    live = make_ctx()
    assert live.read("get x", lambda: "real", "fake") == "real"
    assert live.change("make x", lambda: "done") == "done"


def test_require_env_names_every_missing_setting(make_ctx) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"A": "1", "B": ""})
    with pytest.raises(InfraError) as err:
        ctx.require_env("A", "B", "C")
    assert str(err.value).endswith(".env (see .env.sample): B C")
    assert str(err.value).startswith("Set these variables in ")


def test_require_env_dry_run_uses_placeholders(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(dry_run=True)
    ctx.require_env("FABRIC_WORKSPACE_NAME")
    assert ctx.get("FABRIC_WORKSPACE_NAME") == "<FABRIC_WORKSPACE_NAME>"
    assert "Using placeholder" in capsys.readouterr().err


def test_default_env_only_fills_empty_values(make_ctx) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"SET": "mine", "EMPTY": ""})
    assert ctx.default_env("SET", "default") == "mine"
    assert ctx.default_env("EMPTY", "default") == "default"
    assert ctx.default_env("UNSET", "default") == "default"


def test_require_cmd(make_ctx, tmp_path: Path) -> None:  # type: ignore[no-untyped-def]
    stub = tmp_path / "bin" / "tool"
    stub.write_text("#!/bin/sh\nexit 0\n")
    stub.chmod(0o755)
    make_ctx().require_cmd("tool")
    with pytest.raises(InfraError, match="other is not installed"):
        make_ctx().require_cmd("tool", "other")
    with pytest.raises(InfraError, match="not-a-tool is not installed"):
        make_ctx().require_cmd("not-a-tool")
    make_ctx(dry_run=True).require_cmd("not-a-tool")


def test_run_prints_and_dry_run_skips(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    assert make_ctx(dry_run=True).run(["tool", "mkdir", "a b"]) == 0
    assert shell.calls == []
    assert "+ tool mkdir 'a b'" in capsys.readouterr().err
    shell.responses[("tool",)] = Completed(3)
    with pytest.raises(InfraError, match="tool failed with exit code 3"):
        make_ctx().run(["tool", "ls"])
    assert make_ctx().run(["tool", "ls"], check=False) == 3


def test_capture_and_probe(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("tool", "get")] = Completed(0, '"abc"\n')
    shell.responses[("other",)] = Completed(1)
    ctx = make_ctx()
    assert ctx.capture("<id>", ["tool", "get", "x"]) == '"abc"\n'
    assert ctx.probe(["other", "show"]) is False
    dry = make_ctx(dry_run=True)
    assert dry.capture("<id>", ["tool", "get", "x"]) == "<id>"
    assert dry.probe(["tool", "exists"]) is False
    assert len(shell.calls) == 2


def test_confirm(make_ctx, asker) -> None:  # type: ignore[no-untyped-def]
    make_ctx(dry_run=True, assume_yes=False).confirm("Create it?")
    make_ctx(assume_yes=True).confirm("Create it?")
    assert asker.prompts == []
    make_ctx(assume_yes=False).confirm("Create it?")
    assert asker.prompts == ["Create it? Type yes to continue: "]
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        make_ctx(assume_yes=False).confirm("Create it?")
    with pytest.raises(InfraError, match="Re-run with --yes"):
        make_ctx(assume_yes=False, interactive=False).confirm("Create it?")


def test_session_log_copies_output(make_ctx, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx()
    with ctx.session_log("fabric_smoke_load") as path:
        ctx.result("PASS", "it worked")
        ctx.log("to stderr")
    assert path is not None
    assert path.parent == tmp_path / "logs"
    assert path.name.startswith("fabric_smoke_load_")
    text = path.read_text()
    assert "RESULT PASS: it worked" in text
    assert "to stderr" in text
    assert "Git commit:" in text
    assert "RESULT PASS: it worked" in capsys.readouterr().out


def test_session_log_dry_run_writes_nothing(make_ctx, tmp_path) -> None:  # type: ignore[no-untyped-def]
    with make_ctx(dry_run=True).session_log("x") as path:
        assert path is None
    assert not (tmp_path / "logs").exists()
