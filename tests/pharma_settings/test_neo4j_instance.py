"""``PHARMA_NEO4J_INSTANCE``: which Neo4j instance a command connects to."""

from __future__ import annotations

import pytest

from pharma_settings.neo4j_instance import (
    INSTANCE_VAR,
    Neo4jInstance,
    Neo4jInstanceError,
    neo4j_instance,
)


@pytest.mark.parametrize("env", [{}, {INSTANCE_VAR: ""}])
def test_unset_or_empty_selects_no_instance(env: dict[str, str]) -> None:
    assert neo4j_instance(env) is None


@pytest.mark.parametrize(
    ("value", "instance"),
    [("scored", Neo4jInstance.SCORED), ("dev", Neo4jInstance.DEV)],
)
def test_each_valid_value_selects_its_instance(
    value: str, instance: Neo4jInstance
) -> None:
    assert neo4j_instance({INSTANCE_VAR: value}) is instance


@pytest.mark.parametrize("value", ["prod", "Dev", "SCORED", " dev", "dev ", "1"])
def test_any_other_value_raises_and_names_both_valid_values(value: str) -> None:
    with pytest.raises(Neo4jInstanceError) as caught:
        neo4j_instance({INSTANCE_VAR: value})
    message = str(caught.value)
    assert INSTANCE_VAR in message
    assert "'scored'" in message
    assert "'dev'" in message


def test_the_reader_reads_only_the_mapping_it_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(INSTANCE_VAR, "dev")
    assert neo4j_instance({}) is None
