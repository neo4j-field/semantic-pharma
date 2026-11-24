"""The batch runner: schedule, run, and write C4 records, transcripts and raw logs.

Layout under eval/results/<batch>/:
- runs.jsonl                  one C4 RunRecord per attempt
- transcripts/<run_id>.json   the full run: messages, tool calls with C3 envelopes
- raw/<run_id>.jsonl          start, model, tool and end events in the original style

A run that fails for an infra reason gets a record with infra_error set and no
retry. `pharma-eval run --rerun-infra` re-runs only those runs. Every failed attempt
stays in runs.jsonl, so the report can count them.
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError, HarnessConfig, Principal
from pharma_eval.agent.cost import cost_usd
from pharma_eval.agent.llm import LLMClient, LLMError
from pharma_eval.agent.loop import AgentRun, run_agent, utc_now
from pharma_eval.agent.prompts import system_prompt, user_message
from pharma_eval.agent.registry import ToolContext, ToolRegistry
from pharma_eval.questions import Question
from pharma_eval.records import (
    Arm,
    ExecutedStatement,
    Role,
    RunRecord,
    append_run,
    read_runs,
)
from pharma_semantic.shared.tool_contract import Platform

INFRA_ERRORS: tuple[type[Exception], ...] = (LLMError, ConfigError, OSError)
GENIE_TOOLS = frozenset({"genie_ask"})


@dataclass(frozen=True)
class RunSpec:
    batch: str
    arm: Arm
    question: Question
    replicate: int

    @property
    def run_id(self) -> str:
        return f"{self.batch}_{self.arm.value}_{self.question.id}_r{self.replicate}"


def build_schedule(
    batch: str,
    arms: Iterable[Arm],
    questions: Iterable[Question],
    replicates: int,
    seed: int,
) -> list[RunSpec]:
    """Interleave arms and questions, shuffled within each replicate block."""
    arms = list(arms)
    questions = list(questions)
    schedule: list[RunSpec] = []
    for replicate in range(1, replicates + 1):
        block = [RunSpec(batch, a, q, replicate) for q in questions for a in arms]
        random.Random(f"{seed}:{replicate}").shuffle(block)
        schedule.extend(block)
    return schedule


def executed_statements(run: AgentRun, principal: Principal) -> list[ExecutedStatement]:
    statements = []
    for call in run.tool_calls:
        source = "genie" if call.name in GENIE_TOOLS else "agent"
        for stmt in call.envelope.get("meta", {}).get("sql", []):
            statements.append(
                ExecutedStatement(
                    platform=Platform(stmt["platform"]),
                    sql=stmt["sql"],
                    principal=stmt.get("principal") or principal.name,
                    started_at=stmt.get("started_at") or call.started_at,
                    source=source,
                    rows_returned=stmt.get("rows_returned"),
                    error=stmt.get("error"),
                )
            )
    return statements


@dataclass
class Runner:
    """Runs specs and writes their outputs. Clients come in from outside."""

    results_dir: Path
    harness: HarnessConfig
    arm_prompts: dict[Arm, str]
    registries: dict[Arm, ToolRegistry]
    principals: dict[Role, Principal]
    llm: LLMClient
    as_of: str
    manifest_hash: str = "unknown"
    layer_snapshots: dict[Arm, str] = field(default_factory=dict)

    @property
    def runs_path(self) -> Path:
        return self.results_dir / "runs.jsonl"

    def completed_ids(self) -> set[str]:
        if not self.runs_path.exists():
            return set()
        return {r.run_id for r in read_runs(self.runs_path) if r.infra_error is None}

    def failed_ids(self) -> set[str]:
        if not self.runs_path.exists():
            return set()
        return {r.run_id for r in read_runs(self.runs_path) if r.infra_error} - (
            self.completed_ids()
        )

    def run_all(
        self,
        schedule: list[RunSpec],
        *,
        only_failed: bool = False,
        on_record: Callable[[RunRecord], None] | None = None,
    ) -> list[RunRecord]:
        done = self.completed_ids()
        failed = self.failed_ids()
        records = []
        for spec in schedule:
            if spec.run_id in done or (only_failed and spec.run_id not in failed):
                continue
            record = self.run_one(spec)
            records.append(record)
            if on_record is not None:
                on_record(record)
        return records

    def run_one(self, spec: RunSpec) -> RunRecord:
        question = spec.question
        principal = self.principals[question.role]
        ctx = ToolContext(
            run_id=spec.run_id,
            question_id=question.id,
            role=question.role,
            principal=principal,
            purpose=question.purpose,
        )
        system = system_prompt(self.arm_prompts[spec.arm], self.as_of)
        registry = self.registries[spec.arm]
        started_at = utc_now()
        start_event = {
            "ts": started_at,
            "type": "start",
            "run_id": spec.run_id,
            "agent": spec.arm.value,
            "qid": question.id,
            "question": question.question,
            "role": question.role.value,
            "principal": principal.name,
            "effort": self.harness.effort,
            "model": self.harness.model,
            "tools": registry.names(),
        }
        infra_error: str | None = None
        try:
            run = run_agent(
                llm=self.llm,
                registry=registry,
                system=system,
                user=user_message(question.role, question.question),
                ctx=ctx,
                max_turns=self.harness.max_turns,
            )
        except INFRA_ERRORS as exc:
            infra_error = f"{type(exc).__name__}: {exc}"
            run = AgentRun(stop_reason="infra_error")
        record = self._record(spec, principal, started_at, run, infra_error)
        self._write(spec, record, run, system, start_event)
        return record

    def _record(
        self,
        spec: RunSpec,
        principal: Principal,
        started_at: str,
        run: AgentRun,
        infra_error: str | None,
    ) -> RunRecord:
        sql_calls = [c for c in run.tool_calls if c.name == "run_sql"]
        genie_calls = [c for c in run.tool_calls if c.name in GENIE_TOOLS]
        return RunRecord(
            run_id=spec.run_id,
            batch=spec.batch,
            arm=spec.arm,
            question_id=spec.question.id,
            category=spec.question.category,
            role=spec.question.role,
            replicate=spec.replicate,
            holdout=spec.question.holdout,
            model=self.harness.model,
            manifest_hash=self.manifest_hash,
            layer_snapshot=self.layer_snapshots.get(spec.arm, "none"),
            started_at=started_at,
            latency_s=run.latency_s,
            model_turns=run.model_turns,
            tool_calls=len(run.tool_calls),
            sql_queries=len(sql_calls),
            sql_errors=sum(1 for c in sql_calls if c.is_error),
            genie_calls=len(genie_calls),
            genie_sql_statements=sum(
                len(c.envelope.get("meta", {}).get("sql", [])) for c in genie_calls
            ),
            cost_usd=round(cost_usd(run.usage, self.harness.prices), 4),
            compute_usd=None,
            final_answer=run.answer,
            transcript_path=f"transcripts/{spec.run_id}.json",
            raw_path=f"raw/{spec.run_id}.jsonl",
            executed_sql=executed_statements(run, principal),
            infra_error=infra_error,
        )

    def _write(
        self,
        spec: RunSpec,
        record: RunRecord,
        run: AgentRun,
        system: str,
        start_event: dict[str, Any],
    ) -> None:
        transcript = {
            "run_id": record.run_id,
            "agent": spec.arm.value,
            "qid": spec.question.id,
            "question": spec.question.question,
            "role": spec.question.role.value,
            "principal": start_event["principal"],
            "purpose": list(spec.question.purpose),
            "model": self.harness.model,
            "effort": self.harness.effort,
            "system": system,
            "answer": run.answer,
            "stop_reason": run.stop_reason,
            "model_turns": run.model_turns,
            "usage": run.usage.as_dict(),
            "cost_usd": record.cost_usd,
            "latency_s": run.latency_s,
            "infra_error": record.infra_error,
            "tool_calls": [
                {
                    "step": c.step,
                    "tool_use_id": c.tool_use_id,
                    "name": c.name,
                    "input": c.input,
                    "started_at": c.started_at,
                    "is_error": c.is_error,
                    "envelope": c.envelope,
                }
                for c in run.tool_calls
            ],
            "messages": run.messages,
        }
        transcript_path = self.results_dir / record.transcript_path
        transcript_path.parent.mkdir(parents=True, exist_ok=True)
        transcript_path.write_text(
            json.dumps(transcript, indent=1, default=str), encoding="utf-8"
        )
        end_event = {
            "ts": utc_now(),
            "type": "end",
            "run_id": record.run_id,
            "agent": spec.arm.value,
            "qid": spec.question.id,
            "answer": run.answer,
            "stop_reason": run.stop_reason,
            "model_turns": run.model_turns,
            "tool_calls": [c.name for c in run.tool_calls],
            "usage": run.usage.as_dict(),
            "cost_usd": record.cost_usd,
            "latency_s": run.latency_s,
            "infra_error": record.infra_error,
        }
        raw_path = self.results_dir / record.raw_path
        raw_path.parent.mkdir(parents=True, exist_ok=True)
        with raw_path.open("w", encoding="utf-8") as handle:
            for event in [start_event, *run.events, end_event]:
                handle.write(json.dumps(event, default=str) + "\n")
        append_run(self.runs_path, record)
