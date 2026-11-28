"""pharma-score holdout-audit checks that holdout content stays out of what the
eval agents saw and out of scores.csv and report.md.

Agent inputs are the transcript's system prompt and question and the raw start
line's tool names. They are scanned for every holdout term. The published files
are scanned for exact texts and shingles, and scores.csv eval rows for ids.
Tool output and the agent's own messages are not scanned. The audit exits 0 on
a pass, 1 on a failed audit and 2 on a config error. Its output names runs,
question ids, fields and files, never a key value or a question text. Every
batch here is synthetic.
"""

from __future__ import annotations

import csv
import json
from dataclasses import dataclass, replace
from pathlib import Path

import pytest

from pharma_eval.records import RunRecord, append_run
from pharma_eval.scoring.answer_schema import AnswerSchema
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.scores import (
    read_extracts,
    read_scores,
    write_jsonl,
    write_scores,
)

from .scores_fixtures import _record, _write_key

EVAL_ID, HOLD_ID = "B1_W_Q1_r1", "B1_W_H1_r1"
PUBLIC_Q = "Across all regions how many units shipped last quarter in total"
HOLD_Q = "Across all regions how many units shipped last quarter to zebra pharmacies"
HOLD_CHECK = "Names the violet capsule order total for each zebra pharmacy"
SYSTEM = "You answer supply questions for the analytics team."
TOOLS = ("run_sql", "describe_table")
SHARED_VALUE = "shared-answer"
# The holdout key holds 4321.0, which a transcript writes as 4321.
HOLD_VALUES = ("zqvault-secret", "98765")
G_VALUE = "4321"
HOLD_LABEL = "quartz harbour ledger"
LEAKS = (
    *HOLD_VALUES,
    G_VALUE,
    HOLD_LABEL,
    HOLD_Q,
    HOLD_CHECK,
    "violet capsule order total",
)

EVAL_YAML = f"""\
as_of: "2026-09-30"
questions:
  - id: Q1
    category: parity
    role: MARKET_ACCESS
    question: "{PUBLIC_Q}"
    check: "Gives one unit count"
"""

HOLDOUT_YAML = f"""\
as_of: "2026-09-30"
holdout: true
version: 1
questions:
  - id: H1
    category: parity
    role: MARKET_ACCESS
    question: "{HOLD_Q}"
    check: "{HOLD_CHECK}"
"""

H2_YAML = """\
  - id: H2
    category: parity
    role: MARKET_ACCESS
    question: "Which depot ships the most units to the zebra pharmacies"
    check: "Names one depot"
"""

# Tool output and agent prose: never scanned, so holdout content here passes.
UNSCANNED = f"{HOLD_Q} {HOLD_LABEL} {HOLD_VALUES[0]} {G_VALUE} H1"


@dataclass(frozen=True)
class Inputs:
    """One run's recorded fields: what the agent saw, and its messages."""

    system: str = SYSTEM
    question: str = PUBLIC_Q
    tools: tuple[str, ...] = TOOLS
    messages: str = ""


CLEAN = Inputs()


def _files(results: Path, record: RunRecord, inputs: Inputs) -> None:
    """The transcript and raw log a run record points at."""
    transcript = {
        "system": inputs.system,
        "question": inputs.question,
        "messages": [inputs.messages],
    }
    start = {"type": "start", "run_id": record.run_id, "tools": list(inputs.tools)}
    tool_result = {"type": "tool_result", "output": inputs.messages}
    for rel, text in (
        (record.transcript_path, json.dumps(transcript)),
        (record.raw_path, f"{json.dumps(start)}\n{json.dumps(tool_result)}\n"),
    ):
        (results / rel).parent.mkdir(parents=True, exist_ok=True)
        (results / rel).write_text(text)


