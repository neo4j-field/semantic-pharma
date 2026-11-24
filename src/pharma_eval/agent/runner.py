"""The batch runner: schedule, run, and write C4 records, transcripts and raw logs.

Layout under eval/results/<batch>/:
- runs.jsonl                  one C4 RunRecord per attempt
- transcripts/<run_id>.json   the full run: messages, tool calls with C3 envelopes
- raw/<run_id>.jsonl          start, model, tool and end events in the original style

A run that fails for an infra reason gets a record with infra_error set, the error
class and its message. pharma_eval.agent.infra decides what counts. The runner tries
the same spec again, with the same seed and replicate, up to harness.infra_retries
more times. `pharma-eval run --rerun-infra` re-runs the runs whose last attempt still
failed. Every attempt stays in runs.jsonl, so the report can count them. A retry's
transcript and raw log are named <run_id>.attempt<n> so no attempt is overwritten.
Resuming a batch checks the recorded dataset, model, layer and resource settings.

An LLMRequestError is different: the gateway refused the request, or Databricks
sign-in failed, and every later run would fail the same way. The runner writes that
attempt with infra_error set, then raises the error and the batch stops.

A run whose conversation outgrows the model's context window is not an infra
failure. The loop ends it with stop_reason context_too_long and the batch goes on.
Its record has no infra_error, so a restart does not run it again, and scoring gives
it 0.

Each model call carries the run id and the arm as AI Gateway request tags.
"""

from __future__ import annotations

import json
import logging
import random
from collections import Counter
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError, HarnessConfig, Principal
from pharma_eval.agent.cost import cost_usd
from pharma_eval.agent.infra import InfraError, error_text
from pharma_eval.agent.llm import LLMClient, LLMError, LLMRequestError
from pharma_eval.agent.loop import AgentRun, run_agent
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
from pharma_semantic.shared.tool_contract import Platform, utc_timestamp
from pharma_settings.resources import ResourceNames

INFRA_ERRORS: tuple[type[Exception], ...] = (
    InfraError,
    LLMError,
    ConfigError,
    OSError,
)
GENIE_TOOLS = frozenset({"genie_ask"})

