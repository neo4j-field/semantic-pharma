"""The question files carry no key of the removed checker or fact grader.

The grader scores every run. The loader ignores unknown keys, so these tests
read the raw files.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

REMOVED_KEYS = frozenset({"checker", "grader_facts"})


@pytest.mark.parametrize("name", ["questions.yaml", "dev.yaml", "holdout.yaml"])
def test_no_question_has_a_removed_key(root: Path, name: str) -> None:
    text = (root / "eval/questions" / name).read_text(encoding="utf-8")
    questions = yaml.safe_load(text)["questions"]
    assert questions
    assert not [q["id"] for q in questions if REMOVED_KEYS & q.keys()]
