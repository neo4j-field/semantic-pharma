"""docs/b3/briefs/n-pin-inputs.md: the ARM_N digest covers every repo file the
real build opens (seq M1), and a knowledge byte N uses moves D's pin (seq M2)."""

from __future__ import annotations

import functools
import importlib.util
import os
import shutil
import sys
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

import pytest

from pharma_semantic.databricks.compile import compile_all
from pharma_semantic.databricks.context import load_context
from pharma_semantic.databricks.snapshot import snapshot_dir
from pharma_semantic.neo4j import cli
from pharma_semantic.neo4j.build import BuildInputs, build_plan
from pharma_semantic.neo4j.catalog import ManifestCatalogReader
from pharma_semantic.neo4j.config import Neo4jSettings
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.shared.knowledge import load_knowledge
from pharma_semantic.shared.manifest import load_manifest
from pharma_semantic.shared.reference import load_imported

_opened: list[str] = []
_recording = [False]
MEASURE = "THEN trx_qty ELSE 0 END) / NULLIF(SUM(trx_qty), 0)"


def _audit(event: str, args: tuple[Any, ...]) -> None:
    if _recording[0] and event == "open" and isinstance(args[0], str | bytes):
        _opened.append(os.fsdecode(args[0]))


@functools.cache
def _install_audit() -> None:
    """An audit hook cannot be removed, so it is installed once and gated."""
    sys.addaudithook(_audit)


def _arm_n_files(root: Path) -> Callable[[Path], list[str]]:
    """``arm_n_files`` from the fence test, the one list the digest hashes."""
    path = root / "tests/pharma_eval/test_supply_demo_fence.py"
    spec = importlib.util.spec_from_file_location("supply_demo_fence", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return cast(Callable[[Path], list[str]], module.arm_n_files)


class _Graph:
    writes = 0

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None:
        self.writes += 1


def test_the_build_reads_no_repo_file_outside_the_arm_n_digest(
    root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """seq M1. The fixture data dir stands in for data/, which the pin leaves out."""
    graph = _Graph()

    @contextmanager
    def connect(settings: object) -> Iterator[_Graph]:
        yield graph

    monkeypatch.setattr(Neo4jSettings, "from_env", staticmethod(lambda: None))
    monkeypatch.setattr(cli, "connect", connect)
    data = root / "tests/pharma_semantic_shared/fixtures"
    _install_audit()
    _opened.clear()
    _recording[0] = True
    try:
        assert cli.main(["build", "--data", str(data)]) == 0
    finally:
        _recording[0] = False
    assert graph.writes > 0
    read = {Path(p).resolve() for p in _opened}
    inputs = {
        p.relative_to(root).as_posix()
        for p in read
        if p.is_relative_to(root)
        and not p.is_relative_to(data)
        and p.relative_to(root).parts[0] not in {"data", ".venv"}
        and p.suffix not in {".py", ".pyc"}
    }
    assert "semantic/shared/knowledge/metric_specs.yaml" in inputs
    assert sorted(inputs - set(_arm_n_files(root)(root))) == []


def _n_plan(knowledge: Path, manifest: Path) -> LoadPlan:
    kb = load_knowledge(knowledge)
    m = load_manifest(manifest)
    return build_plan(BuildInputs(m, kb, ManifestCatalogReader(m), load_imported(kb)))


def test_a_metric_measure_byte_moves_both_the_n_plan_and_the_d_snapshot(
    root: Path, tmp_path: Path
) -> None:
    """seq M2. D compiles its metric views from the same metric specs, so a byte in
    a measure arm N loads must move D's layer_snapshot as well."""
    data = root / "tests/pharma_semantic_shared/fixtures"
    manifest = data / "manifest.json"
    knowledge = tmp_path / "knowledge"
    shutil.copytree(root / "semantic/shared/knowledge", knowledge)

    def d_snapshot(name: str) -> str:
        out = tmp_path / name
        ctx = load_context(manifest, knowledge, data)
        compile_all(ctx, out, root / "eval/questions/dev.yaml")
        return str(snapshot_dir(out)["layer_snapshot"])

    before_n, before_d = _n_plan(knowledge, manifest), d_snapshot("before")
    specs = knowledge / "metric_specs.yaml"
    text = specs.read_text(encoding="utf-8")
    specs.write_text(text.replace(MEASURE, MEASURE.replace("0 END", "1 END")), "utf-8")
    assert _n_plan(knowledge, manifest) != before_n
    assert d_snapshot("after") != before_d
