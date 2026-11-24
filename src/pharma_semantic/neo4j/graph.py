"""The small graph interface that loads, checks, snapshots and tools run through.

``Neo4jGraph`` adapts a driver. Tests pass a fake that records each statement and
its parameters and returns canned rows.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Protocol

from neo4j import Driver, GraphDatabase, RoutingControl

from pharma_semantic.neo4j.config import Neo4jSettings

Row = dict[str, Any]


class Graph(Protocol):
    def read(
        self, query: str, params: Mapping[str, Any] | None = None
    ) -> list[Row]: ...

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None: ...


class Neo4jGraph:
    """A ``Graph`` over a Neo4j driver. Every call is one managed transaction."""

    def __init__(self, driver: Driver, database: str) -> None:
        self._driver = driver
        self._database = database

    def read(self, query: str, params: Mapping[str, Any] | None = None) -> list[Row]:
        result = self._driver.execute_query(
            query,
            dict(params or {}),
            database_=self._database,
            routing_=RoutingControl.READ,
        )
        return [record.data() for record in result.records]

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None:
        self._driver.execute_query(
            query,
            dict(params or {}),
            database_=self._database,
            routing_=RoutingControl.WRITE,
        )


@contextmanager
def connect(settings: Neo4jSettings) -> Iterator[Neo4jGraph]:
    with GraphDatabase.driver(
        settings.uri, auth=(settings.username, settings.password)
    ) as driver:
        driver.verify_connectivity()
        yield Neo4jGraph(driver, settings.database)
