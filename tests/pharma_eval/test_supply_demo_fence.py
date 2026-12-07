"""Every arm may read the federated supply_demo catalog through run_sql.

The Fabric supply tables are federated into Databricks as supply_demo.dbo.<table>,
and every arm's one SQL tool reaches them there, alone or joined with pharma_demo.
Neither run_sql nor the auditor fences that catalog.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import _registries
from pharma_eval.agent.config import load_arms_config
from pharma_eval.agent.fakes import FakeGenieClient, FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.genie import GenieAdapter
from pharma_eval.agent.registry import ToolContext
from pharma_eval.records import Arm
from pharma_eval.scoring.auditor import AuditCall, Auditor, AuditStatement
from pharma_semantic.databricks.snapshot import snapshot_dir
from pharma_semantic.shared.tool_contract import Platform

SUPPLY_READS = [
    "SELECT * FROM supply_demo.dbo.material",
    "SELECT * FROM `supply_demo`.`dbo`.`material`",
    "SELECT r.ndc, b.child_material_id FROM pharma_demo.raw_3p.rxt_wkly r "
    "JOIN supply_demo.dbo.bom b ON r.ndc = b.parent_material_id",
]


@pytest.mark.parametrize("sql", SUPPLY_READS)
@pytest.mark.parametrize("arm", [a for a in Arm if a is not Arm.GENIE])  # G: no run_sql
def test_every_arm_reads_supply_demo_and_the_auditor_flags_none(
    root: Path, ctx: ToolContext, arm: Arm, sql: str
) -> None:
    arms = load_arms_config(root / "eval/config/arms.yaml")
    backend = FakeSqlBackend(Platform.DATABRICKS)
    adapter = GenieAdapter("space", lambda p: FakeGenieClient(), sleep=lambda s: None)
    base = BaseTools(dry_run_catalog(), backend)
    registry = _registries(arms, [arm], base, adapter.handler)[arm]
    out = registry.dispatch("run_sql", {"sql": sql}, ctx)
    assert out.error is None
    assert backend.calls == [(ctx.principal.name, sql)]
    statement = AuditStatement(sql, platform=Platform.DATABRICKS.value)
    call = AuditCall(0, "run_sql", "agent", statements=[statement])
    _, flags, _ = Auditor().audit_call(call, arm.value, "SUPPLY_PLANNER", ())
    assert flags == []


# The fence lives in code, so the arm D and N layers do not change. These are
# the committed layers. test_committed_compile and
# test_cypher check the arm D build and the hand-written arm N statements.
# B3 changes both layers on purpose. Per docs/b3/steps.md "Layer pins", the lane
# that changes a layer updates its pin. ARM_N_LAYER: B3 lane C's P2, P4, P5 and
# P6 statements in semantic/neo4j/tools.cypher, round 2's P2 facts and P3, then
# round 3's P1 platforms, organization and aligned_with, then neo-layer-4's
# table status_listed (round 3 review NIT 2). Per docs/b3/briefs/n-pin-certified.md,
# ARM_N_LAYER also covers the certified SQL that pharma-neo build loads, each file
# framed as its repo path, a zero byte, its bytes and a zero byte. Per
# docs/b3/briefs/n-pin-inputs.md it covers every repo file pharma-neo build reads
# outside data/, which test_n_layer_inputs.py checks (seq M1): the knowledge YAML,
# with the metric specs, and the imported reference sets as well. The build skips
# reference/index.json, but it stays: import_reference writes it with the sets.
ARM_D_LAYER = "sha256:bd3d92bd5a4b7f34764532e5f9e8dd0721cb568f9c0aec3b42ee63a7c2cb7c09"
ARM_N_LAYER = "690ee6f57e7eca23321cd8a2bfc674ceb69b241d8b99355318108ab5ad96776e"
ARM_N_INPUTS = (
    "semantic/neo4j/*.cypher",
    "semantic/shared/certified/*.sql",
    "semantic/shared/knowledge/*.yaml",
    "semantic/shared/knowledge/reference/*.json",
)


def arm_n_files(root: Path) -> list[str]:
    """The sorted repo paths the arm N digest covers."""
    paths = (p.relative_to(root).as_posix() for g in ARM_N_INPUTS for p in root.glob(g))
    return sorted(paths)


def test_the_fence_leaves_the_arm_d_and_n_layers_unchanged(root: Path) -> None:
    assert snapshot_dir(root / "semantic/databricks")["layer_snapshot"] == ARM_D_LAYER
    digest = hashlib.sha256()
    for rel in arm_n_files(root):
        data = (root / rel).read_bytes()
        assert b"\0" not in data, rel
        digest.update(rel.encode() + b"\0" + data + b"\0")
    assert digest.hexdigest() == ARM_N_LAYER
