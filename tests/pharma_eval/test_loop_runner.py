from __future__ import annotations

import json
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent import runner as runner_module
from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import main as eval_main
from pharma_eval.agent.cli import print_record
from pharma_eval.agent.config import ConfigError, HarnessConfig, Prices, load_principals
from pharma_eval.agent.cost import Usage, cost_usd
from pharma_eval.agent.fakes import (
    FakeClock,
    FakeSqlBackend,
    ScriptedLLM,
    dry_run_catalog,
    text_response,
    tool_response,
    tool_use,
)
from pharma_eval.agent.llm import LLMContextTooLongError, LLMError, LLMResponse
from pharma_eval.agent.loop import MODEL_CONTEXT_WINDOW_EXCEEDED, run_agent
from pharma_eval.agent.prompts import system_prompt, user_message
from pharma_eval.agent.registry import ToolContext, ToolRegistry, ToolSpec
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.questions import load_questions
from pharma_eval.records import CONTEXT_TOO_LONG, Arm, Role, ToolUse, read_runs
from pharma_semantic.shared.tool_contract import Platform, ToolResult


def _registry() -> ToolRegistry:
    registry = ToolRegistry()
    BaseTools(dry_run_catalog(), FakeSqlBackend(Platform.DATABRICKS)).register(registry)
    return registry


def test_cost_matches_price_sheet() -> None:
    usage = Usage(1_000_000, 1_000_000, 1_000_000, 1_000_000)
    assert cost_usd(usage, Prices()) == pytest.approx(4 + 20 + 0.2 + 5)
    total = Usage()
    total.add(Usage(1, 2, 3, 4))
    total.add(Usage(1, 2, 3, 4))
    assert total.as_dict()["output"] == 4


def test_loop_runs_tools_and_returns_answer(ctx: ToolContext) -> None:
    sql, tables = tool_use("run_sql", {"sql": "SELECT 1"}), tool_use("list_tables", {})
    llm = ScriptedLLM([tool_response(sql, tables), text_response("The answer is 1.")])
    run = run_agent(llm=llm, registry=_registry(), system="sys", user="q", ctx=ctx)
    assert run.answer == "The answer is 1."
    assert run.stop_reason == "end_turn"
    assert run.model_turns == 2
    assert [c.name for c in run.tool_calls] == ["run_sql", "list_tables"]
    assert run.usage.output_tokens == 400
    results = llm.requests[1]["messages"][-1]["content"]
    assert [r["type"] for r in results] == ["tool_result", "tool_result"]
    assert llm.requests[0]["tools"]


def test_loop_stops_at_turn_cap(ctx: ToolContext) -> None:
    use = {"sql": "SELECT 1"}
    llm = ScriptedLLM([tool_response(tool_use("run_sql", use)) for _ in range(5)])
    run = run_agent(
        llm=llm, registry=_registry(), system="sys", user="q", ctx=ctx, max_turns=3
    )
    assert run.stop_reason == "max_turns"
    assert run.model_turns == 3
    assert len(llm.requests) == 3


def test_prompts_carry_date_and_role() -> None:
    for name in ("warehouse", "databricks", "neo4j"):
        prompt = system_prompt(name, "2026-10-01")
        assert "2026" in prompt
        assert "pharma_demo" in prompt and "supply_demo.dbo" in prompt
        assert "T-SQL" not in prompt and "no cross-database join" not in prompt
    message = user_message(Role.FIELD_SALES, "What is X?")
    assert "FIELD_SALES" in message
    assert "What is X?" in message


class FailingLLM:
    def create(self, **kwargs: object) -> LLMResponse:
        raise LLMError("overloaded")


def _runner(root: Path, tmp_path: Path, llm: object) -> Runner:
    principals = load_principals(root / "eval/config/principals.yaml")
    return Runner(
        results_dir=tmp_path,
        harness=HarnessConfig(),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: _registry()},
        principals=principals,
        llm=llm,  # type: ignore[arg-type]
        as_of="2026-10-01",
        manifest_hash="abc",
    )


