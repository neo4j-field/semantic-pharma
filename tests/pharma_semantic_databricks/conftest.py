"""Fixtures for the Databricks layer: one build context and one compiled output.

The context reads the repo knowledge and the shared fixture manifest. The
compile runs once per session into a temporary directory. ``arm_n`` runs arm N's
tools over the arm N load plan built from the same context, so tests can compare
the two arms without a database.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext, load_context
from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.catalog import ManifestCatalogReader, compile_catalog
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.semantic import compile_semantics
from pharma_semantic.neo4j.tools import NeoTools
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "pharma_semantic_shared" / "fixtures"
DEV_QUESTIONS = REPO / "eval" / "questions" / "dev.yaml"
COMMITTED = REPO / "semantic" / "databricks"

Row = dict[str, Any]


@pytest.fixture(scope="session")
def ctx() -> BuildContext:
    return load_context(FIXTURES / "manifest.json", DEFAULT_KNOWLEDGE_DIR, FIXTURES)


@pytest.fixture(scope="session")
def compiled(ctx: BuildContext, tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("dbx")
    compile_all(ctx, out, DEV_QUESTIONS)
    return out


@pytest.fixture(scope="session")
def report(compiled: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((compiled / "compile_report.json").read_text())
    return data


@pytest.fixture(scope="session")
def plan(compiled: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((compiled / "deploy_plan.json").read_text())
    return data


@pytest.fixture(scope="session")
def space(compiled: Path) -> dict[str, Any]:
    path = compiled / "genie" / "serialized_space.json"
    data: dict[str, Any] = json.loads(path.read_text())
    return data


@pytest.fixture(scope="session")
def all_sql(compiled: Path) -> str:
    """Every compiled SQL file, joined."""
    return "\n".join(p.read_text() for p in sorted((compiled / "sql").glob("*.sql")))


class PlanGraph:
    """A ``Graph`` that answers arm N's reads from the arm N load plan.

    The plan holds the nodes and relationships ``pharma-neo build`` loads for the
    catalog and the knowledge, so arm N's real tool code runs here without a
    database. Each read a test needs is modelled on its Cypher in
    ``semantic/neo4j/tools.cypher``. Any other statement fails the test.
    """

    def __init__(self, plan: LoadPlan) -> None:
        self.plan = plan
        self._names = {
            text: name for (_, name), text in cypher.all_statements().items()
        }
        self._answers: dict[str, Callable[[Row], list[Row]]] = {
            "policy_roles": self._policy_roles,
            "policy_tables": self._policy_tables,
            "policy_rules": self._policy_rules,
        }

    def read(self, query: str, params: Mapping[str, Any] | None = None) -> list[Row]:
        name = self._names.get(query)
        assert name in self._answers, f"PlanGraph does not model {name or query}"
        return self._answers[name](dict(params or {}))

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None:
        raise AssertionError("PlanGraph is read-only")

    def nodes(self, label: str) -> dict[Any, Row]:
        """Each node of ``label`` by key, with its properties."""
        return {row["key"]: row["props"] for row in self.plan.node_rows(label)}

    def ends(self, rel: str, start: Any) -> list[Any]:
        """The sorted end keys of the ``rel`` relationships from ``start``."""
        return sorted(r["end"] for r in self.plan.rel_rows(rel) if r["start"] == start)

    def _policy_roles(self, _: Row) -> list[Row]:
        return [{"role": name} for name in sorted(self.nodes("Role"))]

    def _policy_tables(self, params: Row) -> list[Row]:
        tables = self.nodes("Table")
        rows: list[Row] = []
        for position, requested in enumerate(params["names"]):
            found = [
                {"table": fq, "status": t["status"]}
                for fq, t in tables.items()
                if requested.lower() in t["aliases"]
            ]
            for match in found or [{"table": None, "status": None}]:
                rows.append({"position": position, "requested": requested, **match})
        return rows

    def _policy_rules(self, _: Row) -> list[Row]:
        columns = self.nodes("Column")
        return [
            {
                "policy": key,
                "effect": p["effect"],
                "text": p["text"],
                "source_agreement": p["sourceAgreement"],
                "alternative": p["alternative"],
                "purposes": p["purposes"],
                "table_status": p["tableStatus"],
                "tables": self.ends("RESTRICTS:Policy->Table", key),
                "columns": [
                    {"table": columns[c]["table"], "column": columns[c]["name"]}
                    for c in self.ends("RESTRICTS:Policy->Column", key)
                ],
                "applies_to": self.ends("APPLIES_TO:Policy->Role", key),
                "permits": self.ends("PERMITS:Policy->Role", key),
            }
            for key, p in self.nodes("Policy").items()
        ]


@pytest.fixture(scope="session")
def arm_n(ctx: BuildContext) -> NeoTools:
    """Arm N's tools over a graph that answers from the arm N load plan."""
    graph_plan = LoadPlan()
    compile_catalog(graph_plan, ManifestCatalogReader(ctx.manifest), ctx.kb)
    compile_semantics(graph_plan, ctx.kb)
    return NeoTools(PlanGraph(graph_plan))
