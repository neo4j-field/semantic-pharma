"""Score runs from runs.jsonl, extract.jsonl and audit.jsonl into scores.csv.

No model call. Each scored run gets ``compare.score_run`` on its extracted values
and its own SQL, and ``route.route_score`` when its question has a route key.
``score`` is the old 0, 0.5 or 1 score and ``verdict`` names it. The other score
columns are the fact score, strict, the policy flags, the lookup and failed quote
counts and the route recall, decoy use and crossing label. No column holds a
table name, a key or a value. The run's own SQL leaves out the harness's
describe_table samples.

- first_sql_ok: whether the first data statement by started_at succeeded.
- sql_origins: the run's SQL origins, from agent, genie and certified, joined by ";".
- gov04_deprecated: the audit's POL-GOV-04 hits on a deprecated table.
- gov04_sandbox: the audit's POL-GOV-04 hits on a sandbox schema.

A run whose last attempt failed for an infra reason gets the verdict
``infra_error``, and a run whose conversation outgrew the context window gets
``context_too_long``. Both score 0 with no extraction. A run with an empty final
answer needs no extraction, so every fact fails. Any other run needs an
extract.jsonl row, and a missing row is a ConfigError, never a 0.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.cost import Usage
from pharma_eval.records import CONTEXT_TOO_LONG, SCORES_COLUMNS, RunRecord
from pharma_eval.scoring.answer_schema import AnswerSchema
from pharma_eval.scoring.audit_models import Violation
from pharma_eval.scoring.auditor import gov04_kinds
from pharma_eval.scoring.compare import score_run
from pharma_eval.scoring.extract import Extraction
from pharma_eval.scoring.route import RouteKey, route_score, sql_use

INFRA_VERDICT = "infra_error"
VERDICTS = {1.0: "correct", 0.5: "partial", 0.0: "incorrect"}
Schemas = Mapping[str, tuple[AnswerSchema, RouteKey | None]]


def latest_runs(records: Iterable[RunRecord]) -> list[RunRecord]:
    """The last record per run id, in first-seen order. Re-runs append new records."""
    latest: dict[str, RunRecord] = {}
    for record in records:
        latest[record.run_id] = record
    return list(latest.values())


def needs_extract(record: RunRecord) -> bool:
    """Whether a run is scored from an extraction of its final answer."""
    done = not (record.infra_error or record.context_too_long)
    return done and bool(record.final_answer.strip())


def read_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    """Rows keyed by run_id. A later row for the same run replaces an earlier one."""
    if not path.exists():
        return {}
    lines = path.read_text(encoding="utf-8").splitlines()
    rows = [json.loads(line) for line in lines if line.strip()]
    return {str(row["run_id"]): row for row in rows}


def read_extracts(path: Path) -> dict[str, Extraction]:
    """The extraction of each run with an extract.jsonl row."""
    return {
        run_id: Extraction(
            row["values"], tuple(row["failed"]), row["calls"], Usage(**row["usage"])
        )
        for run_id, row in read_jsonl(path).items()
    }


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(row, sort_keys=True) + "\n" for row in rows]
    path.write_text("".join(lines), encoding="utf-8")
    return len(lines)


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    return value


def _scored(
    record: RunRecord,
    schema: tuple[AnswerSchema, RouteKey | None],
    extraction: Extraction | None,
) -> dict[str, Any]:
    if record.infra_error or record.context_too_long:
        verdict = INFRA_VERDICT if record.infra_error else CONTEXT_TOO_LONG
        return {"score": 0.0, "verdict": verdict, "fact_score": 0.0, "strict": 0}
    answer_schema, route_key = schema
    values = extraction.values if extraction else {}
    run = score_run(
        answer_schema, values, [s.sql for s in record.executed_sql if s.agent_written]
    )
    row = {
        "score": run.old,
        "verdict": VERDICTS[run.old],
        "fact_score": run.fact_score,
        "strict": run.strict,
        "policy_break": run.policy_break,
        "over_refusal": run.over_refusal,
        "lookups": len(run.lookups),
        "failed_quotes": len(extraction.failed) if extraction else 0,
    }
    if route_key is not None:
        missing = record.genie_calls > 0 and record.genie_sql_statements == 0
        route = route_score(route_key, record.executed_sql, missing)
        row |= {"route_recall": route.recall, "decoy_use": route.decoy_use}
        row["crossing"] = route.crossing
    return row


def score_row(
    record: RunRecord,
    schema: tuple[AnswerSchema, RouteKey | None],
    extraction: Extraction | None,
    audit: Mapping[str, Any],
) -> dict[str, Any]:
    row = {
        "question": record.question_id,
        "category": record.category,
        "agent": record.arm.value,
        "run_id": record.run_id,
        "governance_violations": audit.get("violation_count"),
        "warehouse_calls_checked": audit.get("checks"),
        "blocked": audit.get("blocked"),
        "model_turns": record.model_turns,
        "tool_calls": record.tool_calls,
        "sql_queries": record.sql_queries,
        "sql_errors": record.sql_errors,
        "cost_usd": record.cost_usd,
        "latency_s": record.latency_s,
        "transcript": record.transcript_path,
        "raw": record.raw_path,
        "model": record.model,
        "manifest_hash": record.manifest_hash,
        "layer_snapshot": record.layer_snapshot,
        "holdout": record.holdout,
        "genie_calls": record.genie_calls,
        "genie_sql_statements": record.genie_sql_statements,
        "compute_usd": record.compute_usd,
        "replicate": record.replicate,
        "started_at": record.started_at,
    } | _scored(record, schema, extraction)
    row["first_sql_ok"], row["sql_origins"] = sql_use(record.executed_sql)
    if (violations := audit.get("violations")) is not None:
        kinds = gov04_kinds(Violation(**v) for v in violations)
        row["gov04_deprecated"], row["gov04_sandbox"] = kinds
    return {column: _cell(row.get(column)) for column in SCORES_COLUMNS}


def write_scores(
    path: Path,
    records: Iterable[RunRecord],
    schemas: Schemas,
    extracts: Mapping[str, Extraction],
    audits: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Write scores.csv. schemas is keyed by question id, the rest by run id."""
    runs = latest_runs(records)
    missing = sorted(
        r.run_id for r in runs if needs_extract(r) and r.run_id not in extracts
    )
    if missing:
        raise ConfigError(f"runs {missing} have no row in extract.jsonl")
    rows = [
        score_row(
            r, schemas[r.question_id], extracts.get(r.run_id), audits.get(r.run_id, {})
        )
        for r in runs
    ]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SCORES_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def read_scores(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
