"""Merge runs, checks, grades, audits and human reviews into scores.csv.

The final score of a run is the human score when a reviewer gave one, else the
deterministic checker score when the question has a checker, else the grader score.
A checks.jsonl row with deferred facts has no checker score yet, so ``scores``
refuses it until the fact grades are merged.
A run whose last attempt failed for an infra reason gets the verdict ``infra_error``
and no score. A run whose conversation outgrew the context window gets the verdict
``context_too_long`` and score 0, whatever the checker or grader said. A human score
replaces that 0, and the verdict stays, so the report still counts how the run
ended.
"""

from __future__ import annotations

import csv
import json
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import CONTEXT_TOO_LONG, SCORES_COLUMNS, RunRecord
from pharma_eval.scoring.checker import FactOwner
from pharma_eval.scoring.grader import VALID_SCORES, VERDICTS

INFRA_VERDICT = "infra_error"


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


class CheckFact(BaseModel):
    """One fact of a checks.jsonl row."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    ok: bool
    main: bool
    detail: str
    owner: FactOwner


class CheckRow(BaseModel):
    """One checks.jsonl row.

    checker_part scores the checker's own facts and the either facts it passed.
    deferred names the facts the fact grader judges. score is the checker part
    when nothing is deferred, and None otherwise.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    checker_part: float
    verdict: str
    facts: tuple[CheckFact, ...]
    deferred: tuple[str, ...]
    score: float | None

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.checker_part not in VALID_SCORES:
            raise ValueError(f"checker_part {self.checker_part} is not a valid score")
        if VERDICTS[self.checker_part] != self.verdict:
            part = self.checker_part
            raise ValueError(
                f"verdict {self.verdict} does not match checker_part {part}"
            )
        if self.deferred and self.score is not None:
            raise ValueError("score must be None while facts are deferred")
        if not self.deferred and self.score != self.checker_part:
            raise ValueError("score must equal checker_part when nothing is deferred")
        unlisted = [
            f.name
            for f in self.facts
            if f.owner is FactOwner.EITHER and not f.ok and f.name not in self.deferred
        ]
        if unlisted:
            raise ValueError(f"failed either facts {unlisted} are not deferred")
        return self


def read_checks(path: Path) -> dict[str, CheckRow]:
    """checks.jsonl rows by run id. A row without a deferred list comes from an
    older checker, so it and every other row the model refuses raise ConfigError
    with the run ids."""
    rows = read_jsonl(path)
    old = sorted(run_id for run_id, row in rows.items() if "deferred" not in row)
    if old:
        raise ConfigError(
            f"{path} rows of runs {old} have no deferred list, so the file is from "
            "an older checker; run pharma-score check again"
        )
    return _validate_rows(path, rows, CheckRow)


def _validate_rows[RowT: BaseModel](
    path: Path, rows: Mapping[str, object], model: type[RowT]
) -> dict[str, RowT]:
    """rows validated as model, by run id. Rows the model refuses raise one
    ConfigError naming every such run with each field and message."""
    out = {}
    bad: dict[str, str] = {}
    for run_id, row in rows.items():
        try:
            out[run_id] = model.model_validate(row)
        except ValidationError as exc:
            # The field and message only: the input values could hold answer or
            # key text.
            bad[run_id] = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'row'}: {e['msg']}"
                for e in exc.errors()
            )
    if bad:
        details = " | ".join(f"{run_id}: {why}" for run_id, why in sorted(bad.items()))
        raise ConfigError(f"{path} rows of runs {sorted(bad)} are not valid: {details}")
    return out


def require_no_deferred(
    checks: dict[str, CheckRow],
    records: Iterable[RunRecord],
    human: dict[str, float],
) -> None:
    """Refuse check rows with deferred facts whose score scores would use, naming
    the runs. Their score needs the fact grades. A run whose latest record is an
    infra error or outgrew the context window, or that has a human score, does not
    use its check score, so its row is skipped. Every other deferred row raises,
    including one for a run that is not in records."""
    unused = {
        r.run_id
        for r in latest_runs(records)
        if r.infra_error or r.context_too_long or r.run_id in human
    }
    deferred = sorted(
        run_id
        for run_id, row in checks.items()
        if row.deferred and run_id not in unused
    )
    if deferred:
        raise ConfigError(
            f"runs {deferred} have deferred facts and no checker score; run "
            "pharma-score grade-facts"
        )


