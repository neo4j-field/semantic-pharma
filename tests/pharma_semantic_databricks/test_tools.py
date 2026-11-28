"""Arm D tools: input shapes, the C3 envelope and the SQL they run."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
import yaml

from pharma_eval.agent.sql_guard import check_read_only
from pharma_semantic.databricks import tools
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.functions import compile_functions
from pharma_semantic.databricks.joins import join_edges
from pharma_semantic.shared.tool_contract import (
    ARM_D_FIXED_TOOL_SCHEMAS,
    ARM_N_TOOL_SCHEMAS,
    ARM_N_TOOLS,
    ROW_LIMIT,
    TIMEOUT_S,
    Platform,
)

ARMS = Path(__file__).resolve().parents[2] / "eval" / "config" / "arms.yaml"


class FakeError(Exception):
    pass


@dataclass
class Rows:
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool = False


@dataclass
class Principal:
    name: str


@dataclass
class Ctx:
    principal: Principal = field(default_factory=lambda: Principal("sp-supply-planner"))


@dataclass
class FakeExecutor:
    result: Rows = field(default_factory=lambda: Rows(["a"], [[1]]))
    fail: str | None = None
    calls: list[tuple[str, Any, int, int]] = field(default_factory=list)

    def execute(self, sql: str, principal: Any, max_rows: int, timeout_s: int) -> Rows:
        self.calls.append((sql, principal, max_rows, timeout_s))
        if self.fail:
            raise FakeError(self.fail)
        return self.result


def _arm_d_tools() -> dict[str, str | None]:
    arms = yaml.safe_load(ARMS.read_text())["arms"]["D"]["tools"]
    return {t["name"]: t.get("mirrors") for t in arms if t["name"] != "genie_ask"}


def test_tool_names_match_the_harness_arm_d_tools() -> None:
    assert set(tools.TOOL_NAMES) == set(_arm_d_tools())
    for tool in tools.MIRRORED:
        mirrors = _arm_d_tools()[tool.tool]
        assert mirrors == (tool.function if tool.function in ARM_N_TOOLS else None)


@pytest.mark.parametrize("tool", tools.MIRRORED, ids=lambda t: t.tool)
def test_mirrored_inputs_match_the_tool_schema(tool: tools.MirroredTool) -> None:
    shape = ARM_D_FIXED_TOOL_SCHEMAS.get(tool.tool) or ARM_N_TOOL_SCHEMAS[tool.function]
    schema = shape.input_schema
    assert [p.name for p in tool.params] == list(schema["properties"])
    assert {p.name for p in tool.params if p.required} == set(schema["required"])
    for p in tool.params:
        assert p.json_type == schema["properties"][p.name]["type"]


def test_uc_describe_input_matches_the_harness_schema() -> None:
    schema = ARM_D_FIXED_TOOL_SCHEMAS["uc_describe"].input_schema
    assert list(schema["properties"]) == ["object"]


def test_mirrored_tools_match_the_compiled_functions(ctx: BuildContext) -> None:
    compiled = {
        f.name: f for f in compile_functions(ctx, join_edges(ctx.kb, ctx.catalog))
    }
    assert {t.function for t in tools.MIRRORED} == set(compiled)
    for tool in tools.MIRRORED:
        fn = compiled[tool.function]
        assert fn.fq_name == tool.fq_function
        assert [(p.name, p.required, p.json_type) for p in fn.params] == [
            (p.name, p.required, p.json_type) for p in tool.params
        ]


def test_mirrored_call_records_principal_and_start_time() -> None:
    executor = FakeExecutor(Rows(["finding", "decision"], [["summary", "allow"]], True))
    handlers = tools.DatabricksTools(executor, (FakeError,)).handlers()
    out = handlers["uc_check_policy"](
        {
            "tables": ["pharma_demo.raw_3p.pathpt_lvl"],
            "role": "MARKET_ACCESS",
            "purpose": "x",
        },
        Ctx(),
    )
    assert out.error is None
    sql, principal, max_rows, timeout_s = executor.calls[0]
    assert sql == (
        "SELECT * FROM pharma_semantic.tools.check_policy("
        "ARRAY('pharma_demo.raw_3p.pathpt_lvl'), 'MARKET_ACCESS', 'x')"
    )
    assert principal.name == "sp-supply-planner"
    assert (max_rows, timeout_s) == (ROW_LIMIT, TIMEOUT_S)
    assert out.result["rows"] == [{"finding": "summary", "decision": "allow"}]
    assert out.meta.platform == Platform.DATABRICKS
    assert out.meta.truncated is True
    assert out.meta.rows_returned == 1
    [stmt] = out.meta.sql
    assert stmt.principal == "sp-supply-planner"
    assert stmt.started_at and stmt.started_at.endswith("+00:00")
    assert stmt.sql == sql
    assert stmt.rows_returned == 1


def test_optional_inputs_become_null() -> None:
    executor = FakeExecutor()
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_trace_supply_exposure"]({"supplier_id": "SUP-014"}, Ctx())
    assert executor.calls[0][0].endswith("trace_supply_exposure('SUP-014', NULL)")


def test_quotes_are_escaped() -> None:
    executor = FakeExecutor()
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_get_reference"]({"set_name": "x' OR 1=1 --"}, Ctx())
    sql = executor.calls[0][0]
    check_read_only(sql)
    assert "'x\\' OR 1=1 --'" in sql or "'x'' OR 1=1 --'" in sql


def test_failed_statement_is_recorded() -> None:
    executor = FakeExecutor(fail="PERMISSION_DENIED")
    handlers = tools.DatabricksTools(executor, (FakeError,)).handlers()
    out = handlers["uc_shortest_bom_path"](
        {"material_id": "RM-221", "finished_good": "FG-1001"}, Ctx()
    )
    assert out.result is None
    assert out.error == "PERMISSION_DENIED"
    [stmt] = out.meta.sql
    assert stmt.error == "PERMISSION_DENIED"
    assert stmt.principal == "sp-supply-planner"
    assert stmt.started_at
    assert "error" in out.to_dict()


@pytest.mark.parametrize(
    ("name", "tool_input"),
    [
        ("uc_shortest_bom_path", {"material_id": "RM-221"}),
        ("uc_get_reference", {"set_name": 3}),
        ("uc_check_policy", {"tables": "t", "role": "r", "purpose": "p"}),
        ("uc_trace_supply_exposure", {"supplier_id": "S", "extra": 1}),
        ("uc_describe", {"object": "core.account"}),
        ("uc_describe", {"object": "a.b.c; DROP TABLE x"}),
    ],
)
def test_bad_input_returns_an_error_without_sql(
    name: str, tool_input: dict[str, Any]
) -> None:
    executor = FakeExecutor()
    out = tools.DatabricksTools(executor).handlers()[name](tool_input, Ctx())
    assert out.error
    assert out.result is None
    assert not executor.calls
    assert out.meta.sql == []


def test_every_tool_sql_passes_the_harness_guard() -> None:
    executor = FakeExecutor(
        Rows(["section", "name", "data_type", "comment", "value"], [])
    )
    handlers = tools.DatabricksTools(executor).handlers()
    handlers["uc_describe"]({"object": "pharma_semantic.metrics.paid_rate"}, Ctx())
    handlers["uc_describe"]({"object": "supply_demo.dbo.bom"}, Ctx())
    handlers["uc_trace_supply_exposure"]({"supplier_id": "SUP-014"}, Ctx())
    handlers["uc_shortest_bom_path"]({"material_id": "a", "finished_good": "b"}, Ctx())
    handlers["uc_get_reference"]({"set_name": "lead_times", "key": "API"}, Ctx())
    handlers["uc_check_policy"]({"tables": [], "role": "r", "purpose": "p"}, Ctx())
    assert len(executor.calls) == 7
    for sql, *_ in executor.calls:
        check_read_only(sql)


def test_uc_describe_folds_facts() -> None:
    columns = ["section", "name", "data_type", "comment", "value"]
    rows: list[list[Any]] = [
        ["column", "acct_id", "string", "Account key", "NO"],
        ["column_tag", "acct_id.pii", None, None, "false"],
        ["constraint", "account_pk", "PRIMARY KEY", None, None],
        ["object", "account", "MANAGED", "Customer accounts", None],
        ["table_tag", "system.certification_status", None, None, "certified"],
    ]
    executor = FakeExecutor(Rows(columns, rows))
    out = tools.DatabricksTools(executor).uc_describe(
        {"object": "pharma_demo.core.account"}, Ctx()
    )
    result = out.result
    assert result["found"] is True
    assert result["comment"] == "Customer accounts"
    assert result["tags"] == {"system.certification_status": "certified"}
    assert result["columns"][0]["tags"] == {"pii": "false"}
    assert result["constraints"] == [{"name": "account_pk", "type": "PRIMARY KEY"}]
    assert "table_name = 'account'" in executor.calls[0][0]


def test_uc_describe_reports_a_missing_object() -> None:
    columns = ["section", "name", "data_type", "comment", "value"]
    executor = FakeExecutor(Rows(columns, []))
    out = tools.DatabricksTools(executor).uc_describe({"object": "a.b.c"}, Ctx())
    assert out.result["found"] is False


def test_factory_without_executor_returns_an_error() -> None:
    tools._configured = None
    out = tools.tool_handler("uc_describe")({"object": "a.b.c"}, Ctx())
    assert out.error and "no Databricks executor" in out.error


def test_factory_uses_the_configured_executor() -> None:
    executor = FakeExecutor()
    tools.configure(executor, (FakeError,))
    try:
        out = tools.tool_handler("uc_get_reference")({"set_name": "lead_times"}, Ctx())
    finally:
        tools._configured = None
    assert out.error is None
    assert executor.calls


def test_factory_rejects_unknown_names() -> None:
    with pytest.raises(KeyError):
        tools.tool_handler("genie_ask")
