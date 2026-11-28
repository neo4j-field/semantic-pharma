from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import append_run
from pharma_eval.scoring.cli import main as score_main
from pharma_eval.scoring.scoring_files import load_key_with_manifest

from .scores_fixtures import _record


def test_scoring_refuses_key_for_a_different_manifest(
    root: Path,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    record = replace(_record("B1_W_Q1_r1"), manifest_hash="1" * 64)
    append_run(tmp_path / "runs.jsonl", record)
    questions = root / "eval/questions/questions.yaml"
    key = root / "eval/golden/golden_answers.json"
    args = ["scores", "--results-dir", str(tmp_path), "--key", str(key)]
    assert score_main([*args, "--questions", str(questions)]) == 2
    assert "manifest_hash" in capsys.readouterr().err
    assert not (tmp_path / "scores.csv").exists()


KEY_TEXT = "KEY-TEXT-7"
GOOD = {"Q1": {"answer": KEY_TEXT}, "H6": {"answer": None}}


@pytest.mark.parametrize(
    ("doc", "named"),
    [
        ({"answers": GOOD | {"H7": None}}, "['H7']"),
        ({"answers": GOOD | {"H8": {"answr": KEY_TEXT}}}, "['H8']"),
        ({"answers": GOOD | {"H9": KEY_TEXT}}, "['H9']"),
        ({"answer": GOOD}, "['answers']"),
    ],
)
def test_a_bad_key_never_shows_a_value(tmp_path: Path, doc: object, named: str) -> None:
    """A null answer loads as None. A bad entry never shows a key value."""
    path = tmp_path / "key.json"
    path.write_text(json.dumps({"manifest_hash": "h", "answers": GOOD}))
    assert load_key_with_manifest(path) == ({"Q1": KEY_TEXT, "H6": None}, "h")
    path.write_text(json.dumps(doc))
    with pytest.raises(ConfigError) as caught:
        load_key_with_manifest(path)
    assert str(path) in (message := str(caught.value)) and named in message
    assert "Q1" not in message and KEY_TEXT not in message
    assert caught.value.__cause__ is None and caught.value.__suppress_context__
