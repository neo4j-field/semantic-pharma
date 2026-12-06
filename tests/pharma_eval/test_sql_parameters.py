"""Named parameters through the SQL backends: contract revision 3.1, P5 and P6.

A backend sends each value beside the statement, never inside its text. Steps
line "Named parameters, who builds" adds the keyword to the backends.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from pharma_eval.agent.config import Principal
from pharma_eval.agent.fakes import FakeSqlBackend
from pharma_eval.agent.sql_backends import (
    DbApiBackend,
    databricks_parameters,
    fetch_limited,
)
from pharma_semantic.neo4j.tool_warehouse import TypedNull
from pharma_semantic.shared.tool_contract import Platform

SQL = "SELECT :a AS a, :b AS b"
VALUES: dict[str, object] = {"a": "\\' OR 1=1 --", "b": TypedNull("STRING")}


@dataclass
class Cursor:
    calls: list[tuple[object, ...]] = field(default_factory=list)
    description: list[tuple[str]] = field(default_factory=lambda: [("a",)])

    def execute(self, *args: object) -> None:
        self.calls.append(args)

    def fetchmany(self, size: int) -> list[Any]:
        return [("x",)]

    def close(self) -> None:
        return None


@dataclass
class Connection:
    cursors: list[Cursor] = field(default_factory=list)

    def cursor(self) -> Cursor:
        self.cursors.append(Cursor())
        return self.cursors[-1]

    def close(self) -> None:
        return None


def test_fetch_limited_sends_the_parameters_beside_the_text() -> None:
    cursor = Cursor()
    fetch_limited(cursor, SQL, 5, {"a": "x"})
    fetch_limited(cursor, SQL, 5)
    assert cursor.calls == [(SQL, {"a": "x"}), (SQL,)]


def test_the_db_api_backend_prepares_the_parameters_for_its_driver(
    principal: Principal,
) -> None:
    conn = Connection()
    prepared: list[Mapping[str, object]] = []

    def prepare(values: Mapping[str, object]) -> list[str]:
        prepared.append(values)
        return ["prepared"]

    backend = DbApiBackend(
        platform=Platform.DATABRICKS,
        connect=lambda principal, timeout_s: conn,
        driver_errors=(RuntimeError,),
        prepare_parameters=prepare,
    )
    out = backend.execute(SQL, principal, 5, 10, parameters=VALUES)
    backend.execute(SQL, principal, 5, 10)
    assert prepared == [VALUES]
    assert [c.calls for c in conn.cursors] == [[(SQL, ["prepared"])], [(SQL,)]]
    assert out.rows == [["x"]]


def test_databricks_parameters_are_named_and_typed() -> None:
    """A typed NULL goes as a NULL of its type, not the connector's VOID."""
    sent = [p.as_tspark_param(named=True) for p in databricks_parameters(VALUES)]
    assert [(p.name, p.type) for p in sent] == [("a", "STRING"), ("b", "STRING")]
    assert sent[0].value.stringValue == "\\' OR 1=1 --"
    assert sent[1].value is None


def test_the_fake_backend_records_the_parameters_and_leaves_the_text(
    principal: Principal,
) -> None:
    backend = FakeSqlBackend(Platform.DATABRICKS)
    backend.execute(SQL, principal, 5, 10, parameters=VALUES)
    assert backend.calls == [(principal.name, SQL)]
    assert backend.parameters == [VALUES]
