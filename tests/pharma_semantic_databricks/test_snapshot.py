"""D's layer snapshot covers its reference load and its tools functions [S5].

So a change to a store row, a join path or a certified query changes the
snapshot a run records, as a change to the metadata or the metric views does.
"""

from __future__ import annotations

import dataclasses
import json
import shutil
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.databricks import functions
from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.function_definition import UcFunction
from pharma_semantic.databricks.snapshot import SQL_PARTS, snapshot_dir
from pharma_semantic.shared.errors import ConfigError

from .conftest import COMMITTED, DEV_QUESTIONS


def _snapshot(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads((path / "snapshot.json").read_text())
    return data


def _moved(before: dict[str, Any], after: dict[str, Any]) -> set[str]:
    assert after["layer_snapshot"] != before["layer_snapshot"]
    return {k for k, v in after["parts"].items() if before["parts"][k] != v}


def test_the_sql_parts_are_the_reference_load_and_the_functions() -> None:
    assert SQL_PARTS == ("reference_load", "functions")
    assert set(SQL_PARTS) <= _snapshot(COMMITTED)["parts"].keys()


def test_a_changed_store_row_moves_the_snapshot(
    ctx: BuildContext, compiled: Path, tmp_path: Path
) -> None:
    first, *rest = ctx.reference["prior_decisions"]
    row = first | {"answer": first["answer"] + " Changed."}
    reference = ctx.reference | {"prior_decisions": [row, *rest]}
    compile_all(dataclasses.replace(ctx, reference=reference), tmp_path, DEV_QUESTIONS)
    assert _moved(_snapshot(compiled), _snapshot(tmp_path)) == {"reference_load"}


def test_a_changed_tools_function_body_moves_the_snapshot(
    ctx: BuildContext,
    compiled: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built = functions.join_paths_function

    def changed(build: BuildContext) -> UcFunction:
        fn = built(build)
        return dataclasses.replace(fn, body=fn.body + "\nORDER BY 1")

    monkeypatch.setattr(functions, "join_paths_function", changed)
    compile_all(ctx, tmp_path, DEV_QUESTIONS)
    assert _moved(_snapshot(compiled), _snapshot(tmp_path)) == {"functions"}


def test_snapshot_dir_hashes_the_sql_parts_from_the_plan(
    compiled: Path, tmp_path: Path
) -> None:
    out = tmp_path / "out"
    shutil.copytree(compiled, out)
    assert snapshot_dir(out) == _snapshot(compiled)
    plan = json.loads((out / "deploy_plan.json").read_text())
    step = next(s for s in plan["steps"] if s.get("section") == "functions")
    step["sql"] += "\n"
    (out / "deploy_plan.json").write_text(json.dumps(plan))
    assert _moved(_snapshot(compiled), snapshot_dir(out)) == {"functions"}


def test_without_a_plan_snapshot_dir_takes_the_recorded_sql_parts(
    compiled: Path, tmp_path: Path
) -> None:
    """The committed layer has no plan, which is git-ignored. Its SQL parts are
    the recorded ones, which test_committed_compile ties to a fresh compile."""
    out = tmp_path / "out"
    shutil.copytree(compiled, out)
    (out / "deploy_plan.json").unlink()
    assert snapshot_dir(out) == _snapshot(compiled)
    recorded = _snapshot(compiled)
    del recorded["parts"]["functions"]
    (out / "snapshot.json").write_text(json.dumps(recorded))
    with pytest.raises(ConfigError, match="functions"):
        snapshot_dir(out)
