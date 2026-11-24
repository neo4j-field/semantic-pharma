"""Session fixtures: generate the seed-42 data set once and build its golden answers."""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest

from pharma_data.generate import generate
from pharma_data.golden.build import build_golden
from pharma_data.golden.db import connect

SEED = 42


@pytest.fixture(scope="session")
def data_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data = tmp_path_factory.mktemp("data")
    generate(SEED, data)
    return data


@pytest.fixture(scope="session")
def manifest(data_dir: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads((data_dir / "manifest.json").read_text())
    return loaded


@pytest.fixture(scope="session")
def golden_dir(data_dir: Path, tmp_path_factory: pytest.TempPathFactory) -> Path:
    out = tmp_path_factory.mktemp("golden")
    build_golden(data_dir, out)
    return out


@pytest.fixture(scope="session")
def golden(golden_dir: Path) -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(
        (golden_dir / "golden_answers.json").read_text()
    )
    return loaded


@pytest.fixture(scope="session")
def answers(golden: dict[str, Any]) -> dict[str, Any]:
    return {qid: entry["answer"] for qid, entry in golden["answers"].items()}


@pytest.fixture(scope="session")
def con(data_dir: Path) -> Iterator[duckdb.DuckDBPyConnection]:
    connection = connect(data_dir)
    yield connection
    connection.close()


@pytest.fixture(scope="session")
def q(con: duckdb.DuckDBPyConnection) -> Callable[[str], list[tuple[Any, ...]]]:
    """Run one SQL statement over the generated parquet and return all rows."""

    def run(sql: str) -> list[tuple[Any, ...]]:
        return con.execute(sql).fetchall()

    return run
