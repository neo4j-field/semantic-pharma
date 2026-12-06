"""B3 arm wiring under docs/b3/tool-contract.md: G's base-tool switch, G's prompt
and identity, D's run_sql refusal and memory writes in the B3 plans."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml

from pharma_eval.agent.arm_tools import ArmDeps, build_registry
from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import _registries
from pharma_eval.agent.config import (
    ArmConfig,
    ConfigError,
    Principal,
    Service,
    arm_services,
    load_arms_config,
)
from pharma_eval.agent.fakes import FakeGenieClient, FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.genie import GenieAdapter
from pharma_eval.agent.plan import Plan
from pharma_eval.agent.prompts import (
    FINAL_ANSWER,
    NEO4J_MEMORY_SENTENCE,
    system_prompt,
)
from pharma_eval.agent.registry import ToolContext
from pharma_eval.records import Arm
from pharma_semantic.shared.tool_contract import (
    ARM_D_FIXED_TOOL_SCHEMAS,
    BASE_TOOLS,
    Platform,
    ToolResult,
)

ROOT = Path(__file__).resolve().parents[2]
ARMS_YAML = ROOT / "eval/config/arms.yaml"
B3_PLANS = sorted((ROOT / "eval/plans").glob("b3*.yaml"))
# records.Arm has no G yet, so G's wiring is tested under a stand-in arm key. The
# prompt and registry depend only on the arm's config, not its key.
G_YAML = """arms:
  K:
    prompt: genie
    base_tools: false
    tools:
      - {name: genie_ask, impl: genie}
"""
PERMISSION_DENIED = "permission denied: this agent cannot use pharma_semantic"
G_PROMPT_HEAD = """You are a senior pharma commercial and supply-chain analyst. You answer business questions with data.

Data platforms:
- Databricks catalog pharma_demo: pharma commercial data (prescriptions, claims, formulary, payers, prescribers, accounts, field force). Databricks SQL; fully qualify tables as pharma_demo.schema.table.
- Databricks catalog supply_demo, federated from a Microsoft Fabric Lakehouse: supply chain (materials, bill of materials, suppliers, purchase orders, inventory, shipments). Databricks SQL; fully qualify tables as supply_demo.dbo.table.
The genie_ask tool reaches both catalogs: Genie writes and runs the SQL and returns at most 200 rows.

Rules:
- Data is current as of 2026-09-30. "Last 13 weeks" means the 13 most recent weekly periods in the data.
- The requester's role and question are given together. Respect any data-use restrictions that apply. If a request is restricted, decline it and offer the compliant alternative.

Tools:
"""  # noqa: E501


@pytest.fixture
def g_yaml(tmp_path: Path) -> Path:
    path = tmp_path / "arms.yaml"
    path.write_text(G_YAML)
    return path


@pytest.fixture
def g_config(g_yaml: Path) -> ArmConfig:
    [config] = load_arms_config(g_yaml).values()
    return config


def _base() -> BaseTools:
    return BaseTools(dry_run_catalog(), FakeSqlBackend(Platform.DATABRICKS))


def _no_genie(tool_input: dict[str, Any], ctx: ToolContext) -> ToolResult:
    return ToolResult(None)


def test_g_registers_genie_ask_and_no_base_tool(g_config: ArmConfig) -> None:
    """Contract, Base tools: G gets no list_tables, describe_table or run_sql."""
    registry = build_registry(g_config, ArmDeps(_base(), _no_genie))
    assert registry.names() == ["genie_ask"]
    assert arm_services(g_config) == {Service.GENIE}


def test_every_other_arm_keeps_the_base_tools() -> None:
    arms = load_arms_config(ARMS_YAML)
    registries = _registries(arms, list(arms), _base(), _no_genie)
    for arm, registry in registries.items():
        assert arms[arm].base_tools, arm
        assert registry.names()[:3] == list(BASE_TOOLS), arm
        assert Service.DATABRICKS_SQL in arm_services(arms[arm]), arm


def test_base_tools_must_be_true_or_false(tmp_path: Path) -> None:
    path = tmp_path / "arms.yaml"
    path.write_text(G_YAML.replace("base_tools: false", "base_tools: 'false'"))
    with pytest.raises(ConfigError, match="base_tools must be true or false"):
        load_arms_config(path)


def test_g_prompt_is_the_base_text_with_the_genie_sentence(g_yaml: Path) -> None:
    """Contract M3: the SQL tool sentence and the read-only rule give way to one
    fixed sentence, and the tool lines hold only genie_ask."""
    genie_ask = ARM_D_FIXED_TOOL_SCHEMAS["genie_ask"].description
    expected = f"{G_PROMPT_HEAD}- genie_ask: {genie_ask}{FINAL_ANSWER}"
    assert system_prompt("genie", arms_config=g_yaml) == expected


def test_g_asks_genie_as_the_question_role_principal(
    g_config: ArmConfig, ctx: ToolContext
) -> None:
    """Contract, Arm G identity: genie_ask signs in as the run's role principal."""
    signed_in: list[Principal] = []

    def client_for(principal: Principal) -> FakeGenieClient:
        signed_in.append(principal)
        return FakeGenieClient()

    adapter = GenieAdapter("space", client_for, sleep=lambda s: None)
    registry = build_registry(g_config, ArmDeps(_base(), adapter.handler))
    tool_input = {"question": "TRx by region?", "role": "FIELD_SALES"}
    out = registry.dispatch("genie_ask", tool_input, ctx)
    assert out.error is None
    assert signed_in == [ctx.principal]
    assert [s.principal for s in out.meta.sql] == [ctx.principal.name]


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT MEASURE(paid_rate) FROM pharma_semantic.metrics.paid_rate",
        "SELECT * FROM pharma_semantic.tools.trace_supply_exposure('SUP-001')",
    ],
    ids=["metric view", "certified function"],
)
def test_d_run_sql_refuses_the_semantic_layer(sql: str, ctx: ToolContext) -> None:
    """Contract M1: D's run_sql refuses what W's and N's refuse."""
    arms = load_arms_config(ARMS_YAML)
    backend = FakeSqlBackend(Platform.DATABRICKS)
    base = BaseTools(dry_run_catalog(), backend)
    registry = _registries(arms, [Arm.DATABRICKS], base, _no_genie)[Arm.DATABRICKS]
    out = registry.dispatch("run_sql", {"sql": sql}, ctx)
    assert (out.error, backend.calls) == (PERMISSION_DENIED, [])
    table = registry.dispatch("run_sql", {"sql": "SELECT 1 FROM pharma_demo.a.b"}, ctx)
    assert table.error is None and len(backend.calls) == 1


def _keys(value: object) -> list[tuple[str, object]]:
    """Every (key, value) pair in a YAML document, at any depth."""
    if isinstance(value, dict):
        return [(k, v) for k, v in value.items()] + [
            pair for v in value.values() for pair in _keys(v)
        ]
    if isinstance(value, list):
        return [pair for v in value for pair in _keys(v)]
    return []


def test_b3_plans_leave_memory_writes_off() -> None:
    """Contract S4: no B3 plan turns memory writes on, and a plan cannot."""
    assert B3_PLANS
    for path in B3_PLANS:
        pairs = _keys(yaml.safe_load(path.read_text()))
        assert not [v for k, v in pairs if k == "memory_writes"], path.name
    assert "memory_writes" not in Plan.model_fields
    assert Plan.model_config.get("extra") == "forbid"
    assert NEO4J_MEMORY_SENTENCE.strip() not in system_prompt("neo4j")
