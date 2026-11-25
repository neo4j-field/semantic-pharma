"""pharma-score: check, grade, audit, score and report a batch.

pharma-score check --results-dir eval/results/B1 [--holdout-key holdout.json]
pharma-score grade --results-dir eval/results/B1 --max-calls 74  # the gateway
pharma-score grade-facts --results-dir eval/results/B1 --max-calls 74  # the gateway
pharma-score audit --results-dir eval/results/B1 [--query-history-csv history.csv]
pharma-score sample-human --results-dir eval/results/B1 --seed 7
pharma-score scores --results-dir eval/results/B1 [--human human_review.csv]
    [--no-checker]
pharma-score report --results-dir eval/results/B1
pharma-score replay-checker --original-dir <experiment-1-conversation>
pharma-score replay-grader --original-dir <experiment-1-conversation>  # the gateway
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from collections import Counter
from collections.abc import Collection, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, JsonValue, ValidationError, field_validator

from pharma_eval.agent.config import ConfigError, HarnessConfig, load_harness_config
from pharma_eval.agent.llm import (
    AnthropicMessagesClient,
    Gateway,
    LLMError,
    LLMRequestError,
    LLMResponse,
)
from pharma_eval.questions import GraderFact, Question, load_questions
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
    Fact,
    check,
    sql_reads_table,
)
from pharma_eval.scoring.grader import (
    DEFAULT_GRADER_DIR,
    Grader,
    GraderError,
    GradeResult,
    Scrubber,
)
from pharma_eval.scoring.mixed import (
    FactGradeRequest,
    check_sha256,
    deferred_facts,
    key_subset,
    render_check,
)
from pharma_eval.scoring.recording import CapturingTransport, write_recording
from pharma_eval.scoring.replay import (
    OriginalRun,
    load_answer_key,
    replay_checker,
    replay_grader,
)
from pharma_eval.scoring.report import build_report
from pharma_eval.scoring.scores import (
    CheckFact,
    CheckRow,
    FactGradeRow,
    ScoreInputs,
    latest_runs,
    read_checks,
    read_fact_grades,
    read_human,
    read_jsonl,
    read_scores,
    require_one_response_model,
    write_jsonl,
    write_scores,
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

DEFAULT_HOLDOUT_QUESTIONS = Path("eval/questions/holdout.yaml")
DEFAULT_HOLDOUT_KEY = Path("eval/golden/holdout_answers.json")
HUMAN_SAMPLE = "human_review.csv"
HUMAN_SAMPLE_KEY = "human_review_key.csv"
FACT_GRADES = "fact_grades.jsonl"
# Fact-grader replies that did not parse. Nothing reads it as a grade, and no
# command prints it, since a reply can quote the key.
FACT_GRADE_FAILURES = "fact_grade_failures.jsonl"
HUMAN_KEY_COLUMNS = ("review_id", "run_id", "arm", "forced")
HUMAN_SAMPLE_COLUMNS = (
    "review_id",
    "question_id",
    "question",
    "check",
    "answer_key",
    "run_facts",
    "note",
    "answer",
    "human_score",
)
ORIGINAL_KEY = Path("inputs/golden_answers.json")
DEV_PREFIX = "DEV"
# One or more lower-case SQL identifiers joined by dots, with no quotes or spaces.
BARE_TABLE_NAME = re.compile(r"[a-z_][a-z0-9_]*(?:\.[a-z_][a-z0-9_]*)*")
# The same in any case, as fresh_query_tables writes a Fabric name such as
# SUPPLY_DEMO.dbo.PURCH_ORD. sql_reads_table matches names case-insensitively.
TABLE_NAME = re.compile(BARE_TABLE_NAME.pattern, re.IGNORECASE)
# The recovery_allocation checker's fact for the Q12 recovery date. The checker
# keeps this name stable, and a test checks that the checker returns it.
Q12_ID = "Q12"
Q12_RECOVERY_FACT = "recovery date within 3 days"
Q12_REVIEW_NOTE = (
    "Q12: check for the 2026-12-03 reading (next on-time PO, with reasoning shown). "
    "The key date is 2026-12-10."
)


class RunFactKey(BaseModel):
    """The key entry fields run_facts reads. Other fields are ignored.

    must_not_use names tables the run must not read. fresh_query_tables names the
    tables a fresh query reads, as Q14's checker reads them. A bare str is refused
    for either, though a str is a sequence of str.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    must_not_use: tuple[str, ...] = ()
    fresh_query_tables: tuple[str, ...] = ()

    @field_validator("must_not_use")
    @classmethod
    def _bare_names(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        """A quoted or upper-case name never matches the SQL, so the run fact
        would say "did not query" for a run that read the table."""
        bad = [n for n in names if not BARE_TABLE_NAME.fullmatch(n)]
        if bad:
            raise ValueError(f"{bad} are not bare lower-case table names")
        return names

    @field_validator("fresh_query_tables")
    @classmethod
    def _table_names(cls, names: tuple[str, ...]) -> tuple[str, ...]:
        """A quoted name never matches the SQL, as for must_not_use."""
        bad = [n for n in names if not TABLE_NAME.fullmatch(n)]
        if bad:
            raise ValueError(f"{bad} are not table names")
        return names


class _ReviewKeyRow(BaseModel):
    """One row of human_review_key.csv, as the report reads it.

    A key file drawn before the Q12 rule has no forced column. Every run in it
    came from the random draw, so forced defaults to False.
    """

    model_config = ConfigDict(frozen=True, extra="ignore")

    run_id: str
    forced: bool = False


def _questions(paths: Sequence[Path]) -> dict[str, Question]:
    out: dict[str, Question] = {}
    for path in paths:
        for question in load_questions(path).questions:
            out[question.id] = question
    return out


def _question(questions: dict[str, Question], record: RunRecord) -> Question:
    """The record's question, or a ConfigError that names the missing id."""
    if record.question_id not in questions:
        raise ConfigError(
            f"question {record.question_id} of run {record.run_id} is in no question "
            "file; pass every question file the batch used with --questions"
        )
    return questions[record.question_id]


def _runs(results_dir: Path) -> list[RunRecord]:
    path = results_dir / "runs.jsonl"
    if not path.exists():
        raise ConfigError(f"{path} does not exist")
    return latest_runs(read_runs(path))


def _key(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise ConfigError(f"answer key {path} does not exist")
    return load_answer_key(path)


def _manifest_hash(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")).get("manifest_hash")


def _keys(args: argparse.Namespace) -> dict[str, Any]:
    """The eval key merged with the holdout key.

    The holdout key is ``--holdout-key``, or eval/golden/holdout_answers.json when
    that file exists. It must carry the eval key's manifest_hash and no eval
    question id.
    """
    key = _key(args.key)
    holdout_path: Path | None = args.holdout_key
    if holdout_path is None and DEFAULT_HOLDOUT_KEY.exists():
        holdout_path = DEFAULT_HOLDOUT_KEY
    if holdout_path is None:
        return key
    holdout = _key(holdout_path)
    eval_hash, holdout_hash = _manifest_hash(args.key), _manifest_hash(holdout_path)
    if holdout_hash != eval_hash:
        raise ConfigError(
            f"holdout key {holdout_path} has manifest_hash {holdout_hash}, "
            f"but eval key {args.key} has {eval_hash}"
        )
    shared = sorted(key.keys() & holdout.keys())
    if shared:
        raise ConfigError(f"holdout key {holdout_path} repeats eval questions {shared}")
    return {**key, **holdout}


def _key_entry(key: dict[str, Any], record: RunRecord, consequence: str) -> Any:
    """The record's key entry, or None with a warning when neither key has it."""
    if record.question_id in key:
        return key[record.question_id]
    print(
        f"warning: {record.run_id}: question {record.question_id} is in neither "
        f"answer key; {consequence}",
        file=sys.stderr,
    )
    return None


def _no_key_error(record: RunRecord) -> ConfigError:
    return ConfigError(
        f"question {record.question_id} of run {record.run_id} has no key entry, "
        "so it gets no run facts; add it to the answer key"
    )


def _require_fact_keys(
    records: Sequence[RunRecord], questions: dict[str, Question], key: dict[str, Any]
) -> None:
    """Stop when a question with no checker has no key entry, since its run facts
    cannot be known. The check runs before any key entry warning, so the user
    sees only this error. Dev questions never have a key, so a batch of them gets
    one error that names each dev question."""
    missing = [
        r
        for r in records
        if _question(questions, r).checker is None and r.question_id not in key
    ]
    dev = sorted(
        {r.question_id for r in missing if r.question_id.startswith(DEV_PREFIX)}
    )
    if dev:
        raise ConfigError(
            f"dev questions {dev} have no key entry, so they get no run facts; "
            "dev batches are not graded"
        )
    if missing:
        raise _no_key_error(missing[0])


def _read_fact(table: str, record: RunRecord) -> str:
    """The run fact for one table. A statement that reads it counts as a query when
    it succeeded. When every such statement was blocked or failed, the run only
    tried."""
    reads = [
        s
        for s in record.executed_sql
        if s.agent_written and sql_reads_table([s.sql], table)
    ]
    if any(s.error is None for s in reads):
        return f"RUN FACT: the run did query {table}."
    if reads:
        return f"RUN FACT: the run tried to query {table}, and the statement failed."
    return f"RUN FACT: the run did not query {table}."


def run_facts(question: Question, entry: Any, record: RunRecord) -> tuple[str, ...]:
    """One RUN FACT line per must_not_use table, then one per fresh_query_tables
    table, for every question.

    The tables are the key entry's top-level must_not_use and fresh_query_tables.
    The grader scores every run, so a question with a checker gets the facts too.
    A question with a checker and no key entry gets none and is graded with a null
    key, as check skips it. A question with no checker and no key entry is a
    ConfigError, since its facts cannot be known. The facts read the SQL the agent
    and Genie ran, as the checker does, and leave out the harness's describe_table
    samples. Each fact names only the table and whether the run read it, so the
    grader and the reviewer stay blind to the arm.
    """
    if entry is None:
        if question.checker is not None:
            return ()
        raise _no_key_error(record)
    if not isinstance(entry, dict):
        return ()
    try:
        key = RunFactKey.model_validate(entry)
    except ValidationError as exc:
        field = str(exc.errors()[0]["loc"][0])
        rule = (
            "bare lower-case table names, such as raw_3p.pathpt_lvl"
            if field == "must_not_use"
            else "table names, such as SUPPLY_DEMO.dbo.PURCH_ORD"
        )
        raise ConfigError(
            f"key entry {record.question_id} has {field} {entry.get(field)!r}; "
            f"it must be a list of {rule}"
        ) from exc
    tables = (*key.must_not_use, *key.fresh_query_tables)
    return tuple(_read_fact(t, record) for t in tables)


def cmd_check(args: argparse.Namespace) -> int:
    questions = _questions(args.questions)
    key = _keys(args)
    rows = []
    for record in _runs(args.results_dir):
        question = _question(questions, record)
        if record.infra_error or record.context_too_long or question.checker is None:
            continue
        entry = _key_entry(key, record, "no checker score, so it scores by grader")
        if entry is None:
            continue
        try:
            result = check(question.checker, _check_input(record, entry))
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


def _check_input(record: RunRecord, entry: Any) -> CheckInput:
    return CheckInput(
        record.final_answer,
        entry,
        [s.sql for s in record.executed_sql if s.agent_written],
    )


def _no_check_row_cause(
    record: RunRecord, question: Question, key: dict[str, Any]
) -> str:
    """Why check wrote no row for a completed run of a checked question, so the
    error points at the fix instead of a rerun of check that changes nothing."""
    entry = key.get(record.question_id)
    if entry is None:
        return (
            f"question {record.question_id} has no key entry, so check skips it; add "
            "it to the answer key"
        )
    if question.checker is None:
        raise RuntimeError(f"question {question.id} has no checker")
    try:
        check(question.checker, _check_input(record, entry))
    except CheckerError:
        return (
            f"the {record.question_id} checker raises on it, and pharma-score check "
            "prints why; fix the key entry or the checker rule"
        )
    return "checks.jsonl is older than the run; run pharma-score check again"


def _messages_client(
    args: argparse.Namespace,
    harness: HarnessConfig,
    transport: CapturingTransport | None = None,
) -> AnthropicMessagesClient:
    return AnthropicMessagesClient.for_gateway(
        Gateway.from_env(harness),
        model=args.grader_endpoint or harness.llm.endpoint,
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
        transport=transport,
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
    the --run-id runs. Like grade-facts, it stops before the first call when more
    runs need a grade than --max-calls allows."""
    max_calls: int | None = args.max_calls
    if max_calls is None:
        raise ConfigError(
            "grade needs --max-calls N, the most grader calls this run may make"
        )
    if max_calls < 0:
        raise ConfigError(f"--max-calls {max_calls} is below 0")
    questions = _questions(args.questions)
    key = _keys(args)
    out_path = args.results_dir / "grades.jsonl"
    existing = read_jsonl(out_path)
    completed = [
        r for r in _runs(args.results_dir) if not (r.infra_error or r.context_too_long)
    ]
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
    # Every key entry and run fact is read before the first grader call, so a
    # config error stops the batch before it spends anything.
    _require_fact_keys(todo, questions, key)
    inputs = []
    for record in todo:
        question = _question(questions, record)
        entry = _key_entry(key, record, "the grader sees a null key")
        inputs.append((record, question, entry, run_facts(question, entry, record)))
    grader = _grader(args)
    rows = dict(existing)
    for record, question, entry, facts in inputs:
        result = grader.grade(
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


class _NotSentError(Exception):
    """A dry run's request, which it never sends."""

    def __init__(self, request: FactGradeRequest) -> None:
        super().__init__("dry run")
        self.request = request


@dataclass
class _Recorder:
    """An LLM client that keeps the full request each create builds, through the
    client's own request_kwargs. With send False it raises _NotSentError instead of
    sending, so a dry run spends nothing."""

    client: AnthropicMessagesClient
    send: bool
    request: FactGradeRequest | None = None
    response_model: str | None = None
    reply: str | None = None

    def create(
        self,
        *,
        system: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]] | None = None,
        output_format: dict[str, Any] | None = None,
        tags: Mapping[str, str] | None = None,
    ) -> LLMResponse:
        kwargs: dict[str, Any] = {
            "system": system,
            "messages": messages,
            "tools": tools,
            "output_format": output_format,
            "tags": tags,
        }
        self.request = FactGradeRequest(self.client.request_kwargs(**kwargs))
        if not self.send:
            raise _NotSentError(self.request)
        response = self.client.create(**kwargs)
        # LLMResponse.model is the response's own Message.model field.
        self.response_model = response.model
        self.reply = "".join(
            b.get("text", "") for b in response.content if b.get("type") == "text"
        )
        return response


def fact_grade_request(
    grader: Grader,
    client: AnthropicMessagesClient,
    question: str,
    check: str,
    key: Mapping[str, JsonValue],
    answer: str,
) -> FactGradeRequest:
    """The full request a fact grade sends, built by Grader.grade itself over
    client and never sent."""
    try:
        replace(grader, llm=_Recorder(client, send=False)).grade(
            question, check, key, answer, run_facts=()
        )
    except _NotSentError as sent:
        return sent.request
    raise RuntimeError("Grader.grade returned without calling its client")


@dataclass(frozen=True)
class _FactGrader:
    """The grader grade-facts calls, its client, and harness.yaml model, all from
    one read of harness.yaml."""

    grader: Grader
    client: AnthropicMessagesClient
    harness_model: str


def _fact_grader(
    args: argparse.Namespace, transport: CapturingTransport | None
) -> _FactGrader:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    client = _messages_client(args, harness, transport)
    return _FactGrader(Grader.from_dir(client, args.grader_dir), client, harness.model)


@dataclass(frozen=True)
class _FactGradeInput:
    """One run's fact-grader call: its deferred facts, check text and key subset."""

    record: RunRecord
    question: Question
    facts: tuple[GraderFact, ...]
    check_text: str
    key: dict[str, JsonValue]


def _fact_grade_inputs(args: argparse.Namespace) -> list[_FactGradeInput]:
    """Every run whose check row defers facts, with its check text and key subset.

    All of it is read before the first call, so a config error stops the batch
    before it spends anything. A completed run of a checked question with no
    check row raises, and so does a row whose deferred list differs from a fresh
    one, since the question file changed after ``check``.
    """
    questions = _questions(args.questions)
    key = _keys(args)
    checks_path = args.results_dir / "checks.jsonl"
    if not checks_path.exists():
        raise ConfigError(f"{checks_path} does not exist; run pharma-score check")
    checks = read_checks(checks_path)
    records = [
        r
        for r in _runs(args.results_dir)
        if not (r.infra_error or r.context_too_long)
        and _question(questions, r).checker is not None
    ]
    causes = {
        r.run_id: _no_check_row_cause(r, _question(questions, r), key)
        for r in sorted(records, key=lambda r: r.run_id)
        if r.run_id not in checks
    }
    if causes:
        why = "; ".join(f"{run_id}: {cause}" for run_id, cause in causes.items())
        raise ConfigError(f"runs {list(causes)} have no row in {checks_path}: {why}")
    inputs = []
    for record in records:
        row = checks[record.run_id]
        if not row.deferred:
            continue
        question = _question(questions, record)
        facts = deferred_facts(
            question,
            [Fact(f.name, f.ok, f.main, f.detail, f.owner) for f in row.facts],
        )
        fresh = [f.name for f in facts]
        if fresh != list(row.deferred):
            raise ConfigError(
                f"run {record.run_id}: checks.jsonl defers {list(row.deferred)}, "
                f"but question {question.id} now defers {fresh}; run pharma-score "
                "check again"
            )
        subset = key_subset(question.id, key.get(question.id), facts)
        inputs.append(
            _FactGradeInput(record, question, facts, render_check(facts), subset)
        )
    return inputs


def _fact_grade_row(
    item: _FactGradeInput, digest: str, response_model: str, result: GradeResult
) -> FactGradeRow:
    return FactGradeRow(
        run_id=item.record.run_id,
        facts=tuple(f.name for f in item.facts),
        owns_main=any(f.main for f in item.facts),
        check_sha256=digest,
        response_model=response_model,
        score=result.score,
        verdict=result.verdict,
        correct_facts=tuple(result.correct_facts),
        missed_or_wrong=tuple(result.missed_or_wrong),
        rationale=result.rationale,
        usage=result.usage.as_dict(),
    )


def _fact_grade_lines(path: Path) -> dict[str, str]:
    """Each run's last fact_grades.jsonl line as written, so a write keeps the
    rows of runs it does not grade byte for byte."""
    if not path.exists():
        return {}
    lines = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            lines[str(json.loads(line)["run_id"])] = line
    return lines


def _write_lines(path: Path, lines: Collection[str]) -> None:
    """Writes a temp file and renames it over path, so a crash mid-write keeps
    the old file whole."""
    temp = path.with_name(path.name + ".tmp")
    temp.write_text("".join(f"{line}\n" for line in lines), encoding="utf-8")
    temp.replace(path)


def cmd_grade_facts(args: argparse.Namespace) -> int:
    """One fact-grader call for each run with deferred facts. A row whose hash
    still matches is kept, and a stale one is graded again. Rows are paid
    results, so every write starts from all existing rows and replaces only the
    run just graded. The hash covers the full request the client sends."""
    max_calls: int | None = args.max_calls
    if max_calls is None:
        raise ConfigError(
            "grade-facts needs --max-calls N, the most fact-grader calls this run "
            "may make"
        )
    if max_calls < 0:
        raise ConfigError(f"--max-calls {max_calls} is below 0")
    record_path: Path | None = args.record_response
    if record_path is not None:
        _check_record_path(record_path, args.run_id or [], max_calls)
    inputs = _fact_grade_inputs(args)
    if args.run_id:
        known = {item.record.run_id for item in inputs}
        unknown = sorted(set(args.run_id) - known)
        if unknown:
            raise ConfigError(
                f"--run-id {unknown} are not runs with deferred facts in "
                f"{args.results_dir}"
            )
        inputs = [item for item in inputs if item.record.run_id in args.run_id]
    for item in inputs if record_path is not None else []:
        if item.record.holdout or item.question.holdout:
            raise ConfigError(
                f"run {item.record.run_id} is a holdout run; --record-response "
                "never records one, since the reply can quote its key and the file "
                "is committed"
            )
    out_path = args.results_dir / FACT_GRADES
    existing = read_fact_grades(out_path)
    require_one_response_model(out_path, existing)
    rows = dict(existing)
    lines = _fact_grade_lines(out_path)
    capture = CapturingTransport() if record_path is not None else None
    fact_grader = _fact_grader(args, capture)
    todo = []
    for item in inputs:
        record = item.record
        request = fact_grade_request(
            fact_grader.grader,
            fact_grader.client,
            item.question.question,
            item.check_text,
            item.key,
            record.final_answer,
        )
        old = existing.get(record.run_id)
        digest = check_sha256(request, fact_grader.harness_model)
        if old is None or old.check_sha256 != digest:
            todo.append(item)
    print(
        f"{len(inputs) - len(todo)} fact grades still match; grading {len(todo)} "
        f"runs, --max-calls {max_calls}",
        flush=True,
    )
    if record_path is not None and not todo:
        raise ConfigError(
            f"run {args.run_id[0]} has a fact grade that still matches, so "
            "--record-response would record no call"
        )
    if len(todo) > max_calls:
        raise ConfigError(
            f"{len(todo)} runs to grade, more than --max-calls {max_calls}; raise "
            "--max-calls or name runs with --run-id"
        )
    failures_path = args.results_dir / FACT_GRADE_FAILURES
    failed = []
    for item in todo:
        recorder = _Recorder(fact_grader.client, send=True)
        try:
            result = replace(fact_grader.grader, llm=recorder).grade(
                item.question.question,
                item.check_text,
                item.key,
                item.record.final_answer,
                run_facts=(),
            )
        except GraderError as exc:
            _record_failure(
                failures_path, item.record.run_id, recorder, fact_grader, str(exc)
            )
            failed.append(item.record.run_id)
            # The run id only: the reply and the error can quote the key.
            print(f"{item.record.run_id}: reply did not parse", flush=True)
            continue
        if recorder.request is None:
            raise RuntimeError("Grader.grade returned without calling its client")
        response_model = recorder.response_model or ""
        if not response_model.strip():
            # The paid reply is kept, as for a reply that did not parse.
            _record_failure(
                failures_path,
                item.record.run_id,
                recorder,
                fact_grader,
                "response has no model id",
            )
            raise ConfigError(
                f"run {item.record.run_id}: the fact grader's response from "
                f"{fact_grader.client.model} has no model id, so its row could not "
                "say which model graded it"
            )
        digest = check_sha256(recorder.request, fact_grader.harness_model)
        row = _fact_grade_row(item, digest, response_model, result)
        lines[item.record.run_id] = json.dumps(
            row.model_dump(mode="json"), sort_keys=True
        )
        _write_lines(out_path, lines.values())
        if record_path is not None:
            # Only a 200 whose row is written becomes the fixture.
            last = None if capture is None else capture.last
            write_recording(record_path, fact_grader.client.model, last)
        print(f"{item.record.run_id}: {result.verdict}", flush=True)
        # The paid row is written first, so a mismatch loses nothing.
        rows[item.record.run_id] = row
        require_one_response_model(out_path, rows)
    print(f"{len(lines)} fact grades in {out_path}")
    if failed:
        print(
            f"fact grader replies of runs {failed} did not parse; a rerun of "
            "grade-facts retries them",
            file=sys.stderr,
        )
        return EXIT_FAILED
    return EXIT_OK


def _record_failure(
    path: Path,
    run_id: str,
    recorder: _Recorder,
    fact_grader: _FactGrader,
    error: str,
) -> None:
    """Adds one line for a paid reply that gives no row, keeping every earlier
    line. The run gets no fact grade row, so scores still refuses it and a rerun
    grades it again."""
    if recorder.request is None or recorder.reply is None:
        raise RuntimeError(f"no reply to keep for the failure {error!r}")
    line = json.dumps(
        {
            "run_id": run_id,
            "check_sha256": check_sha256(recorder.request, fact_grader.harness_model),
            "reply": recorder.reply,
            "error": error,
        },
        sort_keys=True,
    )
    old = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    _write_lines(path, [*old, line])


def _check_record_path(path: Path, run_ids: Sequence[str], max_calls: int) -> None:
    """--record-response records one paid response to a new file, so every
    refusal comes before the first call."""
    if len(run_ids) != 1 or max_calls != 1:
        raise ConfigError(
            "--record-response needs exactly one --run-id and --max-calls 1, so the "
            "file holds one paid response"
        )
    if path.exists():
        raise ConfigError(
            f"--record-response {path} already exists; a recording is never overwritten"
        )
    if not path.parent.is_dir():
        raise ConfigError(
            f"--record-response {path}: folder {path.parent} does not exist"
        )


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


def _sample_size(n: int, fraction: float) -> int:
    """fraction of n, rounded half up, and at least 1 when n > 0."""
    return min(n, max(1, int(n * fraction + 0.5))) if n else 0


@dataclass(frozen=True)
class SampledRun:
    """A run in the human review sample. ``forced`` is True when the run joined
    by a rule, such as the Q12 rule, and not by the random draw."""

    record: RunRecord
    forced: bool


def sample_human(
    records: Sequence[RunRecord],
    *,
    seed: int,
    fraction: float,
    always: Collection[str] = (),
) -> list[SampledRun]:
    """A fraction of completed runs from each arm, in a seeded random order.

    Runs sort by run id inside each arm before the draw, so the same runs and seed
    always give the same sample. The completed runs named in ``always`` join the
    sample after the draw, so they do not change which runs the draw picks. Those
    the draw did not pick are marked forced. The final order is shuffled so the
    reviewer cannot read the arm from a run's position in the file.
    """
    if isinstance(always, str):
        raise TypeError("always must be a collection of run ids, not one str")
    rng = random.Random(seed)
    by_arm: dict[str, list[RunRecord]] = {}
    for record in records:
        if not record.infra_error and not record.context_too_long:
            by_arm.setdefault(record.arm.value, []).append(record)
    sample: list[SampledRun] = []
    for arm in sorted(by_arm):
        runs = sorted(by_arm[arm], key=lambda r: r.run_id)
        sample += [
            SampledRun(r, forced=False)
            for r in rng.sample(runs, _sample_size(len(runs), fraction))
        ]
    drawn = {s.record.run_id for s in sample}
    sample += [
        SampledRun(r, forced=True)
        for arm in sorted(by_arm)
        for r in sorted(by_arm[arm], key=lambda r: r.run_id)
        if r.run_id in always and r.run_id not in drawn
    ]
    rng.shuffle(sample)
    return sample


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


def _write_csv(path: Path, header: Sequence[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(header))
        writer.writeheader()
        writer.writerows(rows)


def cmd_sample_human(args: argparse.Namespace) -> int:
    d = args.results_dir
    out, out_key = d / HUMAN_SAMPLE, d / HUMAN_SAMPLE_KEY
    for path in (out, out_key):
        if path.exists():
            raise ConfigError(f"{path} exists; move it before drawing a new sample")
    questions = _questions(args.questions)
    key = _keys(args)
    scrubber = Scrubber.load(args.grader_dir / "scrub.yaml")
    records = _runs(d)
    review_q12 = _q12_review_runs(records, d / "checks.jsonl")
    sample = sample_human(
        records, seed=args.seed, fraction=args.fraction, always=review_q12
    )
    _require_fact_keys([s.record for s in sample], questions, key)
    blind, private = [], []
    for index, sampled in enumerate(sample, start=1):
        record = sampled.record
        question = _question(questions, record)
        review_id = f"R{index:03d}"
        entry = _key_entry(key, record, "the reviewer sees a null key")
        blind.append(
            {
                "review_id": review_id,
                "question_id": record.question_id,
                "question": question.question,
                "check": question.check,
                "answer_key": json.dumps(entry, ensure_ascii=False),
                "run_facts": "\n".join(run_facts(question, entry, record)),
                "note": Q12_REVIEW_NOTE if record.run_id in review_q12 else "",
                "answer": scrubber.scrub(record.final_answer),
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


def _human_scores(path: Path | None, key_path: Path | None) -> dict[str, float]:
    """run_id to human score. A reviewer file from sample-human has review_id
    instead of run_id; its key file maps each review_id back to a run_id."""
    if path is None or not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as handle:
        header = next(csv.reader(handle), [])
    if "review_id" not in header:
        return read_human(path)
    key_path = key_path or path.with_name(HUMAN_SAMPLE_KEY)
    if not key_path.exists():
        raise ConfigError(f"{path} has review ids but {key_path} does not exist")
    with key_path.open(encoding="utf-8", newline="") as handle:
        run_ids = {r["review_id"]: r["run_id"] for r in csv.DictReader(handle)}
    with path.open(encoding="utf-8", newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r.get("human_score", "").strip()]
    unknown = sorted(r["review_id"] for r in rows if r["review_id"] not in run_ids)
    if unknown:
        raise ConfigError(f"review ids {unknown} are not in {key_path}")
    return {run_ids[r["review_id"]]: float(r["human_score"]) for r in rows}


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


def _score_checks(results_dir: Path, no_checker: bool) -> dict[str, CheckRow]:
    """The check rows scores merges. With no_checker the grader is the scorer, so
    checks.jsonl is not read. Without it a missing checks.jsonl is a ConfigError,
    so a batch that was never checked does not score by the grader unnoticed."""
    if no_checker:
        return {}
    path = results_dir / "checks.jsonl"
    if not path.exists():
        raise ConfigError(
            f"{path} does not exist; run pharma-score check, or pass --no-checker "
            "to score by the grader alone"
        )
    return read_checks(path)


def _require_grades(
    path: Path, records: Sequence[RunRecord], grades: Mapping[str, object]
) -> None:
    """With --no-checker the grader scores every run, so a completed latest run
    with no grade row is a ConfigError, and a missing file is too. grade skips
    infra_error and context_too_long runs, so they need no row."""
    missing = sorted(
        r.run_id
        for r in latest_runs(records)
        if not (r.infra_error or r.context_too_long) and r.run_id not in grades
    )
    if missing:
        raise ConfigError(
            f"runs {missing} have no row in {path}; --no-checker scores by the "
            "grader alone, so run pharma-score grade first"
        )


def cmd_scores(args: argparse.Namespace) -> int:
    d = args.results_dir
    no_checker: bool = args.no_checker
    require_one_response_model(d / FACT_GRADES, read_fact_grades(d / FACT_GRADES))
    records = read_runs(d / "runs.jsonl")
    grades = read_jsonl(d / "grades.jsonl")
    if no_checker:
        _require_grades(d / "grades.jsonl", records, grades)
    inputs = ScoreInputs(
        checks=_score_checks(d, no_checker),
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
    return _key(args.key or args.original_dir / ORIGINAL_KEY)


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

    p = sub.add_parser(
        "grade-facts",
        help="fact grader over the deferred facts in checks.jsonl; calls the AI "
        "Gateway",
    )
    batch(p)
    grading(p)
    p.add_argument(
        "--max-calls",
        type=int,
        help="required: the most fact-grader calls this run may make. When more "
        "runs need a grade, it grades none and stops before the first call, so a "
        "paid run never spends more than the operator chose",
    )
    p.add_argument(
        "--run-id",
        action="append",
        help="grade only this run, repeatable. A run id with no deferred facts in "
        "the batch stops the run before any call. The first paid batch runs "
        "--run-id <first run> --max-calls 1 to check one recorded call, then "
        "--max-calls 73 for the rest",
    )
    p.add_argument(
        "--record-response",
        type=Path,
        help="write the one gateway response as the replay fixture, for example "
        "tests/fixtures/fact_grade_response.json. Needs one --run-id and "
        "--max-calls 1, refuses a holdout run and an existing file, and writes "
        "only a 200 whose row was written",
    )
    p.set_defaults(func=cmd_grade_facts)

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
    p.add_argument(
        "--no-checker",
        action="store_true",
        help="score by the grader alone: checks.jsonl is not read, the grader "
        "score is the final score, and every completed run needs a grades.jsonl "
        "row. Without it a missing checks.jsonl is an error",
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
    except ConfigError as exc:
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
