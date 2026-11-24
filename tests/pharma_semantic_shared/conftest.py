"""Shared fixtures: the repo knowledge source and a fixture copy of ``data/``.

``fixtures/`` mirrors the generator's ``data/`` layout: ``manifest.json`` lists the
43 contract tables and the six knowledge files under ``fixtures/knowledge/``.
The reference values there are the original experiment values, not generated ones.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from pharma_semantic.shared.knowledge import KnowledgeBase, load_knowledge
from pharma_semantic.shared.manifest import Manifest, load_manifest

REPO = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = REPO / "semantic" / "shared" / "knowledge"
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def fixture_data() -> Path:
    return FIXTURES


@pytest.fixture
def manifest() -> Manifest:
    return load_manifest(FIXTURES / "manifest.json")


@pytest.fixture
def kb() -> KnowledgeBase:
    return load_knowledge(KNOWLEDGE_DIR)


@pytest.fixture
def knowledge_copy(tmp_path: Path) -> Path:
    """A writable copy of the knowledge YAML without any imported reference data."""
    target = tmp_path / "knowledge"
    shutil.copytree(KNOWLEDGE_DIR, target, ignore=shutil.ignore_patterns("reference"))
    return target


@pytest.fixture
def data_copy(tmp_path: Path) -> Path:
    """A writable copy of the fixture ``data/`` directory."""
    target = tmp_path / "data"
    shutil.copytree(FIXTURES, target)
    return target
