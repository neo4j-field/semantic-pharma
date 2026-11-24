"""Neo4jGraph over a recording driver: reads carry the timeout, writes do not."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, cast

from neo4j import Driver, Query, RoutingControl

from pharma_semantic.neo4j.graph import Neo4jGraph
from pharma_semantic.shared.tool_contract import TIMEOUT_S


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
