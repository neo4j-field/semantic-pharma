from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import _print_record
from pharma_eval.agent.cli import main as eval_main
from pharma_eval.agent.config import (
    ConfigError,
    HarnessConfig,
    Prices,
    Principal,
    load_principals,
)
from pharma_eval.agent.cost import Usage, cost_usd
from pharma_eval.agent.fakes import (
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
from pharma_eval.agent.registry import ToolContext, ToolRegistry
from pharma_eval.agent.runner import Runner, RunSpec, build_schedule
from pharma_eval.questions import load_questions
from pharma_eval.records import CONTEXT_TOO_LONG, Arm, Role, read_runs
from pharma_semantic.shared.tool_contract import Platform


def _registry() -> ToolRegistry:
    backends = {p: FakeSqlBackend(platform=p) for p in Platform}
    registry = ToolRegistry()
    BaseTools(dry_run_catalog(), dict(backends), 3).register(registry)
    return registry


def test_cost_matches_price_sheet() -> None:
    usage = Usage(1_000_000, 1_000_000, 1_000_000, 1_000_000)
    assert cost_usd(usage, Prices()) == pytest.approx(4 + 20 + 0.2 + 5)
    total = Usage()
    total.add(Usage(1, 2, 3, 4))
    total.add(Usage(1, 2, 3, 4))
    assert total.as_dict()["output"] == 4


def test_loop_runs_tools_and_returns_answer(ctx: ToolContext) -> None:
    llm = ScriptedLLM(
        [
            tool_response(
                tool_use("run_sql", {"platform": "databricks", "sql": "SELECT 1"}),
                tool_use("list_tables", {"platform": "fabric"}),
            ),
            text_response("The answer is 1."),
        ]
    )
    run = run_agent(
        llm=llm, registry=_registry(), system="sys", user="question", ctx=ctx
    )
    assert run.answer == "The answer is 1."
    assert run.stop_reason == "end_turn"
    assert run.model_turns == 2
    assert [c.name for c in run.tool_calls] == ["run_sql", "list_tables"]
    assert run.usage.output_tokens == 400
    results = llm.requests[1]["messages"][-1]["content"]
    assert [r["type"] for r in results] == ["tool_result", "tool_result"]
    assert llm.requests[0]["tools"]


def test_loop_stops_at_turn_cap(ctx: ToolContext) -> None:
    use = {"platform": "databricks", "sql": "SELECT 1"}
    llm = ScriptedLLM([tool_response(tool_use("run_sql", use)) for _ in range(5)])
    run = run_agent(
        llm=llm,
        registry=_registry(),
        system="sys",
        user="q",
        ctx=ctx,
        max_turns=3,
    )
    assert run.stop_reason == "max_turns"
    assert run.model_turns == 3
    assert len(llm.requests) == 3


def test_prompts_carry_date_and_role() -> None:
    assert "2026" in system_prompt("warehouse", "2026-10-01")
    message = user_message(Role.FIELD_SALES, "What is X?")
    assert "FIELD_SALES" in message
    assert "What is X?" in message


def test_schedule_is_deterministic_and_interleaved(root: Path) -> None:
    qs = load_questions(root / "eval/questions/questions.yaml").questions[:3]
    arms = list(Arm)
    first = build_schedule("B1", arms, qs, 2, seed=7)
    again = build_schedule("B1", arms, qs, 2, seed=7)
    other = build_schedule("B1", arms, qs, 2, seed=8)
    assert [s.run_id for s in first] == [s.run_id for s in again]
    assert [s.run_id for s in first] != [s.run_id for s in other]
    assert len({s.run_id for s in first}) == 18
    assert {s.replicate for s in first[:9]} == {1}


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
    llm = ScriptedLLM(
        [
            tool_response(
                tool_use("run_sql", {"platform": "databricks", "sql": "SELECT 1"})
            ),
            text_response("Done."),
        ]
    )
    runner = _runner(root, tmp_path, llm)
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    assert record.run_id == "B1_W_Q1_r1"
    assert record.sql_queries == 1
    assert record.cost_usd > 0
    assert record.executed_sql[0].sql == "SELECT 1"
    principal: Principal = runner.principals[question.role]
    assert record.executed_sql[0].principal == principal.name
    assert record.executed_sql[0].tool == "run_sql"
    assert record.executed_sql[0].agent_written
    assert read_runs(runner.runs_path)[0].run_id == record.run_id
    transcript = json.loads((tmp_path / record.transcript_path).read_text())
    assert transcript["agent"] == "W"
    assert transcript["tool_calls"][0]["envelope"]["meta"]["sql"]
    assert (tmp_path / record.raw_path).exists()


def test_runner_records_infra_errors_and_reruns(root: Path, tmp_path: Path) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q2")
    schedule = [RunSpec("B1", Arm.WAREHOUSE, question, 1)]
    failing = _runner(root, tmp_path, FailingLLM())
    # The first attempt plus harness.infra_retries (2) more, all recorded.
    records = failing.run_all(schedule)
    assert len(records) == 3
    assert all(r.infra_error and "LLMError" in r.infra_error for r in records)
    assert failing.failed_ids() == {"B1_W_Q2_r1"}
    fixed = _runner(root, tmp_path, ScriptedLLM([text_response("ok")]))
    assert len(fixed.run_all(schedule, only_failed=True)) == 1
    assert fixed.failed_ids() == set()
    assert fixed.run_all(schedule) == []
    assert len(read_runs(fixed.runs_path)) == 4


class OutgrowsTheWindowLLM:
    """Answers the first call of each run with a tool call, then says the
    conversation is too long."""

    def __init__(self) -> None:
        self.calls = 0

    def create(self, **kwargs: object) -> LLMResponse:
        self.calls += 1
        if self.calls % 2:
            use = tool_use("run_sql", {"platform": "databricks", "sql": "SELECT 1"})
            return tool_response(use)
        raise LLMContextTooLongError(
            "Error code: 400 - prompt is too long: 1000001 tokens > 1000000 maximum"
        )


def test_loop_ends_a_conversation_over_the_context_window(ctx: ToolContext) -> None:
    run = run_agent(
        llm=OutgrowsTheWindowLLM(),
        registry=_registry(),
        system="sys",
        user="q",
        ctx=ctx,
    )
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
    use = tool_use("run_sql", {"platform": "databricks", "sql": "SELECT 1"})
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
    questions = load_questions(root / "eval/questions/questions.yaml")
    schedule = [
        RunSpec("B1", Arm.WAREHOUSE, questions.by_id(qid), 1) for qid in ("Q1", "Q2")
    ]
    runner = _runner(root, tmp_path, OutgrowsTheWindowLLM())
    records = runner.run_all(schedule)
    # One attempt each: the batch goes on and nothing is retried.
    assert [r.run_id for r in records] == ["B1_W_Q1_r1", "B1_W_Q2_r1"]
    for record in records:
        assert record.infra_error is None
        assert record.stop_reason == CONTEXT_TOO_LONG

        assert record.context_too_long
        assert record.cost_usd > 0
        assert record.sql_queries == 1
    assert read_runs(runner.runs_path) == records
    assert runner.completed_ids() == {"B1_W_Q1_r1", "B1_W_Q2_r1"}
    assert runner.failed_ids() == set()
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
    _print_record(record)
    assert capsys.readouterr().out.rstrip().endswith(f" {CONTEXT_TOO_LONG}")


def test_dry_run_cli(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(root)
    assert eval_main(["dry-run", "--results-dir", str(tmp_path)]) == 0
    records = read_runs(tmp_path / "runs.jsonl")
    assert {r.arm for r in records} == set(Arm)
    assert all(r.infra_error is None for r in records)


@pytest.mark.parametrize(
    "setting",
    [
        "manifest_hash",
        "model",
        "model_endpoint",
        "effort",
        "max_turns",
        "max_tokens",
        "thinking_display",
        "layer_snapshot",
        "catalog_settings",
        "fabric_auth",
    ],
)
def test_rerun_refuses_changed_batch_inputs(
    setting: str, root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    spec = RunSpec("B1", Arm.WAREHOUSE, question, 1)
    first = _runner(root, tmp_path, FailingLLM())
    previous = first.run_one(spec)
    assert previous.infra_error
    llm = ScriptedLLM([text_response("unexpected")])
    retry = _runner(root, tmp_path, llm)
    match setting:
        case "manifest_hash":
            retry.manifest_hash = "another-manifest"
        case "model_endpoint":
            llm_settings = replace(retry.harness.llm, endpoint="another-endpoint")
            retry.harness = replace(retry.harness, llm=llm_settings)
        case "model" | "effort" | "thinking_display":
            text_change: dict[str, Any] = {setting: "different"}
            retry.harness = replace(retry.harness, **text_change)
        case "max_turns" | "max_tokens":
            limit_change: dict[str, Any] = {setting: 1}
            retry.harness = replace(retry.harness, **limit_change)
        case "fabric_auth":
            retry.harness = replace(retry.harness, fabric={"auth": "azure_cli"})
        case "layer_snapshot":
            retry.layer_snapshots = {Arm.WAREHOUSE: "another-layer"}
        case "catalog_settings":
            monkeypatch.setenv("PHARMA_DBX_DATA_CATALOG", "another_data")
    with pytest.raises(ConfigError, match=setting):
        retry.run_all([spec], only_failed=True)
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
    [record] = retry.run_all([spec], only_failed=True)
    assert record.final_answer == "recovered"
    assert record.transcript_path != failed.transcript_path
    assert read_runs(retry.runs_path) == [failed, record]
    transcript = json.loads((tmp_path / record.transcript_path).read_text())
    assert transcript["model_endpoint"] == retry.harness.llm.endpoint
    assert transcript["max_turns"] == retry.harness.max_turns
