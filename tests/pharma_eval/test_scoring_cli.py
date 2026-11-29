from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, replace
from pathlib import Path

import pytest
import yaml

from pharma_eval.agent.config import ConfigError, Prices, load_harness_config
from pharma_eval.agent.fakes import FAKE_USAGE
from pharma_eval.records import CONTEXT_TOO_LONG, Arm, RunRecord, append_run
from pharma_eval.scoring import cli as score_cli
from pharma_eval.scoring import report
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.report import SAMPLE_FILE, Tags, question_tags
from pharma_eval.scoring.scores import read_jsonl, write_jsonl
from pharma_eval.scoring.scoring_files import load_key_with_manifest
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_INFRA, EXIT_OK

from .scores_fixtures import TAGS, _record
from .test_extract import _LLM, GOOD, OUTAGE, _fact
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
TAGGED += "hop_count tool_shaped tool_shaped file file answer_schema"
BAD = [None, None, 1, "fabric", [], ["aws"], 5, "AI", True, None, "yes", "", "[a]", []]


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
    assert not any((tmp_path / f).exists() for f in ("extract.jsonl", "scores.csv"))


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
    assert (score_main(args), len(llm.requests)) == (code, calls)
    written = read_jsonl(tmp_path / "extract.jsonl")
    assert sorted(written) == sorted(RUNS[kind].run_id for kind in rows)
    assert "done" not in kinds or written[str(DONE_ROW["run_id"])] == DONE_ROW
    if "new" in rows:
        new = DONE_ROW | {"run_id": "B1_W_Q1_r1", "values": {"units": 4217}}
        new |= {"usage": asdict(FAKE_USAGE), "model": "system.ai.claude-opus-5-5"}
        assert written["B1_W_Q1_r1"] == new


def _sampled(arm: str, rep: int, i: int, infra: str | None = None) -> RunRecord:
    qid = f"Q{i:02d}"
    run = _record(f"p0_{arm}_{qid}_r{rep}", arm=Arm(arm), qid=qid, infra=infra)
    return replace(run, batch="p0", replicate=rep, final_answer=ANSWER)


SIZES = {("W", 1): 10, ("N", 1): 10, ("W", 2): 10, ("N", 2): 3}
SAMPLED = [_sampled(a, s, i) for (a, s), n in SIZES.items() for i in range(n)]
SAMPLED += [_sampled("N", 2, 9, infra="LLMError: x")]
SONNET_ROW = DONE_ROW | {"values": {"units": 4217}, "usage": asdict(FAKE_USAGE)}
SONNET_ROW |= {"model": (SONNET := "system.ai.claude-sonnet-5-5")}


@pytest.mark.parametrize(("name", "calls"), [("extract.jsonl", 27), (SAMPLE_FILE, 22)])
def test_extract_sample_draws_8_runs_per_section_and_arm(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, calls: int
) -> None:
    """A group under 8 gives all its runs, never the infra run. A second folder with
    the same records draws the same runs, past an extract.jsonl it never reads or
    writes, and past the drawn runs that have a row."""
    monkeypatch.chdir(root)
    llm = _LLM([GOOD] * 60)
    monkeypatch.setattr(score_cli, "_messages_client", lambda harness: llm)
    phase = {"name": "p0", "sections": ["a", "b"], "questions": ["Q1"], "seed": 7}
    phase |= {"arms": ["W", "N"], "workers": 1, "cap_usd": 25}
    doc = {"manifest": "m.json", "phases": [phase], "holdout_dir": "h"}
    doc |= {"holdout_questions": [], "questions": ["q.yaml"]}
    (plan := tmp_path / "plan.yaml").write_text(yaml.safe_dump(doc))
    schemas = _schema_files(tmp_path / "s", {r.question_id for r in SAMPLED})
    first, second = tmp_path / "first", tmp_path / "second"
    for record in SAMPLED:
        append_run(first / "runs.jsonl", record)
        append_run(second / "runs.jsonl", record)
    args = f"--schemas {schemas} --max-calls 27 --sample {plan} --config-dir"
    args += " eval/config/sonnet --results-dir"
    assert score_main(["extract", *args.split(), str(first)]) == EXIT_OK
    drawn = read_jsonl(first / SAMPLE_FILE)
    sizes = Counter(i.split("_")[1] + i[-1] for i in drawn)
    assert sizes == {"W1": 8, "N1": 8, "W2": 8, "N2": 3}
    assert all(row == SONNET_ROW | {"run_id": i} for i, row in drawn.items())
    assert not (first / "extract.jsonl").exists()
    full = [DONE_ROW | {"run_id": r.run_id} for r in SAMPLED]
    write_jsonl(second / name, full if name != SAMPLE_FILE else [*drawn.values()][:5])
    before, llm.requests = read_jsonl(second / "extract.jsonl"), []
    assert score_main(["extract", *args.split(), str(second)]) == EXIT_OK
    assert (read_jsonl(second / SAMPLE_FILE), len(llm.requests)) == (drawn, calls)
    assert read_jsonl(second / "extract.jsonl") == before


