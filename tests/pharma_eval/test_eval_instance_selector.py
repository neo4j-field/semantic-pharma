"""pharma-eval always uses the default Neo4j instance, the NEO4J_* names.

It refuses to start when PHARMA_NEO4J_INSTANCE holds any non-empty value, from
the shell or from the settings file. An empty value counts as unset. The
refusal comes before argument parsing and before any connection or model call.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from pharma_eval.agent import cli as eval_cli
from pharma_eval.agent.arm_adapters import neo4j_settings, refuse_instance_selector
from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.llm import AnthropicMessagesClient
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_OK
from pharma_settings import ENV_FILE_VAR
from pharma_settings.neo4j_instance import INSTANCE_VAR

VALUES = ["dev", "scored", "Dev"]


def _no_live(*args: object, **kwargs: object) -> None:
    raise AssertionError("pharma-eval reached a connection or model call")


def _block_live_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    # dry-run builds DryRunLLM. run reads neo4j_settings, opens neo_graph and
    # builds the gateway client. Any of these raising proves the refusal ran first.
    monkeypatch.setattr(eval_cli, "DryRunLLM", _no_live)
    monkeypatch.setattr(eval_cli, "neo4j_settings", _no_live)
    monkeypatch.setattr(eval_cli, "neo_graph", _no_live)
    monkeypatch.setattr(AnthropicMessagesClient, "for_gateway", _no_live)


def _env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, text: str) -> None:
    path = tmp_path / "settings.env"
    path.write_text(text)
    monkeypatch.setenv(ENV_FILE_VAR, str(path))


def _assert_refused(err: str, value: str) -> None:
    assert err.startswith("pharma-eval: ")
    assert INSTANCE_VAR in err
    assert value not in err


@pytest.mark.parametrize("value", VALUES)
def test_a_selector_in_the_shell_is_refused_before_any_call(
    value: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _env_file(tmp_path, monkeypatch, "")
    monkeypatch.setenv(INSTANCE_VAR, value)
    _block_live_calls(monkeypatch)
    rc = eval_cli.main(["dry-run", "--results-dir", str(tmp_path / "out")])
    assert rc == EXIT_CONFIG
    _assert_refused(capsys.readouterr().err, value)
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("value", VALUES)
def test_a_selector_in_the_settings_file_is_refused_before_any_call(
    value: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _env_file(tmp_path, monkeypatch, f"{INSTANCE_VAR}={value}\n")
    # setenv then delenv, so teardown removes the value load_settings copies in.
    monkeypatch.setenv(INSTANCE_VAR, "")
    monkeypatch.delenv(INSTANCE_VAR)
    _block_live_calls(monkeypatch)
    rc = eval_cli.main(["dry-run", "--results-dir", str(tmp_path / "out")])
    assert rc == EXIT_CONFIG
    _assert_refused(capsys.readouterr().err, value)
    assert not (tmp_path / "out").exists()


def test_the_refusal_comes_before_argument_parsing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # --help would print usage and exit 0 if the parser ran first.
    _env_file(tmp_path, monkeypatch, "")
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    assert eval_cli.main(["--help"]) == EXIT_CONFIG
    captured = capsys.readouterr()
    assert "usage" not in captured.out
    _assert_refused(captured.err, "dev")


def test_an_empty_selector_in_the_shell_counts_as_unset(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _env_file(tmp_path, monkeypatch, "")
    monkeypatch.setenv(INSTANCE_VAR, "")
    monkeypatch.chdir(root)
    assert eval_cli.main(["dry-run", "--results-dir", str(tmp_path)]) == EXIT_OK
    assert (tmp_path / "runs.jsonl").is_file()
    assert INSTANCE_VAR not in capsys.readouterr().err


def test_an_empty_shell_selector_wins_over_the_settings_file(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # load_settings never overrides the shell, so the file's dev selector is
    # ignored and the run reads the default instance's NEO4J_* names.
    fake = {
        "NEO4J_URI": "neo4j+s://fake.example.invalid",
        "NEO4J_USERNAME": "fake-user",
        "NEO4J_PASSWORD": "fake-password",
    }
    lines = [f"{INSTANCE_VAR}=dev", *(f"{k}={v}" for k, v in fake.items())]
    _env_file(tmp_path, monkeypatch, "\n".join(lines) + "\n")
    monkeypatch.setenv(INSTANCE_VAR, "")
    # setenv then delenv, so teardown removes the values load_settings copies in.
    for name in fake:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.setattr(eval_cli, "neo_graph", _no_live)
    monkeypatch.setattr(AnthropicMessagesClient, "for_gateway", _no_live)
    monkeypatch.chdir(root)
    assert eval_cli.main(["dry-run", "--results-dir", str(tmp_path)]) == EXIT_OK
    err = capsys.readouterr().err
    assert INSTANCE_VAR not in err
    assert "pharma-eval: " not in err
    assert os.environ[INSTANCE_VAR] == ""
    # The settings cmd_run connects with, read from what main loaded.
    settings = neo4j_settings()
    assert settings.uri == fake["NEO4J_URI"]
    assert settings.username == fake["NEO4J_USERNAME"]
    assert settings.instance is None


@pytest.mark.parametrize("value", VALUES)
def test_refuse_instance_selector_raises_for_any_value(value: str) -> None:
    with pytest.raises(ConfigError) as caught:
        refuse_instance_selector({INSTANCE_VAR: value})
    assert INSTANCE_VAR in str(caught.value)
    assert value not in str(caught.value)


@pytest.mark.parametrize("env", [{}, {INSTANCE_VAR: ""}, {"NEO4J_URI": "x"}])
def test_refuse_instance_selector_accepts_an_unset_or_empty_selector(
    env: dict[str, str],
) -> None:
    refuse_instance_selector(env)
