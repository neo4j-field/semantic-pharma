"""pharma-score holdout-audit: check the holdout runs of one batch folder.

The checks write nothing. The holdout question ids must be the holdout key ids.
Every holdout run must carry holdout true and an id from the holdout questions,
and scores.csv must mark the same runs holdout, since report.py leaves those
rows out of the eval mean. The output names runs, question ids and paths
relative to the batch folder, never a key value or a question text.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import QuestionSetError
from pharma_eval.records import RunRecord
from pharma_eval.scoring.report import is_true
from pharma_eval.scoring.scores import read_scores
from pharma_eval.scoring.scoring_files import AnswerKeys, questions, runs

REPORT_SKIPPED = "report.md: skipped (--before-report)"


@dataclass(frozen=True)
class AuditInputs:
    """The resolved inputs of one audit. holdout_key is None when neither
    --holdout-key nor the default holdout key file exists."""

    results_dir: Path
    questions: tuple[Path, ...]
    key: Path
    holdout_key: Path | None
    before_report: bool


@dataclass(frozen=True)
class AuditReport:
    """The summary lines and the findings. The audit passes with no finding."""

    summary: tuple[str, ...]
    findings: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.findings

    def format(self) -> str:
        verdict = "PASS" if self.passed else f"FAIL ({len(self.findings)} findings)"
        return "\n".join([*self.summary, *self.findings, verdict])


def _holdout_ids(inputs: AuditInputs) -> frozenset[str]:
    for path in inputs.questions:
        if not path.is_file():
            raise ConfigError(f"questions file {path} does not exist")
    try:
        loaded = questions(inputs.questions)
    except QuestionSetError as exc:
        # The loader's message can quote a line of the file, so it is not shown.
        names = [str(p) for p in inputs.questions]
        raise ConfigError(f"cannot load the question files {names}") from exc
    ids = frozenset(q.id for q in loaded.values() if q.holdout)
    if not ids:
        raise ConfigError("no --questions file has holdout: true")
    return ids


def _require_same_ids(question_ids: frozenset[str], key_ids: frozenset[str]) -> None:
    """The holdout questions and the holdout key name the same ids. The error
    names ids only."""
    if question_ids != key_ids:
        raise ConfigError(
            "holdout questions and holdout key differ: ids only in the holdout "
            f"questions {sorted(question_ids - key_ids)}, only in the holdout key "
            f"{sorted(key_ids - question_ids)}"
        )


def _flag_findings(
    records: Sequence[RunRecord], holdout_ids: frozenset[str]
) -> list[str]:
    unflagged = sorted(
        r.run_id for r in records if r.question_id in holdout_ids and not r.holdout
    )
    flagged = sorted(
        r.run_id for r in records if r.holdout and r.question_id not in holdout_ids
    )
    out = []
    if unflagged:
        out.append(
            f"runs.jsonl: runs {unflagged}: holdout question id, run not flagged "
            "holdout"
        )
    if flagged:
        out.append(
            f"runs.jsonl: runs {flagged}: run flagged holdout, id not in the holdout "
            "questions"
        )
    return out


def _scores_findings(path: Path, records: Sequence[RunRecord]) -> list[str]:
    """scores.csv rows whose holdout column differs from their run's flag."""
    flags = {r.run_id: r.holdout for r in records}
    out = []
    for row in read_scores(path):
        run_id = row.get("run_id", "")
        if run_id not in flags:
            out.append(f"scores.csv: run {run_id}: not in runs.jsonl")
        elif is_true(row.get("holdout")) != flags[run_id]:
            out.append(f"scores.csv: run {run_id}: holdout column does not match")
    return out


def holdout_audit(
    inputs: AuditInputs, load_keys: Callable[[Sequence[RunRecord]], AnswerKeys]
) -> AuditReport:
    """Every check over inputs.results_dir. load_keys reads the eval and holdout
    keys for these records. Missing inputs raise ConfigError before any check
    runs."""
    d = inputs.results_dir
    records = runs(d)
    holdout_ids = _holdout_ids(inputs)
    if inputs.holdout_key is None:
        raise ConfigError("holdout-audit needs the holdout key; pass --holdout-key")
    _require_same_ids(holdout_ids, load_keys(records).holdout_ids)
    scores = d / "scores.csv"
    if not scores.is_file():
        raise ConfigError(f"{scores} does not exist; run pharma-score scores first")
    report = d / "report.md"
    if not report.is_file() and not inputs.before_report:
        raise ConfigError(
            f"{report} does not exist; run pharma-score report first, or pass "
            "--before-report"
        )
    findings = _flag_findings(records, holdout_ids)
    findings += _scores_findings(scores, records)
    held = sum(1 for r in records if r.holdout)
    summary: tuple[str, ...] = (
        f"runs {len(records)}: eval {len(records) - held}, holdout {held}; "
        f"holdout questions {len(holdout_ids)}",
    )
    if not report.is_file():
        summary += (REPORT_SKIPPED,)
    return AuditReport(summary, tuple(findings))
