"""The small graph interface that loads, checks, snapshots and tools run through.

``Neo4jGraph`` adapts a driver. Tests pass a fake that records each statement and
its parameters and returns canned rows.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Protocol

import certifi
from neo4j import Driver, GraphDatabase, Query, RoutingControl, TrustCustomCAs

from pharma_semantic.neo4j.config import Neo4jSettings
from pharma_semantic.shared.tool_contract import TIMEOUT_S

Row = dict[str, Any]


class Graph(Protocol):
    def read(
        self, query: str, params: Mapping[str, Any] | None = None
    ) -> list[Row]: ...

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None: ...


class Neo4jGraph:
    """A ``Graph`` over a Neo4j driver. Every call is one managed transaction.

    Every read carries a server-side transaction timeout, ``TIMEOUT_S`` by default.
    A read that runs longer fails with a ``Neo4jError``, which the tools report as
    a tool error. Writes have no timeout, so a large load is not cut off.
    """

    def __init__(
        self, driver: Driver, database: str, read_timeout_s: float = TIMEOUT_S
    ) -> None:
        self._driver = driver
        self._database = database
        self._read_timeout_s = read_timeout_s

    def read(self, query: str, params: Mapping[str, Any] | None = None) -> list[Row]:
        result = self._driver.execute_query(
            Query(query, timeout=self._read_timeout_s),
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
    """A +s URI trusts the certifi CAs, since the system bundle may lack Aura's root.

    The driver takes trust settings only on the plain scheme, so a +s URI connects
    on that scheme with TLS on. Certificate and hostname checks stay on.
    """
    scheme, tls, host = settings.uri.partition("+s://")
    trust = TrustCustomCAs(certifi.where())
    certifi_tls: dict[str, Any] = {"encrypted": True, "trusted_certificates": trust}
    with GraphDatabase.driver(
        f"{scheme}://{host}" if tls else settings.uri,
        auth=(settings.username, settings.password),
        **(certifi_tls if tls else {}),
    ) as driver:
        driver.verify_connectivity()
        yield Neo4jGraph(driver, settings.database)
