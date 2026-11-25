"""The one structural reader for C2 question files, and the import layers."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from pharma_semantic.shared.question_file import (
    QuestionFileError,
    question_key,
    read_question_file,
)

REPO = Path(__file__).resolve().parents[2]
SEMANTIC_SRC = REPO / "src" / "pharma_semantic"
UPPER_LAYERS = frozenset({"pharma_eval", "pharma_data"})


def _write(tmp_path: Path, text: str) -> Path:
    path = tmp_path / "questions.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_file_reads_as_typed_entries(tmp_path: Path) -> None:
    path = _write(
        tmp_path,
        "version: 1\nas_of: '2026-09-30'\nquestions:\n"
        "  - {id: DEV01, question: first, role: FIELD_SALES}\n"
        "  - {id: DEV02, question: second}\n",
    )
    read = read_question_file(path, "dev questions")
    assert read.path == path
    assert read.top == {"version": 1, "as_of": "2026-09-30"}
    assert [(e.id, e.question) for e in read.entries] == [
        ("DEV01", "first"),
        ("DEV02", "second"),
    ]
    assert read.entries[0].fields["role"] == "FIELD_SALES"


def test_the_read_is_frozen(tmp_path: Path) -> None:
    read = read_question_file(
        _write(tmp_path, "questions: [{id: DEV01, question: q}]\n"), "dev questions"
    )
    with pytest.raises(TypeError):
        read.top["version"] = 2  # type: ignore[index]
    with pytest.raises(TypeError):
        read.entries[0].fields["id"] = "DEV02"  # type: ignore[index]


def test_an_empty_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(QuestionFileError, match="has no questions"):
        read_question_file(_write(tmp_path, "questions: []\n"), "dev questions")


def test_an_unknown_top_level_key_is_refused_when_keys_are_given(
    tmp_path: Path,
) -> None:
    path = _write(
        tmp_path, "version: 1\nquestion: []\nquestions: [{id: DEV01, question: a}]\n"
    )
    keys = frozenset({"version", "as_of", "questions"})
    with pytest.raises(QuestionFileError, match=r"unknown keys \['question'\]"):
        read_question_file(path, "dev questions", keys)
    assert read_question_file(path, "dev questions").top["question"] == []


@pytest.mark.parametrize(
    "text",
    [
        "questions:\n  - DEV01\n",
        "questions:\n  - [DEV01, q]\n",
        "questions: DEV01\n",
        "- {id: DEV01, question: q}\n",
        "as_of: '2026-09-30'\n",
    ],
)
def test_an_entry_or_file_that_is_not_a_mapping_is_refused(
    tmp_path: Path, text: str
) -> None:
    with pytest.raises(QuestionFileError, match=r"not a mapping|not a list"):
        read_question_file(_write(tmp_path, text), "dev questions")


@pytest.mark.parametrize(
    "entry",
    [
        "{id: 6, question: q}",
        "{id: DEV01}",
        "{question: q}",
        "{id: DEV01, question: 7}",
    ],
)
def test_an_entry_needs_a_text_id_and_question(tmp_path: Path, entry: str) -> None:
    path = _write(tmp_path, f"questions:\n  - {entry}\n")
    with pytest.raises(QuestionFileError, match="question 1 needs a text id"):
        read_question_file(path, "dev questions")


@pytest.mark.parametrize("text", ["''", "'  ?! '"])
def test_a_question_with_no_text_is_refused(tmp_path: Path, text: str) -> None:
    path = _write(tmp_path, f"questions:\n  - {{id: DEV01, question: {text}}}\n")
    with pytest.raises(QuestionFileError, match="question DEV01 has no question text"):
        read_question_file(path, "dev questions")


def test_a_missing_file_is_refused(tmp_path: Path) -> None:
    with pytest.raises(QuestionFileError, match="cannot read the dev questions") as e:
        read_question_file(tmp_path / "dev.yaml", "dev questions")
    assert isinstance(e.value.__cause__, FileNotFoundError)


def test_a_file_that_is_not_utf8_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "dev.yaml"
    path.write_bytes(b"questions:\n  - {id: DEV01, question: \xff\xfe}\n")
    with pytest.raises(QuestionFileError, match="cannot read the dev questions") as e:
        read_question_file(path, "dev questions")
    assert isinstance(e.value.__cause__, UnicodeDecodeError)


def test_invalid_yaml_is_refused(tmp_path: Path) -> None:
    with pytest.raises(QuestionFileError, match="is not valid YAML"):
        read_question_file(_write(tmp_path, "questions: [\n"), "dev questions")


def test_question_key_folds_case_space_and_punctuation() -> None:
    assert question_key("  Which DC?\n  Ships  FIRST ?! ") == "which dc ships first"
    fullwidth = "\uff37\uff48\uff49\uff43\uff48\u3000\uff24\uff23\uff1f"
    assert question_key(fullwidth) == "which dc"


def _upper_layer_imports(path: Path) -> list[str]:
    """The pharma_eval and pharma_data imports in one module."""
    found = []
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module]
        else:
            continue
        found += [n for n in names if n.split(".")[0] in UPPER_LAYERS]
    return found


def test_pharma_semantic_imports_no_upper_layer() -> None:
    modules = sorted(SEMANTIC_SRC.rglob("*.py"))
    assert len(modules) > 10
    bad = {
        str(m.relative_to(SEMANTIC_SRC)): names
        for m in modules
        if (names := _upper_layer_imports(m))
    }
    assert bad == {}, "pharma_semantic must not import pharma_eval or pharma_data"
