"""pharma-score: check, grade, audit, score and report a batch.

pharma-score check --results-dir eval/results/B1 [--holdout-key holdout.json]
pharma-score grade --results-dir eval/results/B1 --max-calls 74  # the gateway
pharma-score audit --results-dir eval/results/B1 [--query-history-csv history.csv]
pharma-score sample-human --results-dir eval/results/B1 --seed 7
pharma-score scores --results-dir eval/results/B1 [--human human_review.csv]
pharma-score report --results-dir eval/results/B1
pharma-score replay-checker --original-dir <experiment-1-conversation>
pharma-score replay-grader --original-dir <experiment-1-conversation>  # the gateway
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from pharma_eval.agent.config import ConfigError, HarnessConfig, load_harness_config
from pharma_eval.agent.llm import (
    AnthropicMessagesClient,
    Gateway,
    LLMError,
    LLMRequestError,
)
from pharma_eval.questions import Question, load_questions
from pharma_eval.records import RunRecord, read_runs
from pharma_eval.scoring.auditor import (
    Auditor,
    HistoryStatement,
    QueryHistorySource,
    StaticQueryHistory,
    audit_transcript,
    load_transcript,
)
from pharma_eval.scoring.checker import (
    CheckerError,
    CheckInput,
    check,
)
from pharma_eval.scoring.grader import (
    DEFAULT_GRADER_DIR,
    Grader,
    GradeResult,
    Scrubber,
)
from pharma_eval.scoring.human_review import HUMAN_SAMPLE as HUMAN_SAMPLE
from pharma_eval.scoring.human_review import (
    HUMAN_SAMPLE_COLUMNS as HUMAN_SAMPLE_COLUMNS,
)
from pharma_eval.scoring.human_review import HUMAN_SAMPLE_KEY as HUMAN_SAMPLE_KEY
from pharma_eval.scoring.human_review import SampledRun as SampledRun
from pharma_eval.scoring.human_review import _human_scores, _write_csv
from pharma_eval.scoring.human_review import sample_human as sample_human
from pharma_eval.scoring.mixed import deferred_facts  # step 3 deletes it with check
from pharma_eval.scoring.replay import OriginalRun, replay_checker, replay_grader
from pharma_eval.scoring.report import build_report
from pharma_eval.scoring.scores import (
    CheckFact,
    CheckRow,
    ScoreInputs,
    latest_runs,
    read_checks,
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
    _key,
    _key_entry,
    _keys,
    _questions,
    _run_resources,
    _runs,
    key_files,
)
from pharma_eval.scoring.sql_facts import run_facts, sql_cap
from pharma_semantic.shared.cli_common import (
    DEFAULT_CONFIG,
    DEFAULT_GOLDEN,
    DEFAULT_QUESTIONS,
    EXIT_CONFIG,
    EXIT_INFRA,
    EXIT_OK,
    load_settings,
)
from pharma_settings import EnvFileError
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

HUMAN_KEY_COLUMNS = ("review_id", "run_id", "arm", "forced")
ORIGINAL_KEY = Path("inputs/golden_answers.json")
DEV_PREFIX = "DEV"
# The recovery_allocation checker's fact for the Q12 recovery date. The checker
# keeps this name stable, and a test checks that the checker returns it.
Q12_ID = "Q12"
Q12_RECOVERY_FACT = "recovery date within 3 days"
Q12_REVIEW_NOTE = (
    "Q12: check for the 2026-12-03 reading (next on-time PO, with reasoning shown). "
    "The key date is 2026-12-10."
)


class _ReviewKeyRow(BaseModel):
    """One row of human_review_key.csv, as the report reads it.

    A key file drawn before the Q12 rule has no forced column. Every run in it
    came from the random draw, so forced defaults to False.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    run_id: str
    forced: bool = False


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
    """Stop when a run's question has no key entry, since its run facts cannot be
    known. A question in no question file stops first. Dev questions never have a
    key, so a batch of them gets one error that names each dev question."""
    missing = [r for r in records if _question(questions, r).id not in key]
    dev = sorted(
        {r.question_id for r in missing if r.question_id.startswith(DEV_PREFIX)}
    )
    if dev:
        raise ConfigError(
            f"dev questions {dev} have no key entry, so they get no run facts; "
            "dev batches are not graded"
        )
    if missing:
        first = missing[0]
        raise ConfigError(
            f"question {first.question_id} of run {first.run_id} has no entry in "
            f"{key_names}; add it to the answer key"
        )


