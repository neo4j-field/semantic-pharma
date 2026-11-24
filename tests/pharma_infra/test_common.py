"""Shared ``pharma-infra`` behavior ported from infra/common.sh."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_infra.common import Completed, Context, InfraError, read_env_file


def test_read_env_file_follows_source_rules(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment line\n"
        "\n"
        "FABRIC_CAPACITY_SKU=                   # default F2\n"
        "AZURE_LOCATION=eastus2  # same region\n"
        "export FABRIC_WORKSPACE_NAME=pharma-ws\n"
        "FABRIC_CAPACITY_ADMINS='a@x.com, b@x.com'\n"
        'FABRIC_LAKEHOUSE_NAME="SUPPLY_DEMO"\n'
    )
    assert read_env_file(env_file) == {
        "FABRIC_CAPACITY_SKU": "",
        "AZURE_LOCATION": "eastus2",
        "FABRIC_WORKSPACE_NAME": "pharma-ws",
        "FABRIC_CAPACITY_ADMINS": "a@x.com, b@x.com",
        "FABRIC_LAKEHOUSE_NAME": "SUPPLY_DEMO",
    }


def test_read_env_file_rejects_bad_lines(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("NOT AN ASSIGNMENT\n")
    with pytest.raises(InfraError, match=r"\.env:1: expected NAME=value"):
        read_env_file(env_file)


def test_env_file_wins_over_the_shell(tmp_path: Path) -> None:
    env_file = tmp_path / "custom.env"
    env_file.write_text("AZURE_LOCATION=westus3\nFABRIC_CAPACITY_SKU=\n")
    ctx = Context.create(
        dry_run=False,
        assume_yes=False,
        environ={
            "PHARMA_ENV_FILE": str(env_file),
            "AZURE_LOCATION": "eastus",
            "FABRIC_CAPACITY_SKU": "F4",
            "OTHER": "kept",
        },
    )
    assert ctx.get("AZURE_LOCATION") == "westus3"
    assert ctx.get("FABRIC_CAPACITY_SKU") == ""
    assert ctx.get("OTHER") == "kept"


def test_require_env_names_every_missing_setting(make_ctx) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"A": "1", "B": ""})
    with pytest.raises(InfraError) as err:
        ctx.require_env("A", "B", "C")
    assert str(err.value) == "Set these variables (see infra/env.example): B C"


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


def test_require_cmd(make_ctx) -> None:  # type: ignore[no-untyped-def]
    make_ctx().require_cmd("az", "fab")
    with pytest.raises(InfraError, match="not-a-tool is not installed"):
        make_ctx().require_cmd("not-a-tool")
    make_ctx(dry_run=True).require_cmd("not-a-tool")


def test_run_prints_and_dry_run_skips(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    assert make_ctx(dry_run=True).run(["fab", "mkdir", "a b"]) == 0
    assert shell.calls == []
    assert "+ fab mkdir 'a b'" in capsys.readouterr().err
    shell.responses[("fab",)] = Completed(3)
    with pytest.raises(InfraError, match="fab failed with exit code 3"):
        make_ctx().run(["fab", "ls"])
    assert make_ctx().run(["fab", "ls"], check=False) == 3


def test_capture_and_probe(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "get")] = Completed(0, '"abc"\n')
    shell.responses[("az",)] = Completed(1)
    ctx = make_ctx()
    assert ctx.capture("<id>", ["fab", "get", "x"]) == '"abc"\n'
    assert ctx.probe(["az", "show"]) is False
    dry = make_ctx(dry_run=True)
    assert dry.capture("<id>", ["fab", "get", "x"]) == "<id>"
    assert dry.probe(["fab", "exists"]) is False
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
