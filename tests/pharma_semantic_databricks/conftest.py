"""Fixtures for the Databricks layer: one build context and one compiled output.

The context reads the repo knowledge and the shared fixture manifest. The
compile runs once per session into a temporary directory.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext, load_context
from pharma_semantic.shared.knowledge import DEFAULT_KNOWLEDGE_DIR

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "pharma_semantic_shared" / "fixtures"
DEV_QUESTIONS = REPO / "eval" / "questions" / "dev.yaml"
COMMITTED = REPO / "semantic" / "databricks"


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
