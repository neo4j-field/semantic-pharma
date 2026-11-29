"""pharma-score: extract, audit, score and report a batch.

pharma-score extract --results-dir eval/results/B1 --schemas <folder> --max-calls 74
pharma-score extract ... --sample <plan> --config-dir eval/config/sonnet
pharma-score audit --results-dir eval/results/B1 [--query-history-csv history.csv]
pharma-score scores --results-dir eval/results/B1 --schemas <folder>
pharma-score report --results-dir eval/results/B1 --schemas <folder> --plan <plan>
pharma-score holdout-audit --results-dir eval/results/B1

extract calls the AI Gateway once per run that needs it; nothing else calls a model.
The schemas folder holds one ``<qid>.yaml`` question file per question.
report also reads docs/b2/design.md, docs/b2/c1-rescore.md and the parity files. It
exits 1 when a go rule fails, after it writes the whole report.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path

from pharma_eval.agent.config import ConfigError, HarnessConfig, load_harness_config
from pharma_eval.agent.llm import AnthropicMessagesClient, LLMError, LLMRequestError

# tests/conftest.py patches Gateway here to refuse live clients.
from pharma_eval.agent.llm import Gateway as Gateway
from pharma_eval.agent.plan import load_plan
from pharma_eval.scoring import auditor as audit
from pharma_eval.scoring import report, scores, scoring_files
from pharma_eval.scoring.extract import ExtractionError, Extractor, Scrubber
from pharma_eval.scoring.holdout_audit import AuditInputs, holdout_audit
from pharma_eval.scoring.scoring_files import DEFAULT_HOLDOUT_KEY as DEFAULT_HOLDOUT_KEY
from pharma_eval.scoring.scoring_files import (
    DEFAULT_HOLDOUT_QUESTIONS as DEFAULT_HOLDOUT_QUESTIONS,
)
from pharma_semantic.shared import cli_common as common
from pharma_settings import EnvFileError

SCRUB = Path("eval/grader/scrub.yaml")
DESIGN, C1 = Path("docs/b2/design.md"), Path("docs/b2/c1-rescore.md")
NOT_EXPRESSIBLE = Path("semantic/shared/parity/not_expressible.yaml")
PARITY = Path("tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml")


def _messages_client(harness: HarnessConfig) -> AnthropicMessagesClient:
    return AnthropicMessagesClient.for_gateway(
        Gateway.from_env(harness),
        model=harness.llm.endpoint,
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
    )


def cmd_extract(args: argparse.Namespace) -> int:
    """One extraction per latest run that needs one, or per run --sample draws, with no
    row in its file. Over --max-calls, it stops before any call. A run whose calls all
    fail gets no row."""
    d = args.results_dir
    records = scoring_files.runs(d)
    question_schemas = scoring_files.schemas(args.schemas, records)
    todo = [r for r in records if scores.needs_extract(r)]
    if sample := args.sample:
        todo = scores.sample_runs(load_plan(sample), todo)
    name = report.SAMPLE_FILE if sample else "extract.jsonl"
    done = scores.read_jsonl(out_path := d / name)
    todo = [r for r in todo if r.run_id not in done]
    if len(todo) > (cap := args.max_calls):
        raise ConfigError(f"{len(todo)} runs to extract, more than --max-calls {cap}")
    harness = load_harness_config(args.config_dir / "harness.yaml")
    llm, scrubber = _messages_client(harness), Scrubber.load(SCRUB)
    failed = 0
    with out_path.open("a", encoding="utf-8") as handle:
        for record in todo:
            scrub = scrubber.for_resources(scoring_files._run_resources(d, record))
            schema = question_schemas[record.question_id][0]
            try:
                extraction = Extractor(llm, scrub).extract(record.final_answer, schema)
            except ExtractionError as exc:
                failed += 1
                print(f"{record.run_id}: {exc}", file=sys.stderr)
                continue
            row = asdict(extraction) | {"run_id": record.run_id}
            row["model"] = harness.llm.endpoint
            handle.write(json.dumps(row, sort_keys=True, default=str) + "\n")
            handle.flush()
    print(f"extracted {len(todo) - failed} runs, {failed} failed, into {out_path}")
    return common.EXIT_INFRA if failed else common.EXIT_OK


def _history_csv(path: Path) -> audit.StaticQueryHistory:
    columns = ("statement_text", "executed_by", "start_time", "execution_status")
    with path.open(encoding="utf-8", newline="") as handle:
        rows = [[row[c] for c in columns] for row in csv.DictReader(handle)]
    return audit.StaticQueryHistory([audit.HistoryStatement(*row) for row in rows])


def cmd_audit(args: argparse.Namespace) -> int:
    history = None if (h := args.query_history_csv) is None else _history_csv(h)
    auditor, d = audit.Auditor(), args.results_dir
    rows = []
    for record in (r for r in scoring_files.runs(d) if not r.infra_error):
        transcript = audit.load_transcript(d / record.transcript_path)
        rows.append(audit.audit_transcript(transcript, auditor, history).to_dict())
    count = scores.write_jsonl(d / "audit.jsonl", rows)
    total = sum(r["violation_count"] for r in rows)
    print(f"audited {count} runs, {total} violations")
    return common.EXIT_OK


def cmd_scores(args: argparse.Namespace) -> int:
    """Every latest run's scores, with no model call. A run with no question file, or
    with no extract.jsonl row when it needs one, stops it before it writes."""
    d = args.results_dir
    records = scoring_files.runs(d)
    schemas = scoring_files.schemas(args.schemas, records)
    extracts = scores.read_extracts(d / "extract.jsonl")
    audits = scores.read_jsonl(d / "audit.jsonl")
    rows = scores.write_scores(d / "scores.csv", records, schemas, extracts, audits)
    print(f"wrote {len(rows)} rows to {d / 'scores.csv'}")
    return common.EXIT_OK


def cmd_report(args: argparse.Namespace) -> int:
    """Writes the whole report, the go rules last, then one stderr line per failed
    rule. Any failed rule exits EXIT_FAILED."""
    d = args.results_dir
    rows = scores.read_scores(d / "scores.csv")
    tags = report.question_tags(args.schemas, {row["question"] for row in rows})
    title = args.title or f"Eval report: {d.name}"
    t17, t19 = report.doc_table(C1, *report.T17), report.doc_table(DESIGN, report.T19)
    docs = t17, t19, report.table_24(NOT_EXPRESSIBLE, PARITY)
    harness = load_harness_config(common.DEFAULT_CONFIG / "harness.yaml")
    go, failed = report.go_rules(load_plan(args.plan), d, harness)
    tail = [*report.table_15(d, rows, tags), *go, ""]
    text = report.build_report(rows, tags, docs, title=title) + "\n".join(tail)
    (out := args.out or d / "report.md").write_text(text, encoding="utf-8")
    print(f"wrote {out}")
    sys.stderr.write("".join(f"{line}\n" for line in failed))
    return common.EXIT_FAILED if failed else common.EXIT_OK


def cmd_holdout_audit(args: argparse.Namespace) -> int:
    """Check the holdout runs of a batch. Writes nothing."""
    holdout = scoring_files.holdout_path(args)
    inputs = AuditInputs(
        args.results_dir, tuple(args.questions), args.key, holdout, args.before_report
    )
    audited = holdout_audit(inputs, lambda records: scoring_files.keys(args, records))
    print(audited.format())
    return common.EXIT_OK if audited.passed else common.EXIT_FAILED


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser("pharma-score", description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def batch(p: argparse.ArgumentParser, *, key: bool = True) -> None:
        p.add_argument("--results-dir", type=Path, required=True)
        many = f"question file, repeatable; default {common.DEFAULT_QUESTIONS}"
        p.add_argument("--questions", type=Path, action="append", help=many)
        if key:
            p.add_argument("--key", type=Path, default=common.DEFAULT_GOLDEN)
            hold = f"holdout answer key; default {DEFAULT_HOLDOUT_KEY} if it exists"
            p.add_argument("--holdout-key", type=Path, help=hold)

    def schema_folder(p: argparse.ArgumentParser) -> None:
        p.add_argument("--results-dir", type=Path, required=True)
        files = "folder with one <qid>.yaml question file per question"
        p.add_argument("--schemas", type=Path, required=True, help=files)

    what = "blind extractor over the final answers; calls the AI Gateway"
    p = sub.add_parser("extract", help=what)
    schema_folder(p)
    cap = "the most runs this run may extract. When more runs need it, it extracts "
    cap += "none and stops before the first call"
    p.add_argument("--max-calls", type=int, required=True, help=cap)
    p.add_argument("--config-dir", type=Path, default=common.DEFAULT_CONFIG)
    draw = f"plan file: extract {scores.SAMPLE} drawn runs per phase, section and arm "
    p.add_argument("--sample", type=Path, help=draw + f"into {report.SAMPLE_FILE}")
    p.set_defaults(func=cmd_extract)

    p = sub.add_parser("audit", help="governance audit over the run transcripts")
    batch(p, key=False)
    csv_help = "exported system.query.history with statement_text, executed_by, "
    csv_help += "start_time and execution_status columns"
    p.add_argument("--query-history-csv", type=Path, help=csv_help)
    p.set_defaults(func=cmd_audit)

    p = sub.add_parser("scores", help="merge everything into scores.csv")
    schema_folder(p)
    p.set_defaults(func=cmd_scores)

    p = sub.add_parser("report", help="B2 report tables from scores.csv and the tags")
    schema_folder(p)
    p.add_argument("--plan", type=Path, required=True, help="the plan the runs ran")
    p.add_argument("--out", type=Path)
    p.add_argument("--title")
    p.set_defaults(func=cmd_report)

    what = "check that holdout content stays out of the eval agents' inputs (system "
    what += "prompt, question, tool names) and out of scores.csv and report.md"
    p = sub.add_parser("holdout-audit", help=what)
    batch(p)
    late = "allow a missing report.md; an existing one is still scanned"
    p.add_argument("--before-report", action="store_true", help=late)
    p.set_defaults(func=cmd_holdout_audit)
    return parser


def main(argv: list[str] | None = None) -> int:
    common.load_settings("pharma-score")
    args = build_parser().parse_args(argv)
    if getattr(args, "questions", None) is None and "questions" in vars(args):
        args.questions = [common.DEFAULT_QUESTIONS]
        if DEFAULT_HOLDOUT_QUESTIONS.exists():
            args.questions.append(DEFAULT_HOLDOUT_QUESTIONS)
    try:
        return int(args.func(args))
    except (ConfigError, EnvFileError) as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return common.EXIT_CONFIG
    except LLMRequestError as exc:
        print(f"model request refused: {exc}", file=sys.stderr)
        return common.EXIT_CONFIG
    except LLMError as exc:
        # The gateway or the network failed after the client's own retries. A
        # restart picks up where this one stopped.
        print(f"model call failed with an infra error: {exc}", file=sys.stderr)
        return common.EXIT_INFRA


if __name__ == "__main__":
    sys.exit(main())