class FactGradeRow(BaseModel):
    """One fact_grades.jsonl row: the fact grader's reply for one run.

    facts names the deferred facts it judged. score is the grader's own ``s``.
    owns_main says whether a judged fact is main, which ``grader_part`` needs.
    check_sha256 hashes the full request the client sent and harness.yaml model,
    so a changed answer, key, model or request setting makes the row stale.
    response_model is the model id the response itself reports, and one file
    holds rows of one id. A model swap behind the same endpoint is caught only
    once a new row records the new id.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    run_id: str
    facts: tuple[str, ...]
    owns_main: bool
    check_sha256: str
    # The Messages API response's own `model` field (Message.model, carried as
    # LLMResponse.model), not the endpoint name the request sent.
    response_model: str
    score: float
    verdict: str
    correct_facts: tuple[str, ...]
    missed_or_wrong: tuple[str, ...]
    rationale: str
    usage: dict[str, int]

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if not self.facts:
            raise ValueError("a fact grade needs the deferred facts it judged")
        if len(self.check_sha256) != 64 or not all(
            c in "0123456789abcdef" for c in self.check_sha256
        ):
            raise ValueError("check_sha256 must be 64 lowercase hex digits")
        if not self.response_model.strip():
            raise ValueError("response_model must name the model that graded")
        if self.score not in VALID_SCORES or VERDICTS[self.score] != self.verdict:
            raise ValueError(f"score {self.score} and verdict {self.verdict} differ")
        return self


def read_fact_grades(path: Path) -> dict[str, FactGradeRow]:
    """fact_grades.jsonl rows by run id, or none when the file does not exist. A
    row the model refuses raises ConfigError with its run id, and so does a run
    with more than one line, since either line could be the paid one."""
    if not path.exists():
        return {}
    rows = []
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError as exc:
            # exc.msg names the fault and quotes none of the line.
            raise ConfigError(f"{path} line {number} is not JSON: {exc.msg}") from exc
        if not isinstance(row, dict) or "run_id" not in row:
            raise ConfigError(f"{path} line {number} is not a row with a run_id")
        rows.append(row)
    counts = Counter(str(row["run_id"]) for row in rows)
    repeated = sorted(run_id for run_id, n in counts.items() if n > 1)
    if repeated:
        raise ConfigError(
            f"{path} has more than one line for runs {repeated}; one run has one "
            "fact grade"
        )
    return _validate_rows(path, {str(row["run_id"]): row for row in rows}, FactGradeRow)


def require_one_response_model(path: Path, rows: Mapping[str, FactGradeRow]) -> None:
    """Raises ConfigError naming the runs on each id when rows record more than
    one response model."""
    ids: dict[str, list[str]] = {}
    for run_id, row in rows.items():
        ids.setdefault(row.response_model, []).append(run_id)
    if len(ids) > 1:
        named = {model: sorted(runs) for model, runs in sorted(ids.items())}
        raise ConfigError(
            f"{path} rows record more than one response model, {named}; one file "
            "holds one grader model, so move it aside to grade under another"
        )


def _human_score(raw: str, path: Path, identifier: str) -> float:
    message = f"{path}: {identifier}: human_score must be 0, 0.5 or 1"
    try:
        score = float(raw)
    except ValueError as exc:
        raise ConfigError(message) from exc
    if score not in VALID_SCORES:
        raise ConfigError(message)
    return score


def read_human(path: Path | None) -> dict[str, float]:
    """run_id to human_score from a CSV with those two columns."""
    if path is None or not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        return {
            row["run_id"]: _human_score(row["human_score"], path, row["run_id"])
            for row in csv.DictReader(handle)
            if row.get("human_score", "").strip()
        }


def final_score(
    deterministic: float | None, grader: float | None, human: float | None
) -> float | None:
    for value in (human, deterministic, grader):
        if value is not None:
            return value
    return None


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    return value


@dataclass(frozen=True)
class ScoreInputs:
    checks: dict[str, CheckRow]
    grades: dict[str, dict[str, Any]]
    audits: dict[str, dict[str, Any]]
    human: dict[str, float]


def score_row(record: RunRecord, inputs: ScoreInputs) -> dict[str, Any]:
    check = inputs.checks.get(record.run_id)
    grade = inputs.grades.get(record.run_id, {})
    audit = inputs.audits.get(record.run_id, {})
    deterministic = None if check is None else check.score
    grader = grade.get("score")
    human = inputs.human.get(record.run_id)
    score = None if record.infra_error else final_score(deterministic, grader, human)
    if record.infra_error:
        verdict = INFRA_VERDICT
    elif record.context_too_long:
        score = 0.0 if human is None else human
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
        "deterministic_score": deterministic,
        "grader_score": grader,
        "human_score": human,
        "genie_calls": record.genie_calls,
        "genie_sql_statements": record.genie_sql_statements,
        "compute_usd": record.compute_usd,
        "replicate": record.replicate,
        "started_at": record.started_at,
    }
    return {column: _cell(row[column]) for column in SCORES_COLUMNS}


def write_scores(
    path: Path, records: Iterable[RunRecord], inputs: ScoreInputs
) -> list[dict[str, Any]]:
    latest = latest_runs(records)
    require_no_deferred(inputs.checks, latest, inputs.human)
    rows = [score_row(r, inputs) for r in latest]
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(SCORES_COLUMNS))
        writer.writeheader()
        writer.writerows(rows)
    return rows


def read_scores(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))
