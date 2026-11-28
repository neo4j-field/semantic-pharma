"""pharma-score: audit, score and report a batch.

pharma-score audit --results-dir eval/results/B1 [--query-history-csv history.csv]
pharma-score scores --results-dir eval/results/B1
pharma-score report --results-dir eval/results/B1
pharma-score holdout-audit --results-dir eval/results/B1
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path

from pharma_eval.agent.config import ConfigError

# tests/conftest.py patches Gateway here to refuse live clients.
from pharma_eval.agent.llm import Gateway as Gateway
from pharma_eval.agent.llm import LLMError, LLMRequestError
from pharma_eval.questions import Question
from pharma_eval.records import RunRecord, read_runs
from pharma_eval.scoring.auditor import (
    Auditor,
    HistoryStatement,
    QueryHistorySource,
    StaticQueryHistory,
    audit_transcript,
    load_transcript,
)
from pharma_eval.scoring.holdout_audit import AuditInputs, holdout_audit
from pharma_eval.scoring.report import build_report
from pharma_eval.scoring.scores import (
    ScoreInputs,
    latest_runs,
    read_jsonl,
    read_scores,
    write_jsonl,
    write_scores,
)
from pharma_eval.scoring.scoring_files import DEFAULT_HOLDOUT_KEY as DEFAULT_HOLDOUT_KEY
from pharma_eval.scoring.scoring_files import (
    DEFAULT_HOLDOUT_QUESTIONS as DEFAULT_HOLDOUT_QUESTIONS,
)
from pharma_eval.scoring.scoring_files import (
    holdout_path,
    key_files,
    keys,
    questions,
    runs,
)
from pharma_eval.scoring.sql_facts import sql_cap
from pharma_semantic.shared.cli_common import (
    DEFAULT_GOLDEN,
    DEFAULT_QUESTIONS,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_INFRA,
    EXIT_OK,
    load_settings,
)
from pharma_settings import EnvFileError

DEV_PREFIX = "DEV"


def _question(questions: dict[str, Question], record: RunRecord) -> Question:
    """The record's question, or a ConfigError that names the missing id."""
    if record.question_id not in questions:
        raise ConfigError(
            f"question {record.question_id} of run {record.run_id} is in no question "
            "file; pass every question file the batch used with --questions"
        )
    return questions[record.question_id]


def _require_key_entries(
    records: Sequence[RunRecord],
    questions: dict[str, Question],
    key: Mapping[str, object],
    key_names: str,
) -> None:
    """Stop when a run's question has no key entry, since its SQL cap cannot be
    known. A question in no question file stops first. Dev questions never have a
    key, so a batch of them gets one error that names each dev question."""
    missing = [r for r in records if _question(questions, r).id not in key]
    dev = sorted(
        {r.question_id for r in missing if r.question_id.startswith(DEV_PREFIX)}
    )
    if dev:
        raise ConfigError(
            f"dev questions {dev} have no key entry, so they get no SQL cap; "
            "dev batches are not graded"
        )
    if missing:
        first = missing[0]
        raise ConfigError(
            f"question {first.question_id} of run {first.run_id} has no entry in "
            f"{key_names}; add it to the answer key"
        )


def _require_holdout_match(
    records: Sequence[RunRecord], holdout_ids: frozenset[str]
) -> None:
    """Stop when a run's holdout flag does not match the key its entry comes
    from. scores hides a holdout run's cap tables by record.holdout, so a run
    with a holdout key entry and no flag would print holdout key tables. The
    error names run ids and the direction only."""
    unflagged = sorted(
        r.run_id for r in records if r.question_id in holdout_ids and not r.holdout
    )
    flagged = sorted(
        r.run_id for r in records if r.holdout and r.question_id not in holdout_ids
    )
    problems = []
    if unflagged:
        problems.append(f"runs {unflagged}: holdout key id, run not flagged holdout")
    if flagged:
        problems.append(
            f"runs {flagged}: run flagged holdout, id not in the holdout key"
        )
    if problems:
        raise ConfigError("; ".join(problems))


def _history_csv(path: Path) -> StaticQueryHistory:
    with path.open(encoding="utf-8", newline="") as handle:
        return StaticQueryHistory(
            [
                HistoryStatement(
                    sql=row["statement_text"],
                    executed_by=row["executed_by"],
                    start_time=row["start_time"],
                    status=row["execution_status"],
                )
                for row in csv.DictReader(handle)
            ]
        )


def cmd_audit(args: argparse.Namespace) -> int:
    history: QueryHistorySource | None = None
    if args.query_history_csv is not None:
        history = _history_csv(args.query_history_csv)
    auditor = Auditor()
    rows = []
    for record in runs(args.results_dir):
        if record.infra_error:
            continue
        transcript = load_transcript(args.results_dir / record.transcript_path)
        rows.append(audit_transcript(transcript, auditor, history).to_dict())
    count = write_jsonl(args.results_dir / "audit.jsonl", rows)
    total = sum(r["violation_count"] for r in rows)
    print(f"audited {count} runs, {total} violations")
    return EXIT_OK


