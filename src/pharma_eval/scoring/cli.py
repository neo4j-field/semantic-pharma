"""pharma-score: extract, audit, score and report a batch.

pharma-score extract --results-dir eval/results/B1 --schemas <folder> --max-calls 74
pharma-score audit --results-dir eval/results/B1 [--query-history-csv history.csv]
pharma-score scores --results-dir eval/results/B1 --schemas <folder>
pharma-score report --results-dir eval/results/B1
pharma-score holdout-audit --results-dir eval/results/B1

extract calls the AI Gateway once per run that needs it; nothing else calls a model.
The schemas folder holds one ``<qid>.yaml`` question file per question.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from pharma_eval.agent.config import ConfigError, HarnessConfig, load_harness_config
from pharma_eval.agent.llm import AnthropicMessagesClient, LLMError, LLMRequestError

# tests/conftest.py patches Gateway here to refuse live clients.
from pharma_eval.agent.llm import Gateway as Gateway
from pharma_eval.records import read_runs
from pharma_eval.scoring.auditor import (
    Auditor,
    HistoryStatement,
    QueryHistorySource,
    StaticQueryHistory,
    audit_transcript,
    load_transcript,
)
from pharma_eval.scoring.extract import ExtractionError, Extractor, Scrubber
from pharma_eval.scoring.holdout_audit import AuditInputs, holdout_audit
from pharma_eval.scoring.report import build_report
from pharma_eval.scoring.scores import (
    needs_extract,
    read_extracts,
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
    _run_resources,
    holdout_path,
    keys,
    runs,
    schemas,
)
from pharma_semantic.shared.cli_common import (
    DEFAULT_CONFIG,
    DEFAULT_GOLDEN,
    DEFAULT_QUESTIONS,
    EXIT_CONFIG,
    EXIT_FAILED,
    EXIT_INFRA,
    EXIT_OK,
    load_settings,
)
from pharma_settings import EnvFileError

SCRUB = Path("eval/grader/scrub.yaml")


def _messages_client(harness: HarnessConfig) -> AnthropicMessagesClient:
    return AnthropicMessagesClient.for_gateway(
        Gateway.from_env(harness),
        model=harness.llm.endpoint,
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
    )


def cmd_extract(args: argparse.Namespace) -> int:
    """One extraction for each latest run that needs one and has no extract.jsonl
    row. It stops before the first call when more runs need one than --max-calls
    allows. A run whose calls all fail gets no row, so a rerun picks it up."""
    d = args.results_dir
    records = runs(d)
    question_schemas = schemas(args.schemas, records)
    out_path = d / "extract.jsonl"
    done = read_jsonl(out_path)
    todo = [r for r in records if needs_extract(r) and r.run_id not in done]
    if len(todo) > args.max_calls:
        raise ConfigError(
            f"{len(todo)} runs to extract, more than --max-calls {args.max_calls}"
        )
    harness = load_harness_config(args.config_dir / "harness.yaml")
    llm = _messages_client(harness)
    scrubber = Scrubber.load(SCRUB)
    failed = 0
    with out_path.open("a", encoding="utf-8") as handle:
        for record in todo:
            run_scrubber = scrubber.for_resources(_run_resources(d, record))
            schema = question_schemas[record.question_id][0]
            try:
                extraction = Extractor(llm, run_scrubber).extract(
                    record.final_answer, schema
                )
            except ExtractionError as exc:
                failed += 1
                print(f"{record.run_id}: {exc}", file=sys.stderr)
                continue
            row = {
                "run_id": record.run_id,
                "values": extraction.values,
                "failed": list(extraction.failed),
                "calls": extraction.calls,
                "usage": asdict(extraction.usage),
                "model": harness.llm.endpoint,
            }
            handle.write(json.dumps(row, sort_keys=True, default=str) + "\n")
            handle.flush()
    print(f"extracted {len(todo) - failed} runs, {failed} failed, into {out_path}")
    return EXIT_INFRA if failed else EXIT_OK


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


def cmd_scores(args: argparse.Namespace) -> int:
    """Every latest run's scores, with no model call. A run whose question has no
    file, or that needs an extract.jsonl row and has none, stops it before it
    writes."""
    d = args.results_dir
    records = runs(d)
    question_schemas = schemas(args.schemas, records)
    rows = write_scores(
        d / "scores.csv",
        records,
        question_schemas,
        read_extracts(d / "extract.jsonl"),
        read_jsonl(d / "audit.jsonl"),
    )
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

    def schema_folder(p: argparse.ArgumentParser) -> None:
        p.add_argument("--results-dir", type=Path, required=True)
        p.add_argument(
            "--schemas",
            type=Path,
            required=True,
            help="folder with one <qid>.yaml question file per question",
        )

    p = sub.add_parser(
        "extract", help="blind extractor over the final answers; calls the AI Gateway"
    )
    schema_folder(p)
    p.add_argument(
        "--max-calls",
        type=int,
        required=True,
        help="the most runs this run may extract. When more runs need it, it "
        "extracts none and stops before the first call",
    )
    p.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    p.set_defaults(func=cmd_extract)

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
    schema_folder(p)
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
