"""pharma-score: check, grade, audit, score and report a batch.

pharma-score check --results-dir eval/results/B1
pharma-score grade --results-dir eval/results/B1          # calls the API
pharma-score audit --results-dir eval/results/B1 [--query-history-csv history.csv]
pharma-score scores --results-dir eval/results/B1 [--human human.csv]
pharma-score report --results-dir eval/results/B1
pharma-score replay-checker --original-dir <experiment-1-conversation>
pharma-score replay-grader --original-dir <experiment-1-conversation>  # calls the API
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError, load_harness_config
from pharma_eval.agent.llm import AnthropicMessagesClient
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
from pharma_eval.scoring.checker import CheckerError, CheckInput, check
from pharma_eval.scoring.grader import DEFAULT_GRADER_DIR, Grader, GradeResult
from pharma_eval.scoring.replay import (
    OriginalRun,
    load_answer_key,
    replay_checker,
    replay_grader,
)
from pharma_eval.scoring.report import build_report
from pharma_eval.scoring.scores import (
    ScoreInputs,
    latest_runs,
    read_human,
    read_jsonl,
    read_scores,
    write_jsonl,
    write_scores,
)

DEFAULT_QUESTIONS = Path("eval/questions/questions.yaml")
DEFAULT_KEY = Path("eval/golden/golden_answers.json")
DEFAULT_CONFIG = Path("eval/config")
ORIGINAL_KEY = Path("inputs/golden_answers.json")


def _questions(paths: Sequence[Path]) -> dict[str, Question]:
    out: dict[str, Question] = {}
    for path in paths:
        for question in load_questions(path).questions:
            out[question.id] = question
    return out


def _runs(results_dir: Path) -> list[RunRecord]:
    path = results_dir / "runs.jsonl"
    if not path.exists():
        raise ConfigError(f"{path} does not exist")
    return latest_runs(read_runs(path))


def _key(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"answer key {path} does not exist")
    return load_answer_key(path)


def cmd_check(args: argparse.Namespace) -> int:
    questions = _questions(args.questions)
    key = _key(args.key)
    rows = []
    for record in _runs(args.results_dir):
        question = questions[record.question_id]
        if record.infra_error or question.checker is None:
            continue
        try:
            result = check(
                question.checker,
                CheckInput(
                    record.final_answer,
                    key[record.question_id],
                    [s.sql for s in record.executed_sql],
                ),
            )
        except CheckerError as exc:
            print(f"{record.run_id}: checker error {exc}", file=sys.stderr)
            continue
        rows.append(
            {
                "run_id": record.run_id,
                "score": result.score,
                "verdict": result.verdict,
                "facts": [asdict(f) for f in result.facts],
            }
        )
    count = write_jsonl(args.results_dir / "checks.jsonl", rows)
    print(f"checked {count} runs into {args.results_dir / 'checks.jsonl'}")
    return 0


def _grader(args: argparse.Namespace) -> Grader:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    llm = AnthropicMessagesClient(
        model=args.grader_model or harness.model,
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
    )
    return Grader.from_dir(llm, args.grader_dir)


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
    questions = _questions(args.questions)
    key = _key(args.key)
    out_path = args.results_dir / "grades.jsonl"
    existing = read_jsonl(out_path)
    grader = _grader(args)
    rows = dict(existing)
    for record in _runs(args.results_dir):
        if record.infra_error or record.run_id in existing:
            continue
        question = questions[record.question_id]
        result = grader.grade(
            question.question,
            question.check,
            key[record.question_id],
            record.final_answer,
        )
        rows[record.run_id] = _grade_row(record.run_id, result)
        write_jsonl(out_path, rows.values())
        print(f"{record.run_id}: {result.verdict}", flush=True)
    print(f"{len(rows)} grades in {out_path}")
    return 0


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
    return 0


def cmd_scores(args: argparse.Namespace) -> int:
    d = args.results_dir
    inputs = ScoreInputs(
        checks=read_jsonl(d / "checks.jsonl"),
        grades=read_jsonl(d / "grades.jsonl"),
        audits=read_jsonl(d / "audit.jsonl"),
        human=read_human(args.human),
    )
    rows = write_scores(d / "scores.csv", read_runs(d / "runs.jsonl"), inputs)
    print(f"wrote {len(rows)} rows to {d / 'scores.csv'}")
    return 0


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
    )
    out = args.out or d / "report.md"
    out.write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    return 0


def _original_key(args: argparse.Namespace) -> dict[str, Any]:
    return _key(args.key or args.original_dir / ORIGINAL_KEY)


def cmd_replay_checker(args: argparse.Namespace) -> int:
    qset = load_questions(args.questions[0])
    report = replay_checker(args.original_dir, qset, _original_key(args))
    print(report.format("checker replay"))
    return 0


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
    return 0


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
            p.add_argument("--key", type=Path, default=DEFAULT_KEY)

    def grading(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
        p.add_argument("--grader-dir", type=Path, default=DEFAULT_GRADER_DIR)
        p.add_argument("--grader-model", help="default: the harness model")

    p = sub.add_parser("check", help="deterministic checker over runs.jsonl")
    batch(p)
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("grade", help="blind LLM grader over runs.jsonl; calls the API")
    batch(p)
    grading(p)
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

    p = sub.add_parser("scores", help="merge everything into scores.csv")
    batch(p, key=False)
    p.add_argument("--human", type=Path, help="CSV with run_id and human_score")
    p.set_defaults(func=cmd_scores)

    p = sub.add_parser("report", help="per-arm and per-category report")
    p.add_argument("--results-dir", type=Path, required=True)
    p.add_argument("--out", type=Path)
    p.add_argument("--title")
    p.add_argument("--n-boot", type=int, default=10_000)
    p.add_argument("--seed", type=int, default=0)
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
    args = build_parser().parse_args(argv)
    if getattr(args, "questions", None) is None and "questions" in vars(args):
        args.questions = [DEFAULT_QUESTIONS]
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