def _batch(tmp_path: Path, inputs: Inputs = CLEAN) -> list[str]:
    """A clean batch: one eval run and one holdout run, scored and reported.
    inputs are the eval run's recorded fields."""
    (tmp_path / "eval.yaml").write_text(EVAL_YAML)
    (tmp_path / "holdout.yaml").write_text(HOLDOUT_YAML)
    key = _write_key(tmp_path / "eval_key.json", {"Q1": {"value": SHARED_VALUE}})
    hold_key = _write_key(
        tmp_path / "holdout_key.json",
        {
            "H1": {
                "value": HOLD_VALUES[0],
                "total": 98765,
                "price": 4321.0,
                "label": HOLD_LABEL,
                "same": SHARED_VALUE,
            }
        },
    )
    results = tmp_path / "B1"
    q1 = _record(EVAL_ID, qid="Q1")
    h1 = replace(_record(HOLD_ID, qid="H1"), holdout=True)
    for record in (q1, h1):
        append_run(results / "runs.jsonl", record)
    _files(results, q1, inputs)
    _files(results, h1, Inputs(question=HOLD_Q, messages=UNSCANNED))
    fact = {"name": "n", "type": "boolean", "tolerance": "exact", "key": True}
    fact |= {"weight": "main", "key_source": "spec", "prompt": "Holds?"}
    schema = AnswerSchema.model_validate(
        {"answer_schema": [fact], "forbidden_tables": []}
    )
    row = {"values": {"n": True}, "failed": [], "calls": 1, "usage": {}}
    rows = [row | {"run_id": run_id} for run_id in (EVAL_ID, HOLD_ID)]
    write_jsonl(results / "extract.jsonl", rows)
    extracts = read_extracts(results / "extract.jsonl")
    schemas = {"Q1": (schema, None), "H1": (schema, None)}
    write_scores(results / "scores.csv", [q1, h1], schemas, extracts, {})
    (results / "report.md").write_text(f"# Report\n\nHoldout run {HOLD_ID} of H1.\n")
    return [
        "holdout-audit",
        "--results-dir",
        str(results),
        "--questions",
        str(tmp_path / "eval.yaml"),
        "--questions",
        str(tmp_path / "holdout.yaml"),
        "--key",
        str(key),
        "--holdout-key",
        str(hold_key),
    ]