def test_runner_writes_record_and_transcript(root: Path, tmp_path: Path) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    sql = tool_response(tool_use("run_sql", {"sql": "SELECT 1"}))
    runner = _runner(root, tmp_path, ScriptedLLM([sql, text_response("Done.")]))
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    assert (record.run_id, record.sql_queries) == ("B1_W_Q1_r1", 1)
    assert record.cost_usd > 0
    [stmt], principal = record.executed_sql, runner.principals[question.role]
    assert (stmt.sql, stmt.principal) == ("SELECT 1", principal.name)
    assert stmt.tool == "run_sql" and stmt.agent_written
    assert read_runs(runner.runs_path)[0].run_id == record.run_id
    transcript = json.loads((tmp_path / record.transcript_path).read_text())
    assert transcript["agent"] == "W"
    assert transcript["tool_calls"][0]["envelope"]["meta"]["sql"]
    assert (tmp_path / record.raw_path).exists()


def test_runner_records_tokens_and_genie_latency(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each genie_ask call takes 1.25 s on the loop's clock. run_sql takes none."""
    clock = FakeClock()

    def genie(_input: dict[str, Any], _ctx: ToolContext) -> ToolResult:
        clock.sleep(1.25)
        return ToolResult(result="rows")

    monkeypatch.setattr(runner_module, "run_agent", partial(run_agent, clock=clock))
    ask, sql = tool_use("genie_ask", {}), tool_use("run_sql", {"sql": "SELECT 1"})
    llm = ScriptedLLM([tool_response(ask, sql), tool_response(ask), text_response("")])
    runner = _runner(root, tmp_path, llm)
    runner.registries[Arm.WAREHOUSE].register(ToolSpec("genie_ask", "", {}, genie))
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    [read] = read_runs(runner.runs_path)
    got = (read.cached_input_tokens, read.uncached_input_tokens, read.genie_latency_s)
    assert got == (3 * 1000, 3 * (10 + 500), 2.5) and read == record
    uses = [ToolUse("genie_ask", 1), ToolUse("run_sql", 1), ToolUse("genie_ask", 2)]
    assert (list(read.tool_uses), [s.turn for s in read.executed_sql]) == (uses, [1])


class OutgrowsTheWindowLLM:
    """Answers the first call of each run with a tool call, then says the
    conversation is too long."""

    def __init__(self) -> None:
        self.calls = 0

    def create(self, **kwargs: object) -> LLMResponse:
        self.calls += 1
        if self.calls % 2:
            return tool_response(tool_use("run_sql", {"sql": "SELECT 1"}))
        raise LLMContextTooLongError(
            "Error code: 400 - prompt is too long: 1000001 tokens > 1000000 maximum"
        )


def test_loop_ends_a_conversation_over_the_context_window(ctx: ToolContext) -> None:
    llm = OutgrowsTheWindowLLM()
    run = run_agent(llm=llm, registry=_registry(), system="sys", user="q", ctx=ctx)
    assert run.stop_reason == CONTEXT_TOO_LONG
    # The turn before the error counts, with its usage and its tool call.
    assert run.model_turns == 1
    assert run.usage.output_tokens > 0
    assert [c.name for c in run.tool_calls] == ["run_sql"]
    assert run.events[-1]["type"] == "model_error"
    assert "prompt is too long" in run.events[-1]["error"]


def test_loop_ends_a_run_when_the_model_fills_the_context_window(
    ctx: ToolContext,
) -> None:
    # The response stops mid-turn, with a tool call the model never finished.
    use = tool_use("run_sql", {"sql": "SELECT 1"})
    cut_off = tool_response(use, text="Partial answer")
    cut_off.stop_reason = MODEL_CONTEXT_WINDOW_EXCEEDED
    llm = ScriptedLLM([tool_response(use), cut_off, text_response("never asked")])
    run = run_agent(llm=llm, registry=_registry(), system="sys", user="q", ctx=ctx)
    assert run.stop_reason == CONTEXT_TOO_LONG
    assert run.model_turns == 2
    # Only the first turn's tool call ran.
    assert len(run.tool_calls) == 1
    assert len(llm.requests) == 2
    assert run.events[-1]["stop_reason"] == MODEL_CONTEXT_WINDOW_EXCEEDED


def test_runner_goes_on_after_a_run_over_the_context_window(
    root: Path, tmp_path: Path
) -> None:
    qs = load_questions(root / "eval/questions/questions.yaml")
    schedule = [RunSpec("B1", Arm.WAREHOUSE, qs.by_id(q), 1) for q in ("Q1", "Q2")]
    runner = _runner(root, tmp_path, OutgrowsTheWindowLLM())
    records = runner.run_all(schedule)
    # One attempt each: the batch goes on and nothing is retried.
    assert [r.run_id for r in records] == ["B1_W_Q1_r1", "B1_W_Q2_r1"]
    for record in records:
        assert (record.infra_error, record.stop_reason) == (None, CONTEXT_TOO_LONG)
        assert record.context_too_long and record.cost_usd > 0
        assert record.sql_queries == 1
    assert read_runs(runner.runs_path) == records
    # A restart skips both runs.
    assert runner.run_all(schedule) == []
    raw = (tmp_path / records[0].raw_path).read_text().splitlines()
    assert json.loads(raw[-1])["stop_reason"] == CONTEXT_TOO_LONG


def test_run_progress_names_a_run_over_the_context_window(
    root: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    runner = _runner(root, tmp_path, OutgrowsTheWindowLLM())
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    print_record(record)
    assert capsys.readouterr().out.rstrip().endswith(f" {CONTEXT_TOO_LONG}")


def test_dry_run_cli(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(root)
    assert eval_main(["dry-run", "--results-dir", str(tmp_path)]) == 0
    records = read_runs(tmp_path / "runs.jsonl")
    assert {r.arm for r in records} == set(Arm)
    assert all(r.infra_error is None for r in records)


INPUTS: tuple[str, ...] = ("manifest_hash", "model", "model_endpoint", "effort")
INPUTS += ("max_turns", "max_tokens", "thinking_display", "catalog_settings")


@pytest.mark.parametrize("setting", INPUTS)
def test_rerun_refuses_changed_batch_inputs(
    setting: str, root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    spec = RunSpec("B1", Arm.WAREHOUSE, question, 1)
    previous = _runner(root, tmp_path, FailingLLM()).run_one(spec)
    assert previous.infra_error
    llm = ScriptedLLM([text_response("unexpected")])
    retry = _runner(root, tmp_path, llm)
    match setting:
        case "manifest_hash":
            retry.manifest_hash = "another-manifest"
        case "model_endpoint":
            llm_settings = replace(retry.harness.llm, endpoint="another-endpoint")
            retry.harness = replace(retry.harness, llm=llm_settings)
        case "catalog_settings":
            monkeypatch.setenv("PHARMA_DBX_DATA_CATALOG", "another_data")
        case _:
            value: Any = 1 if setting.startswith("max_") else "different"
            retry.harness = replace(retry.harness, **{setting: value})
    with pytest.raises(ConfigError, match=setting):
        retry.run_all([spec])
    assert not llm.requests
    assert read_runs(retry.runs_path) == [previous]


def test_rerun_accepts_a_transcript_written_before_model_settings_were_recorded(
    root: Path, tmp_path: Path
) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    spec = RunSpec("B1", Arm.WAREHOUSE, question, 1)
    failed = _runner(root, tmp_path, FailingLLM()).run_one(spec)
    transcript_path = tmp_path / failed.transcript_path
    legacy = json.loads(transcript_path.read_text())
    for field in ("model_endpoint", "max_turns", "max_tokens", "thinking_display"):
        del legacy[field]
    transcript_path.write_text(json.dumps(legacy))

    retry = _runner(root, tmp_path, ScriptedLLM([text_response("recovered")]))
    [record] = retry.run_all([spec])
    assert record.final_answer == "recovered"
    assert record.transcript_path != failed.transcript_path
    assert read_runs(retry.runs_path) == [failed, record]
    transcript = json.loads((tmp_path / record.transcript_path).read_text())
    assert transcript["model_endpoint"] == retry.harness.llm.endpoint
    assert transcript["max_turns"] == retry.harness.max_turns
