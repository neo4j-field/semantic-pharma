"""Scan the layer side of the tree for text from the scored questions and keys.

Usage: uv run python scripts/b2/leak_scan.py --schemas <folder> < /dev/null

The folder holds one <qid>.yaml question file per question, in the --schemas
layout the scorer reads. A question with set: eval is scored. Its texts are its
question, its reading and each multi-word text key. Its terms are those exact
texts and their 6-word shingles. A single value, such as one number, one code
or one word, is not a term.

The public side is every set: dev question in the folder and the PUBLIC docs:
the business spec, the data dictionary and the author examples. A term that
also appears there is not a leak.

The scan reads every file git ls-files tracks under SCANNED. That is semantic/,
which holds the knowledge inputs, both layers' compiled outputs, the certified
SQL and the parity list, plus the agent prompts and the tool definitions.

It prints one sorted `<qid> <path>` line per hit and nothing else, never a term.
It exits 0 with no hit, 1 with any hit and 2 when it cannot run, such as a
missing or unreadable folder or file. The exit 2 message names the path only.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path
from typing import Literal

import yaml
from pydantic import Field, ValidationError

from pharma_eval.scoring.answer_schema import AnswerSchema
from pharma_eval.scoring.holdout_audit import _holds, _leaves, _shingles

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = tuple(
    ROOT / "docs" / "b2" / name
    for name in ("business-spec.md", "data-dictionary.md", "author-examples.md")
)
SCANNED = (
    "semantic/",
    "src/pharma_eval/agent/prompts.py",
    "src/pharma_semantic/shared/tool_contract.py",
    "contracts/tools.md",
)

Shingle = tuple[str, ...]


class QuestionFile(AnswerSchema):
    """The scorer's question file model, with the fields the scan reads."""

    set_: Literal["dev", "eval"] = Field(alias="set")
    question: str
    reading: str


class CannotRunError(Exception):
    """The scan cannot run. It names the path only."""

    def __init__(self, path: Path) -> None:
        super().__init__(path)
        self.path = path


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CannotRunError(path) from exc


def _load(path: Path) -> QuestionFile:
    try:
        return QuestionFile.model_validate(yaml.safe_load(_read(path)))
    except (yaml.YAMLError, ValidationError) as exc:
        raise CannotRunError(path) from exc


def _texts(q: QuestionFile) -> list[str]:
    keys = [v for fact in q.answer_schema for v in _leaves(fact.key)]
    texts = (t.strip() for t in (q.question, q.reading, *keys))
    return [t for t in texts if len(t.split()) > 1]


def _tracked() -> list[str]:
    try:
        listed = subprocess.run(
            ["git", "ls-files", "-z", "--", *SCANNED],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise CannotRunError(ROOT) from exc
    return sorted(filter(None, listed.split("\0")))


def hits(folder: Path) -> list[str]:
    """The sorted `<qid> <path>` line of each scanned file that holds a term."""
    files = {p.stem: _load(p) for p in sorted(folder.glob("*.yaml"))}
    scored = {qid: _texts(q) for qid, q in files.items() if q.set_ == "eval"}
    if not folder.is_dir() or not scored:
        raise CannotRunError(folder)
    dev = [t for q in files.values() if q.set_ == "dev" for t in _texts(q)]
    public = [*dev, *(_read(path) for path in PUBLIC)]
    public_shingles = set[Shingle]().union(*map(_shingles, public))
    terms = {
        qid: (
            [t for t in texts if not any(_holds(p, t) for p in public)],
            set[Shingle]().union(*map(_shingles, texts)) - public_shingles,
        )
        for qid, texts in scored.items()
    }
    found = []
    for rel in _tracked():
        text = _read(ROOT / rel)
        shingles = _shingles(text)
        found += [
            f"{qid} {rel}"
            for qid, (exact, held) in terms.items()
            if held & shingles or any(_holds(text, t) for t in exact)
        ]
    return sorted(found)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Scan the layers for scored text.")
    parser.add_argument("--schemas", type=Path, required=True)
    folder = parser.parse_args(argv).schemas
    try:
        found = hits(folder)
    except CannotRunError as exc:
        print(f"cannot run: {exc.path}", file=sys.stderr)
        return 2
    if found:
        print("\n".join(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
