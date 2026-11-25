"""Replay the original experiment 1 runs through the new scorers.

The checker replay is free and offline. The grader replay calls the API once per run,
so it only runs when asked on the command line.

Original agent A was the warehouse-only agent and maps to arm W. Original agent B
used the Neo4j knowledge layer and maps to arm N.
"""

from __future__ import annotations

import csv
import json
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from pharma_eval.agent.config import ConfigError
from pharma_eval.questions import QuestionSet
from pharma_eval.scoring.checker import CheckInput, CheckResult, check
from pharma_eval.scoring.grader import Grader, GradeResult

ORIGINAL_TO_ARM = {"A": "W", "B": "N"}


@dataclass(frozen=True)
class OriginalRun:
    question_id: str
    agent: str
    run_id: str
    score: float
    answer: str
    executed_sql: list[str]


def load_answer_key(path: Path) -> dict[str, Any]:
    """Question id to its answer object, from a golden_answers.json file."""
    answers, _ = load_key_with_manifest(path)
    return answers


class _KeyEntry(BaseModel):
    """One answer key entry. answer may be null; run_facts refuses that."""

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


def load_original_runs(original_dir: Path) -> list[OriginalRun]:
    runs = []
    with (original_dir / "scores.csv").open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            raw = original_dir / row["raw"]
            data = json.loads(raw.with_suffix(".json").read_text(encoding="utf-8"))
            runs.append(
                OriginalRun(
                    question_id=row["question"],
                    agent=row["agent"],
                    run_id=row["run_id"],
                    score=float(row["score"]),
                    answer=data["answer"],
                    executed_sql=[s["sql"] for s in data.get("sql", [])],
                )
            )
    return runs


@dataclass
class ReplayRow:
    run: OriginalRun
    new_score: float
    detail: str = ""


@dataclass
class ReplayReport:
    rows: list[ReplayRow] = field(default_factory=list)

    @property
    def exact(self) -> int:
        return sum(1 for r in self.rows if r.new_score == r.run.score)

    @property
    def mae(self) -> float:
        if not self.rows:
            return 0.0
        return sum(abs(r.new_score - r.run.score) for r in self.rows) / len(self.rows)

    def by_question(self) -> dict[str, list[ReplayRow]]:
        out: dict[str, list[ReplayRow]] = defaultdict(list)
        for row in self.rows:
            out[row.run.question_id].append(row)
        return dict(sorted(out.items(), key=lambda kv: int(kv[0].lstrip("Q"))))

    def arm_means(self) -> dict[str, tuple[float, float]]:
        sums: dict[str, list[tuple[float, float]]] = defaultdict(list)
        for row in self.rows:
            arm = ORIGINAL_TO_ARM.get(row.run.agent, row.run.agent)
            sums[arm].append((row.run.score, row.new_score))
        return {
            arm: (
                sum(o for o, _ in pairs) / len(pairs),
                sum(n for _, n in pairs) / len(pairs),
            )
            for arm, pairs in sorted(sums.items())
        }

    def format(self, title: str) -> str:
        lines = [
            f"{title}: {self.exact}/{len(self.rows)} runs match the original score "
            f"exactly, mean absolute difference {self.mae:.3f}",
            "",
            "question  agent  original -> new",
        ]
        for qid, rows in self.by_question().items():
            for agent in sorted({r.run.agent for r in rows}):
                mine = [r for r in rows if r.run.agent == agent]
                orig = " ".join(f"{r.run.score:g}" for r in mine)
                new = " ".join(f"{r.new_score:g}" for r in mine)
                flag = "" if orig == new else "  differs"
                lines.append(f"{qid:<9} {agent:<6} {orig} -> {new}{flag}")
        lines.append("")
        for arm, (orig_mean, new_mean) in self.arm_means().items():
            lines.append(
                f"arm {arm} mean: original {orig_mean:.3f}, new {new_mean:.3f}"
            )
        mismatches = [r for r in self.rows if r.new_score != r.run.score and r.detail]
        if mismatches:
            lines += ["", "differences:"]
            lines += [
                f"  {r.run.question_id} {r.run.agent} {r.run.run_id}: {r.detail}"
                for r in mismatches
            ]
        return "\n".join(lines)


def replay_checker(
    original_dir: Path, questions: QuestionSet, key: dict[str, Any]
) -> ReplayReport:
    report = ReplayReport()
    for run in load_original_runs(original_dir):
        question = questions.by_id(run.question_id)
        if question.checker is None:
            continue
        result: CheckResult = check(
            question.checker,
            CheckInput(run.answer, key[run.question_id], run.executed_sql),
        )
        report.rows.append(
            ReplayRow(run, result.score, "failed: " + "; ".join(result.failed()))
        )
    return report


def replay_grader(
    original_dir: Path,
    questions: QuestionSet,
    key: dict[str, Any],
    grader: Grader,
    on_grade: Callable[[OriginalRun, GradeResult], None] | None = None,
) -> ReplayReport:
    """Re-grade every original run with the ported grader. Calls the API."""
    report = ReplayReport()
    for run in load_original_runs(original_dir):
        question = questions.by_id(run.question_id)
        result = grader.grade(
            question.question, question.check, key[run.question_id], run.answer
        )
        if on_grade is not None:
            on_grade(run, result)
        report.rows.append(ReplayRow(run, result.score, result.rationale[:200]))
    return report
