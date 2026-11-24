"""Fixtures for the Neo4j knowledge layer.

The knowledge comes from the repo, the catalog and the imported reference rows from
the shared test fixtures, and the supply network from a small in-memory copy built
around the worked example: RM-221 reaches FG-1001 in 50 days.

``FakeGraph`` stands in for Neo4j. It only accepts statements from the committed
Cypher files, checks that every ``$parameter`` they use is passed, and answers
reads from canned rows keyed by statement name.
"""

from __future__ import annotations

import dataclasses
import re
import shutil
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.neo4j import cypher
from pharma_semantic.neo4j.build import BuildInputs, build_plan
from pharma_semantic.neo4j.catalog import ManifestCatalogReader
from pharma_semantic.neo4j.model import LoadPlan
from pharma_semantic.neo4j.sources import MemorySource
from pharma_semantic.neo4j.supply import COMMERCIAL_TABLES, SUPPLY_TABLES
from pharma_semantic.shared.knowledge import KnowledgeBase, load_knowledge
from pharma_semantic.shared.manifest import Manifest, load_manifest
from pharma_semantic.shared.reference import import_reference, load_imported

REPO = Path(__file__).resolve().parents[2]
KNOWLEDGE_DIR = REPO / "semantic" / "shared" / "knowledge"
FIXTURES = REPO / "tests" / "pharma_semantic_shared" / "fixtures"
AS_OF = date(2026, 9, 30)
_PARAM = re.compile(r"\$(\w+)")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line(
        "markers", "docker: needs a local Docker daemon to run a Neo4j container"
    )


def _d(text: str) -> date:
    return date.fromisoformat(text)