def cmd_check(args: argparse.Namespace) -> int:
    questions = _questions(args.questions)
    records = _runs(args.results_dir)
    key = _keys(args, records)
    rows = []
    for record in records:
        question = _question(questions, record)
        if record.infra_error or record.context_too_long or question.checker is None:
            continue
        entry = _key_entry(key, record, "no checker score, so it scores by grader")
        if entry is None:
            continue
        try:
            resources = _run_resources(args.results_dir, record)
            result = check(question.checker, _check_input(record, entry, resources))
        except CheckerError as exc:
            print(f"{record.run_id}: checker error {exc}", file=sys.stderr)
            continue
        deferred = tuple(f.name for f in deferred_facts(question, result.facts))
        row = CheckRow(
            run_id=record.run_id,
            checker_part=result.score,
            verdict=result.verdict,
            facts=tuple(CheckFact(**asdict(f)) for f in result.facts),
            deferred=deferred,
            score=None if deferred else result.score,
        )
        rows.append(row.model_dump(mode="json"))
    count = write_jsonl(args.results_dir / "checks.jsonl", rows)
    print(f"checked {count} runs into {args.results_dir / 'checks.jsonl'}")
    return EXIT_OK


def _check_input(record: RunRecord, entry: Any, resources: ResourceNames) -> CheckInput:
    return CheckInput(
        record.final_answer,
        entry,
        [s.sql for s in record.executed_sql if s.agent_written],
        resources,
    )


def _messages_client(
    args: argparse.Namespace,
    harness: HarnessConfig,
) -> AnthropicMessagesClient:
    return AnthropicMessagesClient.for_gateway(
        Gateway.from_env(harness),
        model=args.grader_endpoint or harness.llm.endpoint,
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
    )


def _grader(args: argparse.Namespace) -> Grader:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    return Grader.from_dir(_messages_client(args, harness), args.grader_dir)


def _grade_row(run_id: str, result: GradeResult) -> dict[str, Any]:
    return {
        "run_id": run_id,
        "score": result.score,
        "verdict": result.verdict,
        "correct_facts": result.correct_facts,
        "missed_or_wrong": result.missed_or_wrong,
        "rationale": result.rationale,
        "usage": result.usage.as_dict(),
    }


def cmd_grade(args: argparse.Namespace) -> int:
    """One grader call for each completed run with no grades.jsonl row, or for
    the --run-id runs. It stops before the first call when more runs need a grade
    than --max-calls allows."""
    max_calls: int | None = args.max_calls
    if max_calls is None:
        raise ConfigError(
            "grade needs --max-calls N, the most grader calls this run may make"
        )
    if max_calls < 0:
        raise ConfigError(f"--max-calls {max_calls} is below 0")
    questions = _questions(args.questions)
    records = _runs(args.results_dir)
    key = _keys(args, records)
    # Every run of the batch, whatever --run-id selects, and before the count,
    # so the --max-calls 0 count step also refuses a missing entry, at no cost.
    _require_key_entries(records, questions, key, key_files(args))
    out_path = args.results_dir / "grades.jsonl"
    existing = read_jsonl(out_path)
    completed = [r for r in records if not (r.infra_error or r.context_too_long)]
    if args.run_id:
        unknown = sorted(set(args.run_id) - {r.run_id for r in completed})
        if unknown:
            raise ConfigError(
                f"--run-id {unknown} are not completed runs in {args.results_dir}"
            )
        completed = [r for r in completed if r.run_id in args.run_id]
    todo = [r for r in completed if r.run_id not in existing]
    if len(todo) > max_calls:
        raise ConfigError(
            f"{len(todo)} runs to grade, more than --max-calls {max_calls}; raise "
            "--max-calls or name runs with --run-id"
        )
    # Every run fact is read before the first grader call, so a config error
    # stops the batch before it spends anything.
    inputs = []
    for record in todo:
        entry = key[record.question_id]
        inputs.append(
            (
                record,
                _question(questions, record),
                entry,
                run_facts(entry, record),
                _run_resources(args.results_dir, record),
            )
        )
    grader = _grader(args)
    rows = dict(existing)
    for record, question, entry, facts, resources in inputs:
        active_grader = grader
        if resources.semantic_catalog != DEFAULT_NAMES.semantic_catalog:
            active_grader = replace(
                grader, scrubber=grader.scrubber.for_resources(resources)
            )
        result = active_grader.grade(
            question.question,
            question.check,
            entry,
            record.final_answer,
            run_facts=facts,
        )
        rows[record.run_id] = _grade_row(record.run_id, result)
        write_jsonl(out_path, rows.values())
        print(f"{record.run_id}: {result.verdict}", flush=True)
    print(f"{len(rows)} grades in {out_path}")
    return EXIT_OK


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
    for record in _runs(args.results_dir):
        if record.infra_error:
            continue
        transcript = load_transcript(args.results_dir / record.transcript_path)
        rows.append(audit_transcript(transcript, auditor, history).to_dict())
    count = write_jsonl(args.results_dir / "audit.jsonl", rows)
    total = sum(r["violation_count"] for r in rows)
    print(f"audited {count} runs, {total} violations")
    return EXIT_OK