FOUR = [_fact("v", "value", 4217), _fact("s", "set", ["LOT-ZZ1"])]
FOUR += [_fact("r", "ranked_list", ["LOT-ZZ2", "LOT-ZZ3"]), _fact("b", "boolean", True)]
KEYED = {"v": 4217, "s": ["LOT-ZZ1"], "r": ["LOT-ZZ2", "LOT-ZZ3"], "b": True}
TYPES = ["value", "set", "ranked_list", "boolean"]
T15 = [({"s": ["LOT-ZZ1"]}, "1.000"), ({"s": ["LOT-ZZ9"]}, "0.500"), (None, "")]


@pytest.mark.parametrize(("second", "share"), T15, ids=["agree", "set differs", "none"])
def test_table_15_gives_the_agreement_per_fact_type(
    tmp_path: Path, second: dict[str, object] | None, share: str
) -> None:
    """Run r2's facts fail under both extractions, which is agreement. A row with no
    scores row or no row in the other file is left out."""
    doc = TAGS["S01"].model_dump(mode="json") | {"answer_schema": FOUR}
    tags = {"Q1": Tags.model_validate(doc)}
    rows = [{"run_id": i, "question": "Q1"} for i in ("r1", "r2")]
    base = DONE_ROW | {"usage": {}}
    one = [base | {"run_id": "r1", "values": KEYED}, base | {"run_id": "r2"}]
    write_jsonl(tmp_path / "extract.jsonl", [*one, base | {"run_id": "r3"}])
    if second is not None:
        two = [one[0] | {"values": KEYED | second}, one[1], base | {"run_id": "r4"}]
        write_jsonl(tmp_path / SAMPLE_FILE, two)
    lines = report.table_15(tmp_path, rows, tags)
    body = [f"| {t} | 2 | {share if t == 'set' else '1.000'} |" for t in TYPES]
    head = ["| fact type | pairs | agree |", "|---|---|---|"]
    want = [*head, *body] if share else [report.NO_SAMPLE]
    assert lines == ["", "## Table 15: extractor agreement", "", *want]
    assert not any(k in "\n".join(lines) for k in ("4217", "LOT-ZZ"))


def test_the_sonnet_harness_differs_only_in_model_and_prices(root: Path) -> None:
    sonnet = load_harness_config(root / "eval/config/sonnet/harness.yaml")
    opus = load_harness_config(root / "eval/config/harness.yaml")
    assert (sonnet.model, sonnet.llm.endpoint) == ("claude-sonnet-5-5", SONNET)
    assert sonnet.prices == Prices(2.0, 10.0, 0.1, 2.5)  # input, output, cache r/w
    assert replace(sonnet, model=opus.model, llm=opus.llm, prices=opus.prices) == opus
