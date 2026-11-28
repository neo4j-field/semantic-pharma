"""Neo4jGraph over a recording driver: reads carry the timeout, writes do not."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock

import certifi
import pytest
from neo4j import Driver, GraphDatabase, Query, RoutingControl

from pharma_semantic.neo4j.config import Neo4jSettings
from pharma_semantic.neo4j.graph import Neo4jGraph, connect
from pharma_semantic.shared.tool_contract import TIMEOUT_S

TLS = {"encrypted": True, "trusted_certificates": (certifi.where(),)}


class RecordingDriver:
    """Records each ``execute_query`` call and returns no records."""

    def __init__(self) -> None:
        self.calls: list[tuple[Any, dict[str, Any], dict[str, Any]]] = []

    def execute_query(self, query: Any, params: dict[str, Any], **kw: Any) -> Any:
        self.calls.append((query, params, kw))
        return SimpleNamespace(records=[])


def test_reads_carry_the_tool_timeout() -> None:
    driver = RecordingDriver()
    graph = Neo4jGraph(cast(Driver, driver), "neo4j")
    assert graph.read("RETURN $x AS x", {"x": 1}) == []
    ((query, params, kw),) = driver.calls
    assert isinstance(query, Query)
    assert query.text == "RETURN $x AS x"
    assert query.timeout == TIMEOUT_S
    assert params == {"x": 1}
    assert kw == {"database_": "neo4j", "routing_": RoutingControl.READ}


def test_read_timeout_can_be_set() -> None:
    driver = RecordingDriver()
    Neo4jGraph(cast(Driver, driver), "neo4j", read_timeout_s=0.5).read("RETURN 1")
    assert driver.calls[0][0].timeout == 0.5


def test_writes_have_no_timeout() -> None:
    driver = RecordingDriver()
    Neo4jGraph(cast(Driver, driver), "neo4j").write("CREATE (:X)")
    ((query, _, kw),) = driver.calls
    assert query == "CREATE (:X)"
    assert kw["routing_"] == RoutingControl.WRITE


@pytest.mark.parametrize(
    ("uri", "driver_uri", "tls"),
    [("neo4j+s://a.io", "neo4j://a.io", TLS), ("bolt://a:7687", "bolt://a:7687", {})],
)
def test_connect_trusts_certifi_only_on_a_tls_uri(
    monkeypatch: pytest.MonkeyPatch, uri: str, driver_uri: str, tls: dict[str, Any]
) -> None:
    monkeypatch.setattr(GraphDatabase, "driver", driver := MagicMock())
    with connect(Neo4jSettings(uri, "u", "p")):
        pass
    kw = dict(driver.call_args.kwargs)
    if trust := kw.get("trusted_certificates"):  # TrustAll has no certs
        kw["trusted_certificates"] = trust.certs
    assert (driver.call_args.args, kw) == ((driver_uri,), {"auth": ("u", "p"), **tls})
