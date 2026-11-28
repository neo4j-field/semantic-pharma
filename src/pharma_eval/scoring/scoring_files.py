"""Load evaluation inputs and the settings recorded with each run."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import Question, load_questions
from pharma_eval.records import RunRecord, read_runs
from pharma_eval.scoring.answer_schema import AnswerSchema, load_answer_schema
from pharma_eval.scoring.auditor import load_transcript
from pharma_eval.scoring.route import RouteKey, load_route_key
from pharma_eval.scoring.scores import latest_runs
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

DEFAULT_HOLDOUT_QUESTIONS = Path("eval/questions/holdout.yaml")
DEFAULT_HOLDOUT_KEY = Path("eval/golden/holdout_answers.json")


def questions(paths: Sequence[Path]) -> dict[str, Question]:
    out: dict[str, Question] = {}
    for path in paths:
        for question in load_questions(path).questions:
            out[question.id] = question
    return out


def runs(results_dir: Path) -> list[RunRecord]:
    path = results_dir / "runs.jsonl"
    if not path.exists():
        raise ConfigError(f"{path} does not exist")
    return latest_runs(read_runs(path))


class _KeyEntry(BaseModel):
    """One answer key entry. answer may be null."""

    model_config = ConfigDict(frozen=True)

    answer: Any


class _KeyDocument(BaseModel):
    """A golden_answers.json or holdout_answers.json document."""

    model_config = ConfigDict(frozen=True)

    answers: dict[str, _KeyEntry]
    manifest_hash: str | None = None


def _key_error(path: Path, exc: ValidationError) -> ConfigError:
    """A ConfigError built from each error's loc only. str(exc) quotes the input,
    which holds key values."""
    qids, fields = set(), set()
    for error in exc.errors():
        loc = error["loc"]
        if len(loc) > 1 and loc[0] == "answers":
            qids.add(str(loc[1]))
        else:
            fields.add(".".join(map(str, loc)) or "document")
    parts = []
    if qids:
        parts.append(
            f"answer key entries {sorted(qids)} are not valid; each entry must be "
            "an object with an answer field"
        )
    if fields:
        parts.append(f"answer key fields {sorted(fields)} are missing or not valid")
    return ConfigError(f"{path} {'; '.join(parts)}")


def load_key_with_manifest(path: Path) -> tuple[dict[str, Any], str | None]:
    """Load the answer key and its dataset hash from the same document."""
    try:
        document = _KeyDocument.model_validate_json(path.read_text(encoding="utf-8"))
    except ValidationError as exc:
        raise _key_error(path, exc) from None
    answers = {qid: entry.answer for qid, entry in document.answers.items()}
    return answers, document.manifest_hash


def _key(path: Path) -> tuple[dict[str, Any], str | None]:
    if not path.exists():
        raise ConfigError(f"answer key {path} does not exist")
    return load_key_with_manifest(path)


def holdout_path(args: argparse.Namespace) -> Path | None:
    """--holdout-key, or eval/golden/holdout_answers.json when that file exists."""
    path: Path | None = args.holdout_key
    if path is None and DEFAULT_HOLDOUT_KEY.exists():
        return DEFAULT_HOLDOUT_KEY
    return path


def schemas(
    folder: Path, records: Sequence[RunRecord]
) -> dict[str, tuple[AnswerSchema, RouteKey | None]]:
    """The answer schema and route key of each run's question, from
    ``<folder>/<qid>.yaml``. A missing file names only run and question ids."""
    qids = sorted({r.question_id for r in records})
    missing = [q for q in qids if not (folder / f"{q}.yaml").is_file()]
    if missing:
        run_ids = sorted(r.run_id for r in records if r.question_id in missing)
        raise ConfigError(
            f"runs {run_ids} questions {missing} have no file in {folder}"
        )
    paths = {q: folder / f"{q}.yaml" for q in qids}
    return {q: (load_answer_schema(p), load_route_key(p)) for q, p in paths.items()}


@dataclass(frozen=True)
class AnswerKeys:
    """The merged key entries, and which question ids the holdout key holds."""

    entries: dict[str, Any]
    holdout_ids: frozenset[str]


def keys(args: argparse.Namespace, records: Sequence[RunRecord]) -> AnswerKeys:
    """The eval key merged with the holdout key.

    The eval key must match the dataset hash on pinned run records.
    The holdout key is ``--holdout-key``, or eval/golden/holdout_answers.json when
    that file exists. It must carry the eval key's manifest_hash and no eval
    question id.
    """
    key, eval_hash = _key(args.key)
    for record in records:
        # A harness dry run or an older unpinned record has no dataset to compare.
        if record.manifest_hash in ("dry-run", "unknown", eval_hash):
            continue
        raise ConfigError(
            f"{args.key} has manifest_hash {eval_hash!r}, but run {record.run_id} "
            f"records {record.manifest_hash!r}; use the answer key for that dataset"
        )
    holdout_file = holdout_path(args)
    if holdout_file is None:
        return AnswerKeys(key, frozenset())
    holdout, holdout_hash = _key(holdout_file)
    if holdout_hash != eval_hash:
        raise ConfigError(
            f"holdout key {holdout_file} has manifest_hash {holdout_hash}, "
            f"but eval key {args.key} has {eval_hash}"
        )
    shared = sorted(key.keys() & holdout.keys())
    if shared:
        raise ConfigError(f"holdout key {holdout_file} repeats eval questions {shared}")
    return AnswerKeys({**key, **holdout}, frozenset(holdout))


def _run_resources(results_dir: Path, record: RunRecord) -> ResourceNames:
    path = results_dir / record.transcript_path
    if not path.is_file():
        return DEFAULT_NAMES
    settings = load_transcript(path).get("catalog_settings")
    return ResourceNames.from_env(settings) if settings else DEFAULT_NAMES
