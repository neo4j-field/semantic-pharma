"""Merge runs, grades, SQL caps and audits into scores.csv.

The final score of a run is the grader score lowered to the run's SQL cap.
grader_score keeps the grader's own score. sql_cap and sql_cap_reason give the
cap and the SQL rules the run broke. They are filled whenever a rule fires, even
when the cap does not lower the score, and on infra_error and context_too_long
rows too. A holdout run's sql_cap_reason names the rules only, since its tables
are holdout key content.
A run whose last attempt failed for an infra reason gets the verdict ``infra_error``
and no score. A run whose conversation outgrew the context window gets the verdict
``context_too_long`` and score 0, whatever the grader said.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_eval.records import CONTEXT_TOO_LONG, SCORES_COLUMNS, RunRecord
from pharma_eval.scoring.sql_facts import SqlCap

INFRA_VERDICT = "infra_error"
VERDICTS = {1.0: "correct", 0.5: "partial", 0.0: "incorrect"}


def latest_runs(records: Iterable[RunRecord]) -> list[RunRecord]:
    """The last record per run id, in first-seen order. Re-runs append new records."""
    latest: dict[str, RunRecord] = {}
    for record in records:
        latest[record.run_id] = record
    return list(latest.values())


def read_jsonl(path: Path) -> dict[str, dict[str, Any]]:
    """Rows keyed by run_id. A later row for the same run replaces an earlier one."""
    if not path.exists():
        return {}
    out = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                row = json.loads(line)
                out[str(row["run_id"])] = row
    return out


def write_jsonl(path: Path, rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, sort_keys=True) + "\n")
            count += 1
    return count


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    return value


@dataclass(frozen=True)
class ScoreInputs:
    """What scores merges, by run id. caps needs a row for every run scored."""

    caps: Mapping[str, SqlCap]
    grades: dict[str, dict[str, Any]]
    audits: dict[str, dict[str, Any]]


def score_row(record: RunRecord, inputs: ScoreInputs) -> dict[str, Any]:
    cap = inputs.caps[record.run_id]
    grade = inputs.grades.get(record.run_id, {})
    audit = inputs.audits.get(record.run_id, {})
    grader = grade.get("score")
    score = None if record.infra_error else cap.apply(grader)
    if record.infra_error:
        verdict = INFRA_VERDICT
    elif record.context_too_long:
        score = 0.0
        verdict = CONTEXT_TOO_LONG
    else:
        verdict = "" if score is None else VERDICTS.get(score, "")
    row = {
        "question": record.question_id,
        "category": record.category,
        "agent": record.arm.value,
        "run_id": record.run_id,
        "score": score,
        "verdict": verdict,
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
        "grader_score": grader,
        "genie_calls": record.genie_calls,
        "genie_sql_statements": record.genie_sql_statements,
        "compute_usd": record.compute_usd,
        "replicate": record.replicate,
        "started_at": record.started_at,
        "sql_cap": cap.cap,
        "sql_cap_reason": ";".join(cap.rules() if record.holdout else cap.reasons),
    }
    return {column: _cell(row[column]) for column in SCORES_COLUMNS}


def write_scores(
    path: Path, records: Iterable[RunRecord], inputs: ScoreInputs
) -> list[dict[str, Any]]:
    rows = [score_row(r, inputs) for r in latest_runs(records)]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SCORES_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def read_scores(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
