"""Load evaluation inputs and the settings recorded with each run."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import Question, load_questions
from pharma_eval.records import RunRecord, read_runs
from pharma_eval.scoring.auditor import load_transcript
from pharma_eval.scoring.replay import load_key_with_manifest
from pharma_eval.scoring.scores import latest_runs
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

DEFAULT_HOLDOUT_QUESTIONS = Path("eval/questions/holdout.yaml")
DEFAULT_HOLDOUT_KEY = Path("eval/golden/holdout_answers.json")


def _questions(paths: Sequence[Path]) -> dict[str, Question]:
    out: dict[str, Question] = {}
    for path in paths:
        for question in load_questions(path).questions:
            out[question.id] = question
    return out


def _runs(results_dir: Path) -> list[RunRecord]:
    path = results_dir / "runs.jsonl"
    if not path.exists():
        raise ConfigError(f"{path} does not exist")
    return latest_runs(read_runs(path))


def _key(path: Path) -> tuple[dict[str, Any], str | None]:
    if not path.exists():
        raise ConfigError(f"answer key {path} does not exist")
    return load_key_with_manifest(path)


def _holdout_path(args: argparse.Namespace) -> Path | None:
    """--holdout-key, or eval/golden/holdout_answers.json when that file exists."""
    path: Path | None = args.holdout_key
    if path is None and DEFAULT_HOLDOUT_KEY.exists():
        return DEFAULT_HOLDOUT_KEY
    return path


def key_files(args: argparse.Namespace) -> str:
    """The answer key files _keys reads, for an error message."""
    holdout = _holdout_path(args)
    return str(args.key) if holdout is None else f"{args.key} or {holdout}"


def _keys(args: argparse.Namespace, records: Sequence[RunRecord]) -> dict[str, Any]:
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
    holdout_path = _holdout_path(args)
    if holdout_path is None:
        return key
    holdout, holdout_hash = _key(holdout_path)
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


def _run_resources(results_dir: Path, record: RunRecord) -> ResourceNames:
    path = results_dir / record.transcript_path
    if not path.is_file():
        return DEFAULT_NAMES
    settings = load_transcript(path).get("catalog_settings")
    return ResourceNames.from_env(settings) if settings else DEFAULT_NAMES