def _run(
    args: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[int, str, str]:
    """The exit code, stdout and stderr. No stream ever holds holdout content."""
    monkeypatch.chdir(Path(args[2]).parent)
    code = score_main(args)
    out = capsys.readouterr()
    for leak in LEAKS:
        assert leak not in out.out + out.err
    return code, out.out, out.err


def _audit(
    args: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> tuple[int, str]:
    """The exit code and stdout."""
    code, out, _ = _run(args, capsys, monkeypatch)
    return code, out


def _edit_scores(results: Path, run_id: str, column: str, value: str) -> None:
    rows = read_scores(results / "scores.csv")
    for row in rows:
        if row["run_id"] == run_id:
            row[column] = value
    with (results / "scores.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _rewrite_runs(results: Path, *records: RunRecord) -> None:
    (results / "runs.jsonl").unlink()
    for record in records:
        append_run(results / "runs.jsonl", record)


@pytest.mark.parametrize("question", [PUBLIC_Q, f"{SHARED_VALUE} and {PUBLIC_Q}"])
def test_a_clean_batch_passes(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    question: str,
) -> None:
    # A shared key value and the public question's shingles are not holdout-only.
    code, out = _audit(_batch(tmp_path, Inputs(question=question)), capsys, monkeypatch)
    assert code == 0
    assert out.splitlines()[-1] == "PASS"


def test_tool_output_and_agent_messages_are_not_scanned(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # The eval and holdout questions read the same database, so a holdout value
    # in a query result or an answer is shared data.
    args = _batch(tmp_path, Inputs(messages=UNSCANNED))
    leaky = replace(_record(EVAL_ID, qid="Q1"), final_answer=UNSCANNED)
    _rewrite_runs(
        tmp_path / "B1", leaky, replace(_record(HOLD_ID, qid="H1"), holdout=True)
    )
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 0
    assert out.splitlines()[-1] == "PASS"


def test_report_md_is_required_without_before_report(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "B1" / "report.md").unlink()
    assert _audit(args, capsys, monkeypatch)[0] == 2
    code, out = _audit([*args, "--before-report"], capsys, monkeypatch)
    assert code == 0
    assert "report.md: skipped (--before-report)" in out


def test_before_report_still_scans_an_existing_report_md(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "B1" / "report.md").write_text(f"Leak: {HOLD_Q}\n")
    code, out = _audit([*args, "--before-report"], capsys, monkeypatch)
    assert code == 1
    assert "report.md: exact texts 1, shingles" in out
    assert "skipped" not in out


@pytest.mark.parametrize("name", ["scores.csv", "runs.jsonl"])
def test_scores_csv_and_runs_jsonl_are_always_required(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    name: str,
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "B1" / name).unlink()
    assert _audit([*args, "--before-report"], capsys, monkeypatch)[0] == 2


@pytest.mark.parametrize(
    "case",
    [
        ("transcripts", json.dumps({"question": HOLD_Q, "messages": []})),
        ("raw", json.dumps({"type": "message", "tools": ["run_sql"]}) + "\n"),
        ("raw", json.dumps({"type": "start", "question": HOLD_Q}) + "\n"),
        ("transcripts", None),
        ("raw", None),
    ],
)
def test_an_eval_transcript_or_raw_log_without_its_input_fields_is_a_config_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, str | None],
) -> None:
    folder, text = case
    args = _batch(tmp_path)
    suffix = "json" if folder == "transcripts" else "jsonl"
    path = tmp_path / "B1" / folder / f"{EVAL_ID}.{suffix}"
    if text is None:
        path.unlink()
    else:
        path.write_text(text)
    code, _, err = _run(args, capsys, monkeypatch)
    assert code == 2
    assert f"{folder}/{EVAL_ID}.{suffix}" in err


@pytest.mark.parametrize("drop", ["--holdout-key", "holdout.yaml"])
def test_a_missing_key_or_holdout_questions_file_is_a_config_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    drop: str,
) -> None:
    args = _batch(tmp_path)
    if drop == "--holdout-key":
        args = args[:-2]
    else:
        (tmp_path / "holdout.yaml").unlink()
    assert _audit(args, capsys, monkeypatch)[0] == 2


def test_a_holdout_question_with_no_key_entry_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    (tmp_path / "holdout.yaml").write_text(HOLDOUT_YAML + H2_YAML)
    code, _, err = _run(args, capsys, monkeypatch)
    assert code == 2
    assert "only in the holdout questions ['H2'], only in the holdout key []" in err
    assert "depot" not in err


def test_a_holdout_key_entry_with_no_question_is_a_config_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    _write_key(
        tmp_path / "holdout_key.json",
        {"H1": {"value": HOLD_VALUES[0]}, "H2": {"value": "other-holdout-value"}},
    )
    code, _, err = _run(args, capsys, monkeypatch)
    assert code == 2
    assert "only in the holdout questions [], only in the holdout key ['H2']" in err
    assert "other-holdout-value" not in err


@pytest.mark.parametrize(
    "case",
    [
        (False, False, HOLD_ID, "holdout question id, run not flagged holdout"),
        (True, True, EVAL_ID, "run flagged holdout, id not in the holdout"),
    ],
)
def test_a_holdout_flag_mismatch_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[bool, bool, str, str],
) -> None:
    q1_holdout, h1_holdout, run_id, direction = case
    args = _batch(tmp_path)
    results = tmp_path / "B1"
    _rewrite_runs(
        results,
        replace(_record(EVAL_ID, qid="Q1"), holdout=q1_holdout),
        replace(_record(HOLD_ID, qid="H1"), holdout=h1_holdout),
    )
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"runs.jsonl: runs ['{run_id}']: {direction}" in out


def test_a_scores_csv_holdout_column_that_does_not_match_the_run_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    _edit_scores(tmp_path / "B1", HOLD_ID, "holdout", "false")
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"scores.csv: run {HOLD_ID}: holdout column does not match" in out


def _input(field: str, text: str) -> Inputs:
    """The eval run's input fields with text in one of them."""
    match field:
        case "system":
            return Inputs(system=f"{SYSTEM} {text}")
        case "question":
            return Inputs(question=f"{PUBLIC_Q} {text}")
    return Inputs(tools=(*TOOLS, text))


def _label(field: str) -> str:
    rel = f"raw/{EVAL_ID}.jsonl" if field == "tools" else f"transcripts/{EVAL_ID}.json"
    return f"{rel} {field} (run {EVAL_ID})"


FIELDS = ["system", "question", "tools"]


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", [*HOLD_VALUES, G_VALUE])
def test_a_holdout_only_value_in_an_agent_input_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    field: str,
    value: str,
) -> None:
    # G_VALUE matches only the f"{x:g}" form of the float 4321.0.
    args = _batch(tmp_path, _input(field, value))
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"{_label(field)}: holdout-only values 1, exact texts 0," in out


@pytest.mark.parametrize("field", FIELDS)
def test_a_multi_word_key_text_in_an_agent_input_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    args = _batch(tmp_path, _input(field, HOLD_LABEL))
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"{_label(field)}: holdout-only values 1, exact texts 1," in out