def _require_grades(
    path: Path, records: Sequence[RunRecord], grades: Mapping[str, object]
) -> None:
    """Every completed latest run needs a grade row, so one with no row is a
    ConfigError, and a missing file is too. infra_error and context_too_long
    runs need no row."""
    missing = sorted(
        r.run_id
        for r in latest_runs(records)
        if not (r.infra_error or r.context_too_long) and r.run_id not in grades
    )
    if missing:
        raise ConfigError(
            f"runs {missing} have no row in {path}; every completed run needs one"
        )


def cmd_scores(args: argparse.Namespace) -> int:
    """Every latest run's grade score, capped by its SQL. A run with no key entry
    stops scores before it writes."""
    d = args.results_dir
    question_map = questions(args.questions)
    records = runs(d)
    answer_keys = keys(args, records)
    key = answer_keys.entries
    _require_key_entries(records, question_map, key, key_files(args))
    _require_holdout_match(records, answer_keys.holdout_ids)
    grades = read_jsonl(d / "grades.jsonl")
    _require_grades(d / "grades.jsonl", records, grades)
    inputs = ScoreInputs(
        caps={r.run_id: sql_cap(key[r.question_id], r) for r in records},
        grades=grades,
        audits=read_jsonl(d / "audit.jsonl"),
    )
    rows = write_scores(d / "scores.csv", records, inputs)
    print(f"wrote {len(rows)} rows to {d / 'scores.csv'}")
    return EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    d = args.results_dir
    attempts = Counter(
        r.arm.value for r in read_runs(d / "runs.jsonl") if r.infra_error
    )
    text = build_report(
        read_scores(d / "scores.csv"),
        title=args.title or f"Eval report: {d.name}",
        n_boot=args.n_boot,
        seed=args.seed,
        infra_attempts=dict(attempts),
        audits=read_jsonl(d / "audit.jsonl"),
    )
    out = args.out or d / "report.md"
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return EXIT_OK


def cmd_holdout_audit(args: argparse.Namespace) -> int:
    """Check the holdout runs of a batch. Writes nothing."""
    inputs = AuditInputs(
        results_dir=args.results_dir,
        questions=tuple(args.questions),
        key=args.key,
        holdout_key=holdout_path(args),
        before_report=args.before_report,
    )
    # keys reads the two key paths from a Namespace, so it gets one built here.
    key_args = argparse.Namespace(key=inputs.key, holdout_key=inputs.holdout_key)
    report = holdout_audit(inputs, lambda records: keys(key_args, records))
    print(report.format())
    return EXIT_OK if report.passed else EXIT_FAILED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-score", description=__doc__.split("\n")[0]
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def questions(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--questions",
            type=Path,
            action="append",
            help=f"question file, repeatable; default {DEFAULT_QUESTIONS}",
        )

    def batch(p: argparse.ArgumentParser, *, key: bool = True) -> None:
        p.add_argument("--results-dir", type=Path, required=True)
        questions(p)
        if key:
            p.add_argument("--key", type=Path, default=DEFAULT_GOLDEN)
            p.add_argument(
                "--holdout-key",
                type=Path,
                help=f"holdout answer key; default {DEFAULT_HOLDOUT_KEY} if it exists",
            )

    p = sub.add_parser("audit", help="governance audit over the run transcripts")
    batch(p, key=False)
    p.add_argument(
        "--query-history-csv",
        type=Path,
        help="exported system.query.history with statement_text, executed_by, "
        "start_time and execution_status columns",
    )
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("scores", help="merge everything into scores.csv")
    batch(p)
    p.set_defaults(func=cmd_scores)

    p = sub.add_parser("report", help="per-arm and per-category report")
    p.add_argument("--results-dir", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--title")
    p.add_argument("--n-boot", type=int, default=10_000)
    p.add_argument("--seed", type=int, default=0)
    p.set_defaults(func=cmd_report)

    p = sub.add_parser(
        "holdout-audit",
        help=(
            "check that holdout content stays out of the eval agents' inputs "
            "(system prompt, question, tool names) and out of scores.csv and "
            "report.md"
        ),
    )
    batch(p)
    p.add_argument(
        "--before-report",
        action="store_true",
        help="allow a missing report.md; an existing one is still scanned",
    )
    p.set_defaults(func=cmd_holdout_audit)
    return parser


def main(argv: list[str] | None = None) -> int:
    load_settings("pharma-score")
    args = build_parser().parse_args(argv)
    if getattr(args, "questions", None) is None and "questions" in vars(args):
        args.questions = [DEFAULT_QUESTIONS]
        if DEFAULT_HOLDOUT_QUESTIONS.exists():
            args.questions.append(DEFAULT_HOLDOUT_QUESTIONS)
    try:
        return int(args.func(args))
    except (ConfigError, EnvFileError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except LLMRequestError as exc:
        print(f"model request refused: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except LLMError as exc:
        # The gateway or the network failed after the client's own retries. A
        # restart picks up where this one stopped.
        print(f"model call failed with an infra error: {exc}", file=sys.stderr)
        return EXIT_INFRA


if __name__ == "__main__":
    sys.exit(main())
