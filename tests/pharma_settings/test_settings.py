"""``pharma_settings``: reading, loading and updating the root ``.env``."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from pharma_settings import (
    ENV_FILE_VAR,
    EnvFileError,
    env_path,
    load_env,
    read_env_file,
    shell_overrides,
    update_env,
)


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
    with pytest.raises(EnvFileError, match=r"\.env:1: expected NAME=value"):
        read_env_file(env_file)


def test_env_path_prefers_the_variable(tmp_path: Path) -> None:
    assert env_path({ENV_FILE_VAR: str(tmp_path / "x.env")}) == tmp_path / "x.env"
    assert env_path({}).name == ".env"


def test_load_env_keeps_shell_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=file\nB=file\n")
    environ = {ENV_FILE_VAR: str(env_file), "A": "shell"}
    assert load_env(environ) == env_file
    assert environ["A"] == "shell"
    assert environ["B"] == "file"


def test_load_env_requires_a_named_file(tmp_path: Path) -> None:
    with pytest.raises(EnvFileError, match="does not exist"):
        load_env({ENV_FILE_VAR: str(tmp_path / "missing.env")})


def test_shell_overrides_lists_names_only(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=file\nB=same\nC=file\n")
    environ = {"A": "shell", "B": "same"}
    assert shell_overrides(environ, env_file) == ["A"]


def test_update_env_replaces_in_place_and_keeps_comments(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("# top\nA=old   # why A\nB='quoted # not a comment'\nC=c\n")
    update_env({"A": "new", "B": "plain"}, env_file)
    assert env_file.read_text() == "# top\nA=new   # why A\nB=plain\nC=c\n"


def test_update_env_appends_new_names_under_the_note(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("A=a\n")
    update_env({"NEW": "has space", "EMPTY": ""}, env_file, note="Written by x")
    assert env_file.read_text() == ("A=a\n\n# Written by x\nNEW='has space'\nEMPTY=\n")
    assert read_env_file(env_file) == {"A": "a", "NEW": "has space", "EMPTY": ""}


def test_update_env_creates_the_file_mode_600(tmp_path: Path) -> None:
    env_file = tmp_path / "sub" / ".env"
    update_env({"A": "a"}, env_file)
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    env_file.chmod(0o644)
    update_env({"A": "b"}, env_file)
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600


def test_update_env_follows_a_symlink(tmp_path: Path) -> None:
    real = tmp_path / ".env"
    real.write_text("A=a\n")
    link = tmp_path / "infra.env"
    link.symlink_to(real)
    update_env({"A": "b"}, link)
    assert link.is_symlink()
    assert read_env_file(real) == {"A": "b"}


def test_update_env_rejects_line_breaks_and_bad_names(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    with pytest.raises(EnvFileError, match="line break"):
        update_env({"A": "x\ny"}, env_file)
    with pytest.raises(EnvFileError, match="not a valid variable name"):
        update_env({"1A": "x"}, env_file)
    assert not env_file.exists()
