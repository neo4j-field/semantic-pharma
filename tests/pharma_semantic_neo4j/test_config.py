"""``Neo4jSettings.from_env`` under the ``PHARMA_NEO4J_INSTANCE`` selector."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from pharma_semantic.neo4j import cli
from pharma_semantic.neo4j.cli import main
from pharma_semantic.neo4j.config import Neo4jSettings, SettingsError
from pharma_settings import ENV_FILE_VAR
from pharma_settings.neo4j_instance import INSTANCE_VAR, Neo4jInstance

ONE = {
    "NEO4J_URI": "neo4j+s://one.example.io",
    "NEO4J_USERNAME": "one-user",
    "NEO4J_PASSWORD": "one-secret",
    "NEO4J_DATABASE": "one-db",
}
TWO = {
    "TWO_NEO4J_URI": "neo4j+s://two.example.io",
    "TWO_NEO4J_USERNAME": "two-user",
    "TWO_NEO4J_PASSWORD": "two-secret",
    "TWO_NEO4J_DATABASE": "two-db",
}
INSTANCE_ONE = Neo4jSettings(
    uri="neo4j+s://one.example.io",
    username="one-user",
    password=ONE["NEO4J_PASSWORD"],
    database="one-db",
)


def test_unset_selector_reads_neo4j_names_and_ignores_two() -> None:
    assert Neo4jSettings.from_env(ONE | TWO) == INSTANCE_ONE
    assert Neo4jSettings.from_env(ONE | TWO | {INSTANCE_VAR: ""}) == INSTANCE_ONE
    assert Neo4jSettings.from_env(ONE).instance is None


def test_scored_reads_neo4j_names() -> None:
    settings = Neo4jSettings.from_env(ONE | TWO | {INSTANCE_VAR: "scored"})
    assert settings == Neo4jSettings(
        uri="neo4j+s://one.example.io",
        username="one-user",
        password=ONE["NEO4J_PASSWORD"],
        database="one-db",
        instance=Neo4jInstance.SCORED,
    )


def test_dev_reads_two_names_and_ignores_neo4j_names() -> None:
    settings = Neo4jSettings.from_env(ONE | TWO | {INSTANCE_VAR: "dev"})
    assert settings == Neo4jSettings(
        uri="neo4j+s://two.example.io",
        username="two-user",
        password=TWO["TWO_NEO4J_PASSWORD"],
        database="two-db",
        instance=Neo4jInstance.DEV,
    )


def test_dev_database_defaults_without_reading_neo4j_database() -> None:
    env = ONE | TWO | {INSTANCE_VAR: "dev"}
    del env["TWO_NEO4J_DATABASE"]
    assert Neo4jSettings.from_env(env).database == "neo4j"


@pytest.mark.parametrize(
    "absent",
    [
        ("TWO_NEO4J_URI",),
        ("TWO_NEO4J_USERNAME",),
        ("TWO_NEO4J_PASSWORD",),
        ("TWO_NEO4J_URI", "TWO_NEO4J_PASSWORD"),
    ],
)
def test_dev_with_a_two_name_missing_raises_without_falling_back(
    absent: tuple[str, ...],
) -> None:
    env = ONE | {k: v for k, v in TWO.items() if k not in absent}
    with pytest.raises(SettingsError) as caught:
        Neo4jSettings.from_env(env | {INSTANCE_VAR: "dev"})
    assert str(caught.value) == f"missing environment variables: {', '.join(absent)}"
    # An empty value counts as missing too.
    with pytest.raises(SettingsError, match=absent[0]):
        Neo4jSettings.from_env(ONE | TWO | {absent[0]: "", INSTANCE_VAR: "dev"})


def test_a_bad_selector_raises_settings_error_naming_both_values() -> None:
    with pytest.raises(SettingsError) as caught:
        Neo4jSettings.from_env(ONE | TWO | {INSTANCE_VAR: "Dev"})
    assert "'scored'" in str(caught.value)
    assert "'dev'" in str(caught.value)


@pytest.mark.parametrize("selector", ["", "scored", "dev"])
def test_repr_hides_the_password(selector: str) -> None:
    text = repr(Neo4jSettings.from_env(ONE | TWO | {INSTANCE_VAR: selector}))
    assert "secret" not in text
    assert "password" not in text


@contextmanager
def _refuse(settings: Neo4jSettings) -> Iterator[None]:
    raise AssertionError("connected")
    yield


def test_a_bad_selector_exits_with_the_config_code(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(cli, "connect", _refuse)
    for name, value in (ONE | {INSTANCE_VAR: "staging"}).items():
        monkeypatch.setenv(name, value)
    assert main(["snapshot", "--out", "unused.cypher"]) == 2
    err = capsys.readouterr().err
    assert err.startswith("pharma-neo: ")
    assert "'scored'" in err and "'dev'" in err


def test_the_selector_from_the_settings_file_is_refused(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_file = tmp_path / "with-selector.env"
    env_file.write_text(f"{INSTANCE_VAR}=dev\n")
    monkeypatch.setenv(ENV_FILE_VAR, str(env_file))
    # setenv first, so teardown removes the value the file loads.
    monkeypatch.setenv(INSTANCE_VAR, "")
    monkeypatch.delenv(INSTANCE_VAR)
    monkeypatch.setattr(cli, "connect", _refuse)
    for name, value in (ONE | TWO).items():
        monkeypatch.setenv(name, value)
    assert main(["snapshot", "--out", "unused.cypher"]) == 2
    assert INSTANCE_VAR in capsys.readouterr().err


def test_an_empty_selector_line_in_the_settings_file_counts_as_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / "empty-selector.env"
    env_file.write_text(f"{INSTANCE_VAR}=\n")
    monkeypatch.setenv(ENV_FILE_VAR, str(env_file))
    # setenv first, so teardown removes the value the file loads.
    monkeypatch.setenv(INSTANCE_VAR, "")
    monkeypatch.delenv(INSTANCE_VAR)
    assert main(["render", "--out", str(tmp_path / "rendered")]) == 0


def test_an_empty_selector_in_the_shell_with_no_file_line_counts_as_unset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env_file = tmp_path / "no-selector.env"
    env_file.write_text("")
    monkeypatch.setenv(ENV_FILE_VAR, str(env_file))
    monkeypatch.setenv(INSTANCE_VAR, "")
    assert main(["render", "--out", str(tmp_path / "rendered")]) == 0
