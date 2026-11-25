"""Seeded blind review sampling and reviewer score files."""

from __future__ import annotations

import csv
import random
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import RunRecord
from pharma_eval.scoring.scores import _human_score, read_human

HUMAN_SAMPLE = "human_review.csv"
HUMAN_SAMPLE_KEY = "human_review_key.csv"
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


def _write_csv(path: Path, header: Sequence[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(header))
        writer.writeheader()
        writer.writerows(rows)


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
    return {
        run_ids[r["review_id"]]: _human_score(r["human_score"], path, r["review_id"])
        for r in rows
    }
