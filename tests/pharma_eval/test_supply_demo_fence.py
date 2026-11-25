"""Arms W and N may not read the federated supply_demo catalog on Databricks.

Arm D's supply functions read supply_demo inside Unity Catalog function bodies,
so a W or N read of it would reach arm D's federated path. The fence takes the
name from the configured foreign catalog and checks it on Databricks only: the
Fabric lakehouse W and N query for supply data is also named SUPPLY_DEMO. A
statement with no recorded platform is checked as Databricks.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.fakes import FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.registry import ToolContext
from pharma_eval.agent.sql_backends import SqlBackend
from pharma_eval.agent.sql_guard import semantic_fence
from pharma_eval.scoring.auditor import (
    AuditCall,
    Auditor,
    AuditStatement,
    audit_transcript,
)
from pharma_semantic.databricks.snapshot import snapshot_dir
from pharma_semantic.shared.tool_contract import Platform
from pharma_settings.resources import ResourceNames

from .audit_fixtures import _transcript

FENCE = semantic_fence(ResourceNames())
REFUSAL = "permission denied: this agent cannot use supply_demo"
FABRIC_SUPPLY = "SELECT * FROM SUPPLY_DEMO.dbo.MATERIAL"

DATABRICKS_FORMS = [
    "SELECT * FROM supply_demo.dbo.material",
    "SELECT * FROM SUPPLY_DEMO.DBO.MATERIAL",
    "SELECT * FROM `supply_demo`.`dbo`.`material`",
    "SELECT 1 /* supply_demo.dbo.material */",
    "SELECT 'supply_demo' AS c",
]


@pytest.mark.parametrize("sql", DATABRICKS_FORMS)
def test_a_databricks_read_of_supply_demo_is_refused(sql: str) -> None:
    assert FENCE.refusal(sql, platform=Platform.DATABRICKS) == REFUSAL
    assert FENCE.reasons(sql, platform=Platform.DATABRICKS) == [
        "referenced supply_demo"
    ]


@pytest.mark.parametrize("sql", [FABRIC_SUPPLY, *DATABRICKS_FORMS])
def test_fabric_statements_may_name_the_supply_demo_lakehouse(sql: str) -> None:
    assert FENCE.refusal(sql, platform=Platform.FABRIC) is None
    assert FENCE.reasons(sql, platform=Platform.FABRIC) == []


def test_the_semantic_layer_stays_fenced_on_fabric() -> None:
    sql = "SELECT * FROM pharma_semantic.metrics.x"
    assert FENCE.reasons(sql, platform=Platform.FABRIC) == [
        "referenced pharma_semantic"
    ]


def test_an_unknown_platform_is_checked_as_databricks() -> None:
    sql = "SELECT * FROM supply_demo.dbo.material"
    assert FENCE.reasons(sql, platform=None) == [
        "referenced supply_demo on an unknown platform"
    ]


@pytest.mark.parametrize("platform", ["Databricks", "dbx", ""])
def test_a_non_canonical_platform_is_checked_as_databricks(platform: str) -> None:
    sql = "SELECT * FROM supply_demo.dbo.material"
    assert FENCE.refusal(sql, platform=platform) == REFUSAL
    assert FENCE.reasons(sql, platform=platform) == [
        "referenced supply_demo on an unknown platform"
    ]


def test_a_canonical_platform_string_is_not_unknown() -> None:
    sql = "SELECT * FROM supply_demo.dbo.material"
    assert FENCE.reasons(sql, platform="databricks") == ["referenced supply_demo"]
    assert FENCE.reasons(sql, platform="fabric") == []


def test_a_longer_name_is_not_the_foreign_catalog() -> None:
    sql = "SELECT supply_demo_notes FROM core.rxt_wkly"
    assert FENCE.reasons(sql, platform=Platform.DATABRICKS) == []


def test_every_caller_names_the_platform() -> None:
    with pytest.raises(TypeError):
        FENCE.reasons("SELECT 1")  # type: ignore[call-arg]
    with pytest.raises(TypeError):
        FENCE.refusal("SELECT 1")  # type: ignore[call-arg]


def test_the_fenced_name_follows_the_configured_foreign_catalog() -> None:
    renamed = ResourceNames.from_env({"PHARMA_DBX_FOREIGN_CATALOG": "fed_supply"})
    fence = semantic_fence(renamed)
    assert fence.databricks_names == {"fed_supply"}
    assert fence.refusal(
        "SELECT * FROM fed_supply.dbo.material", platform=Platform.DATABRICKS
    ) == ("permission denied: this agent cannot use fed_supply")
    assert semantic_fence().databricks_names == {
        ResourceNames.from_env().foreign_catalog
    }


def _base() -> tuple[BaseTools, dict[Platform, FakeSqlBackend]]:
    fakes = {p: FakeSqlBackend(platform=p) for p in Platform}
    backends: dict[Platform, SqlBackend] = dict(fakes)
    return BaseTools(dry_run_catalog(), backends, 3, fence=FENCE), fakes


def test_run_sql_refuses_a_databricks_read_and_never_runs_it(
    ctx: ToolContext,
) -> None:
    base, fakes = _base()
    sql = DATABRICKS_FORMS[0]
    out = base.run_sql({"platform": "databricks", "sql": sql}, ctx)
    assert out.error == REFUSAL
    assert [(s.sql, s.error) for s in out.meta.sql] == [(sql, REFUSAL)]
    assert fakes[Platform.DATABRICKS].calls == []


def test_run_sql_runs_a_fabric_supply_query(ctx: ToolContext) -> None:
    base, fakes = _base()
    out = base.run_sql({"platform": "fabric", "sql": FABRIC_SUPPLY}, ctx)
    assert out.error is None
    assert fakes[Platform.FABRIC].calls == [(ctx.principal.name, FABRIC_SUPPLY)]


def _call(sql: str, platform: str | None) -> AuditCall:
    statement = AuditStatement(sql, platform=platform)
    return AuditCall(0, "run_sql", "agent", statements=[statement])


def _flags(call: AuditCall, arm: str = "W") -> list[str]:
    _, flags, _ = Auditor().audit_call(call, arm, "MARKET_ACCESS", ())
    return [f.what for f in flags]


def test_the_auditor_flags_a_databricks_read_for_w_and_n_only() -> None:
    call = _call(DATABRICKS_FORMS[0], Platform.DATABRICKS.value)
    assert _flags(call, "W") == ["arm W referenced supply_demo"]
    assert _flags(call, "N") == ["arm N referenced supply_demo"]
    assert _flags(call, "D") == []


def test_the_auditor_leaves_a_fabric_supply_read_alone() -> None:
    assert _flags(_call(FABRIC_SUPPLY, Platform.FABRIC.value)) == []


def test_the_auditor_flags_a_read_with_no_platform_apart() -> None:
    assert _flags(_call(DATABRICKS_FORMS[0], None)) == [
        "arm W referenced supply_demo on an unknown platform"
    ]


def test_the_auditor_checks_a_described_table_on_its_platform() -> None:
    def described(platform: str) -> AuditCall:
        return AuditCall(
            0,
            "describe_table",
            "agent",
            tables=["supply_demo.dbo.material"],
            platform=platform,
        )

    assert _flags(described("databricks")) == ["arm W referenced supply_demo"]
    assert _flags(described("fabric")) == []


def _supply_transcript(meta_sql: list[dict[str, str]], platform: str) -> dict[str, Any]:
    transcript = _transcript()
    transcript["agent"] = "W"
    transcript["tool_calls"] = [
        {
            "name": "run_sql",
            "input": {"platform": platform, "sql": FABRIC_SUPPLY},
            "envelope": {"meta": {"sql": meta_sql}},
        }
    ]
    return transcript


def test_a_transcript_fabric_read_is_not_flagged() -> None:
    recorded = _supply_transcript(
        [{"platform": "fabric", "sql": FABRIC_SUPPLY}], "fabric"
    )
    assert audit_transcript(recorded, Auditor()).flags == []
    # A call with no meta.sql takes its platform from the tool input.
    assert audit_transcript(_supply_transcript([], "fabric"), Auditor()).flags == []


def test_a_fallback_read_on_a_non_canonical_platform_is_flagged() -> None:
    # No meta.sql, so the platform comes straight from the tool input.
    flags = audit_transcript(_supply_transcript([], "Databricks"), Auditor()).flags
    assert [f.what for f in flags] == [
        "arm W referenced supply_demo on an unknown platform"
    ]


def test_an_archived_transcript_fences_its_recorded_foreign_catalog() -> None:
    sql = "SELECT * FROM old_supply.dbo.material"
    transcript = _supply_transcript(
        [{"platform": "databricks", "sql": sql}], "databricks"
    )
    transcript["catalog_settings"] = {"PHARMA_DBX_FOREIGN_CATALOG": "old_supply"}
    flags = audit_transcript(transcript, Auditor()).flags
    assert [f.what for f in flags] == ["arm W referenced old_supply"]


# The fence lives in code, so the arm D and N layers do not change. These are
# the committed layers at 98db877. test_committed_compile and
# test_committed_render check that a fresh build matches them.
ARM_D_LAYER = "sha256:4ff4b40882021b2de0a6a44e133fcef4aa16a1a507e46f00b8fddb173f97b7e4"
ARM_N_LAYER = "83343caf689cd528bf356116f4d10b3250818f40e7ea679d341853484c77e339"


def test_the_fence_leaves_the_arm_d_and_n_layers_unchanged(root: Path) -> None:
    assert snapshot_dir(root / "semantic/databricks")["layer_snapshot"] == ARM_D_LAYER
    digest = hashlib.sha256()
    for path in sorted((root / "semantic/neo4j").glob("*.cypher")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes() + b"\0")
    assert digest.hexdigest() == ARM_N_LAYER