def _q12_review_runs(records: Sequence[RunRecord], checks_path: Path) -> set[str]:
    """The completed Q12 runs whose checker failed the recovery date fact.

    Each completed Q12 run needs a checks.jsonl row that holds the fact, so a
    missing row or fact is a ConfigError, not a pass.
    """
    q12 = sorted(
        r.run_id
        for r in records
        if r.question_id == Q12_ID and not r.infra_error and not r.context_too_long
    )
    if not q12:
        return set()
    checks = read_checks(checks_path)
    failed = set()
    for run_id in q12:
        if run_id not in checks:
            raise ConfigError(
                f"Q12 run {run_id} has no row in {checks_path.name}; run "
                "pharma-score check first"
            )
        facts = [f for f in checks[run_id].facts if f.name == Q12_RECOVERY_FACT]
        if not facts:
            raise ConfigError(
                f"the check row of Q12 run {run_id} has no {Q12_RECOVERY_FACT!r} fact"
            )
        if not all(f.ok for f in facts):
            failed.add(run_id)
    return failed


def cmd_sample_human(args: argparse.Namespace) -> int:
    d = args.results_dir
    out, out_key = d / HUMAN_SAMPLE, d / HUMAN_SAMPLE_KEY
    for path in (out, out_key):
        if path.exists():
            raise ConfigError(f"{path} exists; move it before drawing a new sample")
    questions = _questions(args.questions)
    records = _runs(d)
    key = _keys(args, records)
    scrubber = Scrubber.load(args.grader_dir / "scrub.yaml")
    review_q12 = _q12_review_runs(records, d / "checks.jsonl")
    sample = sample_human(
        records, seed=args.seed, fraction=args.fraction, always=review_q12
    )
    _require_key_entries([s.record for s in sample], questions, key, key_files(args))
    blind, private = [], []
    for index, sampled in enumerate(sample, start=1):
        record = sampled.record
        question = _question(questions, record)
        review_id = f"R{index:03d}"
        entry = key[record.question_id]
        blind.append(
            {
                "review_id": review_id,
                "question_id": record.question_id,
                "question": question.question,
                "check": question.check,
                "answer_key": json.dumps(entry, ensure_ascii=False),
                "run_facts": "\n".join(run_facts(entry, record)),
                "note": Q12_REVIEW_NOTE if record.run_id in review_q12 else "",
                "answer": scrubber.for_resources(_run_resources(d, record)).scrub(
                    record.final_answer
                ),
                "human_score": "",
            }
        )
        private.append(
            {
                "review_id": review_id,
                "run_id": record.run_id,
                "arm": record.arm.value,
                "forced": str(sampled.forced).lower(),
            }
        )
    _write_csv(out, HUMAN_SAMPLE_COLUMNS, blind)
    _write_csv(out_key, HUMAN_KEY_COLUMNS, private)
    print(f"sampled {len(blind)} runs into {out}; the run key is in {out_key}")
    return EXIT_OK


def _forced_runs(key_path: Path) -> frozenset[str] | None:
    """The run ids a rule added to the human review sample, or None when the key
    file does not exist. The report then says so, since it cannot tell the forced
    runs apart."""
    if not key_path.exists():
        return None
    with key_path.open(encoding="utf-8", newline="") as handle:
        try:
            rows = [_ReviewKeyRow.model_validate(r) for r in csv.DictReader(handle)]
        except ValidationError as exc:
            raise ConfigError(f"{key_path} has a row the report cannot read") from exc
    return frozenset(r.run_id for r in rows if r.forced)


def _require_grades(
    path: Path, records: Sequence[RunRecord], grades: Mapping[str, object]
) -> None:
    """The grader scores every run, so a completed latest run with no grade row
    is a ConfigError, and a missing file is too. grade skips infra_error and
    context_too_long runs, so they need no row."""
    missing = sorted(
        r.run_id
        for r in latest_runs(records)
        if not (r.infra_error or r.context_too_long) and r.run_id not in grades
    )
    if missing:
        raise ConfigError(
            f"runs {missing} have no row in {path}; the grader scores every "
            "completed run, so run pharma-score grade first"
        )


# Files the removed checker and fact grader wrote. scores no longer reads them.
OLD_SCORE_FILES = ("checks.jsonl", "fact_grades.jsonl")