def supply_tables() -> dict[str, list[dict[str, Any]]]:
    """Source rows for the supply network and commercial reference tables."""
    s, c = SUPPLY_TABLES, COMMERCIAL_TABLES
    material = [
        ("RM-221", "Cyclosporine API", "RAW"),
        ("RM-300", "Buffer salt", "RAW"),
        ("CMP-310", "Cyclosporine premix", "COMPONENT"),
        ("SEMI-031", "Emulsion bulk", "SEMI"),
        ("SEMI-044", "Sterile emulsion bulk", "SEMI"),
        ("FILL-501", "Filled single-use vial", "FILL"),
        ("FG-1001", "LACRIVIA 0.05% 30 vials", "FG"),
        ("FG-1002", "LACRIVIA 0.05% 60 vials", "FG"),
        ("FG-2001", "OCULON 5 mL", "FG"),
        ("FG-2002", "OCULON 10 mL", "FG"),
        ("FG-3001", "CYCLOSPORINE OS 30 vials", "FG"),
    ]
    bom = [
        # child, parent, eff_from, eff_to
        ("RM-221", "CMP-310", "2024-01-01", None),
        ("RM-300", "CMP-310", "2024-01-01", None),
        ("CMP-310", "SEMI-031", "2024-01-01", None),
        ("SEMI-031", "SEMI-044", "2024-01-01", None),
        ("SEMI-044", "FILL-501", "2024-01-01", None),
        ("FILL-501", "FG-1001", "2024-01-01", None),
        ("FILL-501", "FG-1002", "2024-01-01", None),
        ("RM-300", "FG-3001", "2024-01-01", None),
        # ended before the as-of date: loaded as WAS_COMPONENT_OF
        ("RM-221", "FG-2001", "2023-01-01", "2025-12-31"),
        # not valid yet on the as-of date
        ("RM-221", "FG-2002", "2027-01-01", None),
    ]
    xref = [
        ("FG-1001", "70001-0101-30"),
        ("FG-1002", "70001-0101-60"),
        ("FG-2001", "70001-0201-05"),
        ("FG-2002", "70001-0201-10"),
        ("FG-3001", "70001-0301-30"),
    ]
    supplier_material = [
        ("S-104", "RM-221", "Y", "Y"),
        ("S-105", "RM-221", "N", "N"),
        ("S-104", "RM-300", "Y", "Y"),
        ("S-106", "RM-300", "Y", "N"),
        ("S-201", "CMP-310", "Y", "Y"),
        ("S-202", "CMP-310", "Y", "N"),
        ("S-301", "SEMI-044", "Y", "Y"),
    ]
    product = [
        ("70001010130", "LACRIVIA 0.05% 30X0.4ML", "LACRIVIA", "CYCLOSPORINE"),
        ("70001010160", "LACRIVIA 0.05% 60X0.4ML", "LACRIVIA", "CYCLOSPORINE"),
        ("70001020105", "OCULON 5ML", "OCULON", "LIFITEGRAST"),
        ("70001030130", "CYCLOSPORINE OS 30X0.4ML", "CYCLOSPORINE OS", "CYCLOSPORINE"),
    ]
    return {
        s["material"]: [
            {"MATERIAL_ID": m, "MATERIAL_DESC": n, "MATERIAL_TYP": t, "PACK_SZ": None}
            for m, n, t in material
        ],
        s["bom"]: [
            {
                "CHILD_MATERIAL_ID": child,
                "PARENT_MATERIAL_ID": parent,
                "QTY_PER": 1.0,
                "EFF_FROM": _d(eff_from),
                "EFF_TO": _d(eff_to) if eff_to else None,
            }
            for child, parent, eff_from, eff_to in bom
        ],
        s["ndc_xref"]: [{"MATERIAL_ID": m, "NDC": n} for m, n in xref],
        s["supplier"]: [
            {
                "SUPPLIER_ID": sid,
                "SUPPLIER_NM": f"Supplier {sid}",
                "COUNTRY": "IN",
                "TIER": 1,
            }
            for sid in ("S-104", "S-105", "S-106", "S-201", "S-202", "S-301")
        ],
        s["supplier_material"]: [
            {"SUPPLIER_ID": sid, "MATERIAL_ID": m, "QUALIFIED_FLG": q, "PRIMARY_FLG": p}
            for sid, m, q, p in supplier_material
        ],
        s["plant"]: [{"PLANT_ID": "PL-01", "PLANT_NM": "Fill site", "COUNTRY": "US"}],
        s["plant_material"]: [
            {"PLANT_ID": "PL-01", "MATERIAL_ID": m} for m in ("FG-1001", "FG-1002")
        ],
        s["dc"]: [
            {"DC_ID": dc, "DC_NM": dc.title(), "REGION": dc.split("-")[1]}
            for dc in ("DC-EAST", "DC-CENTRAL", "DC-WEST")
        ],
        s["dc_inv"]: [{"DC_ID": "DC-EAST", "MATERIAL_ID": "FG-1001"}],
        s["wholesaler"]: [
            {"WHSLR_ID": "W-1", "WHSLR_NM": "Wholesaler 1", "REGION": "EAST"}
        ],
        s["wholesaler_ship"]: [{"DC_ID": "DC-EAST", "WHSLR_ID": "W-1"}],
        c["product"]: [
            {
                "prod_ndc11": n,
                "pack_desc": p,
                "brand_nm": b,
                "molecule": m,
                "co_flg": "Y",
            }
            for n, p, b, m in product
        ],
        c["market"]: [
            {
                "mkt_def": "DRY EYE",
                "prod_ndc11": n,
                "eff_from": _d("2024-01-01"),
                "eff_to": None,
                "src_file": "mkt_def_2024.csv",
            }
            for n in ("70001010130", "70001020105", "70001030130")
        ],
        c["reject_code"]: [
            {
                "rej_rsn_cd": "75",
                "rej_desc": "Prior authorization required",
                "rej_grp": "ACCESS",
            },
            {
                "rej_rsn_cd": "70",
                "rej_desc": "Product not covered",
                "rej_grp": "ACCESS",
            },
        ],
        c["channel"]: [
            {"chnl_cd": "RET", "chnl_nm": "Retail"},
            {"chnl_cd": "MO", "chnl_nm": "Mail order"},
        ],
        c["coverage_tier"]: [{"cvg_tier": "T1", "cvg_tier_desc": "Preferred"}],
        c["territory"]: [
            {"terr_id": "T-101", "terr_nm": "Boston", "district_id": "D-10"},
            {"terr_id": "T-102", "terr_nm": "Hartford", "district_id": "D-10"},
        ],
    }


