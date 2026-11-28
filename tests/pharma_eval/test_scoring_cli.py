from __future__ import annotations

import json
from dataclasses import asdict, replace
from pathlib import Path

import pytest
import yaml

from pharma_eval.agent.config import ConfigError
from pharma_eval.agent.fakes import FAKE_USAGE
from pharma_eval.records import CONTEXT_TOO_LONG, append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.report import question_tags
from pharma_eval.scoring.scores import read_jsonl, write_jsonl
from pharma_eval.scoring.scoring_files import load_key_with_manifest
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_INFRA, EXIT_OK

from .scores_fixtures import TAGS, _record
from .test_extract import _LLM, GOOD, OUTAGE
from .test_scores_report import _schema_files

KEY_TEXT = "KEY-TEXT-7"
GOOD_KEY = {"Q1": {"answer": KEY_TEXT}, "H6": {"answer": None}}


@pytest.mark.parametrize(
    ("doc", "named"),
    [
        ({"answers": GOOD_KEY | {"H7": None}}, "['H7']"),
        ({"answers": GOOD_KEY | {"H8": {"answr": KEY_TEXT}}}, "['H8']"),
        ({"answers": GOOD_KEY | {"H9": KEY_TEXT}}, "['H9']"),
        ({"answer": GOOD_KEY}, "['answers']"),
    ],
)
def test_a_bad_key_never_shows_a_value(tmp_path: Path, doc: object, named: str) -> None:
    """A null answer loads as None. A bad entry never shows a key value."""
    path = tmp_path / "key.json"
    path.write_text(json.dumps({"manifest_hash": "h", "answers": GOOD_KEY}))
    assert load_key_with_manifest(path) == ({"Q1": KEY_TEXT, "H6": None}, "h")
    path.write_text(json.dumps(doc))
    with pytest.raises(ConfigError) as caught:
        load_key_with_manifest(path)
    assert str(path) in (message := str(caught.value)) and named in message
    assert "Q1" not in message and KEY_TEXT not in message
    assert caught.value.__cause__ is None and caught.value.__suppress_context__


TAGGED = "w_answerable skill skill platforms platforms platforms hop_count author "
TAGGED += "hop_count tool_shaped tool_shaped file file"
BAD = [None, None, 1, "fabric", [], ["aws"], 5, "AI", True, None, "yes", "", "[a]"]


@pytest.mark.parametrize(("tag", "bad"), [*zip(TAGGED.split(), BAD, strict=True)])
def test_question_tags_need_every_tag(tmp_path: Path, tag: str, bad: object) -> None:
    """S01 has a null tool_shaped. A bad of None leaves the tag out. A bad file
    text that is empty or a list is not a mapping."""
    good = TAGS["S01"].model_dump(mode="json")
    (tmp_path / "Q1.yaml").write_text(yaml.safe_dump(good))
    assert question_tags(tmp_path, ["Q1"]) == {"Q1": TAGS["S01"]}
    doc = {k: v for k, v in good.items() if k != tag}
    doc |= {} if bad is None else {tag: bad}
    text = str(bad) if tag == "file" else yaml.safe_dump(doc)
    (tmp_path / "Q1.yaml").write_text(text)
    with pytest.raises(ConfigError, match=rf"tags \['{tag}'\] are missing or wrong"):
        question_tags(tmp_path, ["Q1"])


@pytest.mark.parametrize("command", ["extract", "scores"])
def test_a_run_with_no_schema_file_stops_before_any_call(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], command: str
) -> None:
    append_run(tmp_path / "runs.jsonl", _record("B1_W_Q1_r1"))
    append_run(tmp_path / "runs.jsonl", _record("B1_W_Q2_r1", qid="Q2"))
    schemas = str(_schema_files(tmp_path / "schemas", ["Q1"]))
    args = [command, "--results-dir", str(tmp_path), "--schemas", schemas]
    more = ["--max-calls", "5"] if command == "extract" else []
    assert score_main([*args, *more]) == EXIT_CONFIG
    err = capsys.readouterr().err
    assert "runs ['B1_W_Q2_r1'] questions ['Q2'] have no file in" in err
    assert "B1_W_Q1_r1" not in err
    assert not (tmp_path / "extract.jsonl").exists()
    assert not (tmp_path / "scores.csv").exists()


ANSWER = "Shipped 4,217 units."
RUNS = {
    "new": replace(_record("B1_W_Q1_r1"), final_answer=ANSWER),
    "e1": replace(_record("B1_W_Q1_r2"), final_answer=ANSWER),
    "done": replace(_record("B1_W_Q1_r3"), final_answer=ANSWER),
    "infra": _record("B1_W_Q1_r4", infra="LLMError: x"),
    "too_long": replace(_record("B1_W_Q1_r5"), stop_reason=CONTEXT_TOO_LONG),
    "empty": replace(_record("B1_W_Q1_r6"), final_answer=""),
}
DONE_ROW = {"run_id": "B1_W_Q1_r3", "values": {}, "failed": [], "calls": 1}


@pytest.mark.parametrize(
    ("kinds", "steps", "max_calls", "code", "rows", "calls"),
    [
        (["new"], [GOOD], 1, EXIT_OK, ["new"], 1),
        (["done", "new"], [GOOD], 1, EXIT_OK, ["done", "new"], 1),
        (["e1", "new"], [OUTAGE] * 3 + [GOOD], 2, EXIT_INFRA, ["new"], 4),
        (["infra", "too_long", "empty", "new"], [GOOD], 1, EXIT_OK, ["new"], 1),
        (["new", "e1"], [GOOD, GOOD], 1, EXIT_CONFIG, [], 0),
    ],
    ids=["new run", "run with a row", "E1 run", "skipped runs", "max-calls stop"],
)
def test_extract_writes_one_row_per_run(  # noqa: PLR0913, PLR0917
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    kinds: list[str],
    steps: list[str | Exception],
    max_calls: int,
    code: int,
    rows: list[str],
    calls: int,
) -> None:
    """An E1 run gets no row, so a rerun extracts only that run."""
    monkeypatch.chdir(root)
    llm = _LLM(list(steps))
    monkeypatch.setattr(score_cli, "_messages_client", lambda harness: llm)
    for kind in kinds:
        append_run(tmp_path / "runs.jsonl", RUNS[kind])
    if "done" in kinds:
        write_jsonl(tmp_path / "extract.jsonl", [DONE_ROW])
    schemas = str(_schema_files(tmp_path / "schemas", ["Q1"]))
    args = ["extract", "--results-dir", str(tmp_path), "--schemas", schemas]
    args += ["--max-calls", str(max_calls), "--config-dir", str(root / "eval/config")]
    assert score_main(args) == code
    assert len(llm.requests) == calls
    written = read_jsonl(tmp_path / "extract.jsonl")
    assert sorted(written) == sorted(RUNS[kind].run_id for kind in rows)
    if "done" in kinds:
        assert written[str(DONE_ROW["run_id"])] == DONE_ROW
    if "new" in rows:
        new = DONE_ROW | {"run_id": "B1_W_Q1_r1", "values": {"units": 4217}}
        new |= {"usage": asdict(FAKE_USAGE), "model": "system.ai.claude-opus-5-5"}
        assert written["B1_W_Q1_r1"] == new