@pytest.mark.parametrize("field", FIELDS)
def test_a_holdout_shingle_in_an_agent_input_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    text = "the violet capsule order total for each pharmacy"
    args = _batch(tmp_path, _input(field, text))
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert (
        f"{_label(field)}: holdout-only values 0, exact texts 0, shingles 2, ids 0"
        in out
    )


@pytest.mark.parametrize("field", FIELDS)
def test_a_holdout_id_in_an_agent_input_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    field: str,
) -> None:
    args = _batch(tmp_path, _input(field, "H1"))
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert f"{_label(field)}: holdout-only values 0, exact texts 0, " in out
    assert "shingles 0, ids 1" in out
    # scores.csv and report.md name H1 in holdout rows and sections by design.
    assert "scores.csv" not in out
    assert "report.md:" not in out


@pytest.mark.parametrize("text", [HOLD_Q, HOLD_LABEL])
def test_an_exact_text_in_scores_csv_fails(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    text: str,
) -> None:
    args = _batch(tmp_path)
    _edit_scores(tmp_path / "B1", EVAL_ID, "crossing", text)
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert "scores.csv: exact texts 1, shingles" in out


@pytest.mark.parametrize("value", [*HOLD_VALUES, G_VALUE])
def test_a_single_value_in_a_published_file_is_not_a_finding(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    value: str,
) -> None:
    # A short number in a score or a count matches by chance.
    args = _batch(tmp_path)
    _edit_scores(tmp_path / "B1", EVAL_ID, "crossing", value)
    (tmp_path / "B1" / "report.md").write_text(f"# Report\n\n{value} runs.\n")
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 0
    assert out.splitlines()[-1] == "PASS"


def test_a_holdout_id_in_a_scores_csv_eval_row_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    args = _batch(tmp_path)
    _edit_scores(tmp_path / "B1", EVAL_ID, "crossing", "must_not_use:H1")
    code, out = _audit(args, capsys, monkeypatch)
    assert code == 1
    assert "scores.csv eval rows: ids 1" in out


@pytest.mark.parametrize(
    "case",
    [
        # "quarter" is in the public question, "count" in the public check text.
        ("quarter", False),
        ("count", False),
        ("harbourmaster", True),
    ],
)
def test_a_key_value_in_a_public_question_or_check_text_is_not_holdout_only(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    case: tuple[str, bool],
) -> None:
    leaf, flagged = case
    args = _batch(tmp_path, Inputs(question=f"{PUBLIC_Q} {leaf}"))
    _write_key(
        tmp_path / "holdout_key.json",
        {"H1": {"value": HOLD_VALUES[0], "extra": [leaf]}},
    )
    code, out = _audit(args, capsys, monkeypatch)
    dropped = 0 if flagged else 1
    assert (
        f"holdout-only key values {2 - dropped} ({dropped} dropped as public "
        "question or check text)"
    ) in out
    if flagged:
        assert code == 1
        assert f"{_label('question')}: holdout-only values 1," in out
    else:
        assert code == 0
        assert out.splitlines()[-1] == "PASS"


# A table name of 7 words once split on dots and underscores, so it has two 6-word
# shingles of its own.
TABLE = "lake.gold.zebra_pharmacy_capsule_orders_daily"


@pytest.mark.parametrize("in_public_key", [True, False])
def test_a_public_key_value_in_holdout_check_text_is_not_a_holdout_shingle(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    in_public_key: bool,
) -> None:
    # An eval row's cell names its own key's tables. A holdout check
    # text that names the same public table does not make that text holdout-only.
    args = _batch(tmp_path)
    (tmp_path / "holdout.yaml").write_text(
        HOLDOUT_YAML.replace(HOLD_CHECK, f"{HOLD_CHECK} from {TABLE}")
    )
    entry: dict[str, object] = {"value": SHARED_VALUE}
    if in_public_key:
        entry["must_not_use"] = [TABLE]
    _write_key(tmp_path / "eval_key.json", {"Q1": entry})
    _edit_scores(tmp_path / "B1", EVAL_ID, "crossing", f"must_not_use:{TABLE}")
    code, out = _audit(args, capsys, monkeypatch)
    if in_public_key:
        assert code == 0
        # A finding line is printed only when a scan finds something.
        assert not any(line.startswith("scores.csv") for line in out.splitlines())
        assert out.splitlines()[-1] == "PASS"
    else:
        assert code == 1
        assert "scores.csv: exact texts 0, shingles 2" in out
