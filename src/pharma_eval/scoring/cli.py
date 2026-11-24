"""pharma-score: check, grade, audit, score and report a batch.

pharma-score check --results-dir eval/results/B1 [--holdout-key holdout.json]
pharma-score grade --results-dir eval/results/B1          # calls the AI Gateway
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
from dataclasses import asdict, replace
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError, load_harness_config
from pharma_eval.agent.llm import (
    AnthropicMessagesClient,
    Gateway,
    LLMError,
    LLMRequestError,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import read_runs
from pharma_eval.scoring.auditor import (
    Auditor,
    HistoryStatement,
    QueryHistorySource,
    StaticQueryHistory,
    audit_transcript,
    load_transcript,
)
from pharma_eval.scoring.checker import CheckerError, CheckInput, check
from pharma_eval.scoring.grader import DEFAULT_GRADER_DIR, Grader, GradeResult, Scrubber
from pharma_eval.scoring.human_review import HUMAN_SAMPLE as HUMAN_SAMPLE
from pharma_eval.scoring.human_review import (
    HUMAN_SAMPLE_COLUMNS as HUMAN_SAMPLE_COLUMNS,
)
from pharma_eval.scoring.human_review import HUMAN_SAMPLE_KEY as HUMAN_SAMPLE_KEY
from pharma_eval.scoring.human_review import _human_scores, _write_csv
from pharma_eval.scoring.human_review import sample_human as sample_human
from pharma_eval.scoring.replay import OriginalRun, replay_checker, replay_grader
from pharma_eval.scoring.report import build_report
from pharma_eval.scoring.scores import (
    ScoreInputs,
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
)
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
from pharma_settings.resources import DEFAULT_NAMES

ORIGINAL_KEY = Path("inputs/golden_answers.json")


def cmd_check(args: argparse.Namespace) -> int:
    questions = _questions(args.questions)
    records = _runs(args.results_dir)
    key = _keys(args, records)
    rows = []
    for record in records:
        question = questions[record.question_id]
        if record.infra_error or record.context_too_long or question.checker is None:
            continue
        entry = _key_entry(key, record, "no checker score, so it scores by grader")
        if entry is None:
            continue
        try:
            result = check(
                question.checker,
                CheckInput(
                    record.final_answer,
                    entry,
                    [s.sql for s in record.executed_sql if s.agent_written],
                    _run_resources(args.results_dir, record),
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
    return EXIT_OK


def _grader(args: argparse.Namespace) -> Grader:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    llm = AnthropicMessagesClient.for_gateway(
        Gateway.from_env(harness),
        model=args.grader_endpoint or harness.llm.endpoint,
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
    records = _runs(args.results_dir)
    key = _keys(args, records)
    out_path = args.results_dir / "grades.jsonl"
    existing = read_jsonl(out_path)
    grader = _grader(args)
    rows = dict(existing)
    for record in records:
        if record.infra_error or record.context_too_long or record.run_id in existing:
            continue
        question = questions[record.question_id]
        entry = _key_entry(key, record, "the grader sees a null key")
        resources = _run_resources(args.results_dir, record)
        active_grader = grader
        if resources.semantic_catalog != DEFAULT_NAMES.semantic_catalog:
            active_grader = replace(
                grader, scrubber=grader.scrubber.for_resources(resources)
            )
        result = active_grader.grade(
            question.question, question.check, entry, record.final_answer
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
    sample = sample_human(records, seed=args.seed, fraction=args.fraction)
    blind, private = [], []
    for index, record in enumerate(sample, start=1):
        if record.question_id not in questions:
            raise ConfigError(f"question {record.question_id} is in no question file")
        question = questions[record.question_id]
        review_id = f"R{index:03d}"
        entry = _key_entry(key, record, "the reviewer sees a null key")
        blind.append(
            {
                "review_id": review_id,
                "question_id": record.question_id,
                "question": question.question,
                "check": question.check,
                "answer_key": json.dumps(entry, ensure_ascii=False),
                "answer": scrubber.for_resources(_run_resources(d, record)).scrub(
                    record.final_answer
                ),
                "human_score": "",
            }
        )
        private.append(
            {"review_id": review_id, "run_id": record.run_id, "arm": record.arm.value}
        )
    _write_csv(out, HUMAN_SAMPLE_COLUMNS, blind)
    _write_csv(out_key, ("review_id", "run_id", "arm"), private)
    print(f"sampled {len(blind)} runs into {out}; the run key is in {out_key}")
    return EXIT_OK


def cmd_scores(args: argparse.Namespace) -> int:
    d = args.results_dir
    inputs = ScoreInputs(
        checks=read_jsonl(d / "checks.jsonl"),
        grades=read_jsonl(d / "grades.jsonl"),
        audits=read_jsonl(d / "audit.jsonl"),
        human=_human_scores(args.human, args.human_key),
    )
    rows = write_scores(d / "scores.csv", read_runs(d / "runs.jsonl"), inputs)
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
    batch(p, key=False)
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