def cmd_scores(args: argparse.Namespace) -> int:
    """Every latest run's grader score, capped by its SQL. The key is read like
    grade reads it, so a run with no key entry stops scores before it writes."""
    d = args.results_dir
    old = [name for name in OLD_SCORE_FILES if (d / name).exists()]
    if old:
        print(f"note: scores ignores {', '.join(old)} in {d}", file=sys.stderr)
    questions = _questions(args.questions)
    records = _runs(d)
    key = _keys(args, records)
    _require_key_entries(records, questions, key, key_files(args))
    grades = read_jsonl(d / "grades.jsonl")
    _require_grades(d / "grades.jsonl", records, grades)
    inputs = ScoreInputs(
        caps={r.run_id: sql_cap(key[r.question_id], r) for r in records},
        grades=grades,
        audits=read_jsonl(d / "audit.jsonl"),
        human=_human_scores(args.human, args.human_key),
    )
    rows = write_scores(d / "scores.csv", records, inputs)
    print(f"wrote {len(rows)} rows to {d / 'scores.csv'}")
    return EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    d = args.results_dir
    if args.human_key is not None and not args.human_key.exists():
        raise ConfigError(f"{args.human_key} does not exist")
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
        forced=_forced_runs(args.human_key or d / HUMAN_SAMPLE_KEY),
    )
    out = args.out or d / "report.md"
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return EXIT_OK


def _original_key(args: argparse.Namespace) -> dict[str, Any]:
    key, _ = _key(args.key or args.original_dir / ORIGINAL_KEY)
    return key


def cmd_replay_checker(args: argparse.Namespace) -> int:
    qset = load_questions(args.questions[0])
    report = replay_checker(args.original_dir, qset, _original_key(args))
    print(report.format("checker replay"))
    return EXIT_OK


def cmd_replay_grader(args: argparse.Namespace) -> int:
    qset = load_questions(args.questions[0])
    out_path: Path = args.out

    def save(run: OriginalRun, result: GradeResult) -> None:
        with out_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(_grade_row(run.run_id, result)) + "\n")
        print(
            f"{run.question_id} {run.agent} {run.run_id}: {result.score:g}", flush=True
        )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    report = replay_grader(
        args.original_dir, qset, _original_key(args), _grader(args), on_grade=save
    )
    print(report.format("grader replay"))
    return EXIT_OK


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

    def grading(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
        p.add_argument("--grader-dir", type=Path, default=DEFAULT_GRADER_DIR)
        p.add_argument(
            "--grader-endpoint",
            help="the AI Gateway model name to grade with; default harness.yaml "
            "llm.endpoint",
        )

    p = sub.add_parser("check", help="deterministic checker over runs.jsonl")
    batch(p)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser(
        "grade", help="blind LLM grader over runs.jsonl; calls the AI Gateway"
    )
    batch(p)
    grading(p)
    p.add_argument(
        "--max-calls",
        type=int,
        help="required: the most grader calls this run may make. When more runs "
        "need a grade, it grades none and stops before the first call",
    )
    p.add_argument(
        "--run-id",
        action="append",
        help="grade only this completed run, repeatable. An unknown run id stops "
        "the run before any call",
    )
    p.set_defaults(func=cmd_grade)

    p = sub.add_parser("audit", help="governance audit over the run transcripts")
    batch(p, key=False)
    p.add_argument(
        "--query-history-csv",
        type=Path,
        help="exported system.query.history with statement_text, executed_by, "
        "start_time and execution_status columns",
    )
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser(
        "sample-human", help="draw the blind human-review sample, stratified by arm"
    )
    batch(p)
    p.add_argument("--seed", type=int, required=True)
    p.add_argument("--fraction", type=float, default=0.1)
    p.add_argument("--grader-dir", type=Path, default=DEFAULT_GRADER_DIR)
    p.set_defaults(func=cmd_sample_human)

    p = sub.add_parser("scores", help="merge everything into scores.csv")
    batch(p)
    p.add_argument(
        "--human",
        type=Path,
        help=f"CSV with run_id and human_score, or a filled-in {HUMAN_SAMPLE}",
    )
    p.add_argument(
        "--human-key",
        type=Path,
        help=f"review id to run id map; default {HUMAN_SAMPLE_KEY} next to --human",
    )
    p.set_defaults(func=cmd_scores)

    p = sub.add_parser("report", help="per-arm and per-category report")
    p.add_argument("--results-dir", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--title")
    p.add_argument("--n-boot", type=int, default=10_000)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument(
        "--human-key",
        type=Path,
        help=f"the key file that marks the forced runs; default {HUMAN_SAMPLE_KEY} "
        "in --results-dir",
    )
    p.set_defaults(func=cmd_report)

    for name, func, help_text in (
        (
            "replay-checker",
            cmd_replay_checker,
            "replay experiment 1 through the checker",
        ),
        ("replay-grader", cmd_replay_grader, "replay experiment 1 through the grader"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("--original-dir", type=Path, required=True)
        p.add_argument(
            "--key", type=Path, help="default: <original-dir>/" + str(ORIGINAL_KEY)
        )
        questions(p)
        if name == "replay-grader":
            grading(p)
            p.add_argument(
                "--out",
                type=Path,
                default=Path("eval/results/replay/grader_replay.jsonl"),
            )
        p.set_defaults(func=func)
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