@pytest.fixture
def manifest() -> Manifest:
    return load_manifest(FIXTURES / "manifest.json")


@pytest.fixture
def kb() -> KnowledgeBase:
    return load_knowledge(KNOWLEDGE_DIR)


def make_inputs(root: Path) -> BuildInputs:
    """Build inputs with the fixture reference rows imported into a knowledge copy."""
    knowledge = root / "knowledge"
    shutil.copytree(
        KNOWLEDGE_DIR, knowledge, ignore=shutil.ignore_patterns("reference")
    )
    data = root / "data"
    shutil.copytree(FIXTURES, data)
    import_reference(load_knowledge(knowledge), data)
    kb = load_knowledge(knowledge)
    manifest = load_manifest(FIXTURES / "manifest.json")
    return BuildInputs(
        manifest=manifest,
        kb=kb,
        catalog=ManifestCatalogReader(manifest),
        source=MemorySource(supply_tables()),
        imported=load_imported(kb),
    )


def rename_concept(root: Path, old: str, new: str) -> BuildInputs:
    """Build inputs from a knowledge copy where concept ``old`` is called ``new``.

    The knowledge names concepts by name, so every whole-word use of ``old`` in
    the YAML files is renamed. The concept keeps its id.
    """
    inputs = make_inputs(root)
    knowledge = root / "knowledge"
    word = re.compile(rf"(?<![\w-]){re.escape(old)}(?![\w-])")
    for path in sorted(knowledge.glob("*.yaml")):
        text = path.read_text(encoding="utf-8")
        path.write_text(word.sub(new, text), encoding="utf-8")
    kb = load_knowledge(knowledge)
    names = {c.name: c.id for c in kb.concepts}
    assert old not in names and new in names, f"{old} is not a concept name"
    return dataclasses.replace(inputs, kb=kb, imported=load_imported(kb))


@pytest.fixture
def inputs(tmp_path: Path) -> BuildInputs:
    return make_inputs(tmp_path)


@pytest.fixture
def plan(inputs: BuildInputs) -> LoadPlan:
    return build_plan(inputs)


@pytest.fixture(scope="module")
def module_inputs(tmp_path_factory: pytest.TempPathFactory) -> BuildInputs:
    return make_inputs(tmp_path_factory.mktemp("layer"))


class FakeGraph:
    """A ``Graph`` that checks statements and answers reads from canned rows."""

    def __init__(self, rows: Mapping[str, Any] | None = None) -> None:
        """``rows`` maps a statement name to a list of rows or to a function of
        the parameters that returns the rows."""
        self.rows = dict(rows or {})
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self._names = {
            text: name for (_, name), text in cypher.all_statements().items()
        }

    def _record(self, query: str, params: Mapping[str, Any] | None) -> str:
        name = self._names.get(query)
        assert name is not None, f"statement is not in semantic/neo4j:\n{query}"
        given = dict(params or {})
        missing = set(_PARAM.findall(query)) - given.keys()
        assert not missing, f"{name} is missing parameters {sorted(missing)}"
        self.calls.append((name, given))
        return name

    def read(
        self, query: str, params: Mapping[str, Any] | None = None
    ) -> list[dict[str, Any]]:
        name = self._record(query, params)
        rows = self.rows.get(name, [])
        return rows(dict(params or {})) if callable(rows) else [dict(r) for r in rows]

    def write(self, query: str, params: Mapping[str, Any] | None = None) -> None:
        self._record(query, params)

    def called(self, name: str) -> list[dict[str, Any]]:
        return [params for n, params in self.calls if n == name]