log = logging.getLogger(__name__)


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
                    tool=call.name,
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

    def _transcript_inputs(self) -> dict[str, Any]:
        return {
            "catalog_settings": ResourceNames.from_env().catalog_settings(),
            "effort": self.harness.effort,
            "model_endpoint": self.harness.llm.endpoint,
            "max_turns": self.harness.max_turns,
            "max_tokens": self.harness.max_tokens,
            "thinking_display": self.harness.thinking_display,
        }

    def _check_batch_inputs(
        self, schedule: list[RunSpec], previous: list[RunRecord]
    ) -> None:
        batches = {spec.batch for spec in schedule}
        arms = {(spec.batch, spec.arm) for spec in schedule}
        expected = self._transcript_inputs()
        for record in previous:
            if record.batch not in batches:
                continue
            changed = [
                name
                for name, old, current in (
                    ("manifest_hash", record.manifest_hash, self.manifest_hash),
                    ("model", record.model, self.harness.model),
                    ("fabric_auth", record.fabric_auth, self.harness.fabric_auth.value),
                )
                if old != current
            ]
            if (record.batch, record.arm) in arms and record.layer_snapshot != (
                self.layer_snapshots.get(record.arm, "none")
            ):
                changed.append("layer_snapshot")
            path = self.results_dir / record.transcript_path
            if path.is_file():
                transcript = json.loads(path.read_text(encoding="utf-8"))
                changed.extend(
                    key
                    for key, value in expected.items()
                    if key in transcript and transcript[key] != value
                )
            if changed:
                fields = ", ".join(changed)
                raise ConfigError(
                    f"{record.run_id} used different batch inputs ({fields}). "
                    "Restore those inputs or start a new batch."
                )

    def run_all(
        self,
        schedule: list[RunSpec],
        *,
        only_failed: bool = False,
        on_record: Callable[[RunRecord], None] | None = None,
    ) -> list[RunRecord]:
        previous = read_runs(self.runs_path) if self.runs_path.exists() else []
        self._check_batch_inputs(schedule, previous)
        done = {r.run_id for r in previous if r.infra_error is None}
        failed = {r.run_id for r in previous if r.infra_error} - done
        attempts = Counter(r.run_id for r in previous)
        records = []
        for spec in schedule:
            if spec.run_id in done or (only_failed and spec.run_id not in failed):
                continue
            for _ in range(1 + self.harness.infra_retries):
                attempts[spec.run_id] += 1
                record, fatal = self._attempt(spec, attempts[spec.run_id])
                records.append(record)
                if on_record is not None:
                    on_record(record)
                if fatal is not None:
                    raise fatal
                if record.infra_error is None:
                    break
        return records

    def attempt_counts(self) -> Counter[str]:
        """How many attempts runs.jsonl already holds for each run id."""
        if not self.runs_path.exists():
            return Counter()
        return Counter(r.run_id for r in read_runs(self.runs_path))

    def run_one(self, spec: RunSpec, attempt: int = 1) -> RunRecord:
        """Run one attempt and write it. Raises LLMRequestError after writing an
        attempt the gateway refused."""
        record, fatal = self._attempt(spec, attempt)
        if fatal is not None:
            raise fatal
        return record

    def _attempt(
        self, spec: RunSpec, attempt: int
    ) -> tuple[RunRecord, LLMRequestError | None]:
        """Run and write one attempt. Also returns the error that must stop the
        batch, if there is one, so run_all can report the record first."""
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
        started_at = utc_timestamp()
        start_event = {
            "ts": started_at,
            "type": "start",
            "run_id": spec.run_id,
            "attempt": attempt,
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
        fatal: LLMRequestError | None = None
        try:
            run = run_agent(
                llm=self.llm,
                registry=registry,
                system=system,
                user=user_message(question.role, question.question),
                ctx=ctx,
                max_turns=self.harness.max_turns,
                tags={"run_id": spec.run_id, "arm": spec.arm.value},
            )
        except LLMRequestError as exc:
            # Checked before the run boundary below, which would let the batch go
            # on. The attempt is written first, then the batch stops.
            fatal = exc
            infra_error = f"{type(exc).__name__}: {error_text(exc)}"
            run = AgentRun(stop_reason="infra_error")
        except INFRA_ERRORS as exc:
            infra_error = f"{type(exc).__name__}: {error_text(exc)}"
            run = AgentRun(stop_reason="infra_error")
        except Exception as exc:
            # The run boundary. Any other failure, such as a driver or SDK error a
            # tool did not map, ends this run only. The batch goes on and the
            # record is marked for --rerun-infra.
            log.exception("run %s failed", spec.run_id)
            infra_error = f"{type(exc).__name__}: {error_text(exc)}"
            run = AgentRun(stop_reason="infra_error")
        stem = spec.run_id if attempt == 1 else f"{spec.run_id}.attempt{attempt}"
        record = self._record(spec, principal, started_at, run, infra_error, stem)
        self._write(spec, record, run, system, start_event, principal.application_id)
        return record, fatal

    def _record(
        self,
        spec: RunSpec,
        principal: Principal,
        started_at: str,
        run: AgentRun,
        infra_error: str | None,
        stem: str,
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
            transcript_path=f"transcripts/{stem}.json",
            raw_path=f"raw/{stem}.jsonl",
            executed_sql=executed_statements(run, principal),
            infra_error=infra_error,
            fabric_auth=self.harness.fabric_auth.value,
            stop_reason=run.stop_reason,
        )

    def _write(
        self,
        spec: RunSpec,
        record: RunRecord,
        run: AgentRun,
        system: str,
        start_event: dict[str, Any],
        principal_id: str | None = None,
    ) -> None:
        transcript = {
            "run_id": record.run_id,
            "attempt": start_event["attempt"],
            "agent": spec.arm.value,
            "qid": spec.question.id,
            "question": spec.question.question,
            "role": spec.question.role.value,
            "principal": start_event["principal"],
            "principal_id": principal_id,
            **self._transcript_inputs(),
            "purpose": list(spec.question.purpose),
            "model": self.harness.model,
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
            "ts": utc_timestamp(),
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
