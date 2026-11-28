"""B2 headline report: the primary metric, the paired gaps and the w_answerable table.

All scored questions form one set. The report never reads the holdout column. A
question's score for an arm is the mean ``strict`` over its runs, so each question
has equal weight. A run flagged F1 counts as 0, as the scorer wrote it, and no run
is dropped.

Every range is a percentile bootstrap over questions. A resample draws questions
with replacement and keeps a question's runs together. Each table draws its
resamples from the same seed, so table 2 pairs every gap on the same resamples.

Table 2 tests D minus W, N minus W and D minus N. The two-sided p is
2 x min(share of resamples <= 0, share >= 0), capped at 1. Holm's step-down adjusts
the three at a family alpha of 0.05. H1 passes for a layer arm when its Holm test
passes and its gap is above 0. H2 names one of four outcomes from its Holm test and
its 90% range against the margin of plus or minus 0.10. Table 3 repeats the H1 gaps
on the questions whose question file says ``w_answerable: true``. It is descriptive
and outside Holm's correction.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from pharma_eval.agent.config import ConfigError
from pharma_eval.records import Arm

N_BOOT = 10_000
SEED = 298_895_000
ALPHA = 0.05
H2_MARGIN = 0.10
COMPARISONS = (
    (Arm.DATABRICKS, Arm.WAREHOUSE),
    (Arm.NEO4J, Arm.WAREHOUSE),
    (Arm.DATABRICKS, Arm.NEO4J),
)
NO_KNOWLEDGE_ARM = (
    "B2 has no knowledge-only arm. So a layer win over arm W mixes access to the "
    "knowledge with the platform that delivers it."
)
FLOOR = (
    "Knowledge gaps for scored questions were never fixed after authoring, so layer "
    "scores are a floor on what a tuned layer would reach."
)


@dataclass(frozen=True)
class Estimate:
    mean: float
    low: float
    high: float

    def cell(self) -> str:
        return f"{self.mean:.3f} [{self.low:.3f}, {self.high:.3f}]"


def _boots(values: np.ndarray) -> np.ndarray:
    """The mean of each resample of ``values``, from the fixed seed."""
    rng = np.random.default_rng(SEED)
    idx = rng.integers(0, values.size, size=(N_BOOT, values.size))
    means: np.ndarray = values[idx].mean(axis=1)
    return means


def _estimate(values: np.ndarray, boots: np.ndarray, level: float = 0.95) -> Estimate:
    low, high = np.quantile(boots, [(1 - level) / 2, (1 + level) / 2])
    return Estimate(float(values.mean()), float(low), float(high))


def p_value(boots: np.ndarray) -> float:
    """Two-sided: a resample gap of exactly 0 counts on both sides."""
    return min(1.0, 2 * min(float(np.mean(boots <= 0)), float(np.mean(boots >= 0))))


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm's step-down adjusted p-values, in the input order."""
    m = len(pvalues)
    adjusted = [0.0] * m
    running = 0.0
    for rank, i in enumerate(sorted(range(m), key=pvalues.__getitem__)):
        running = max(running, min(1.0, (m - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def h2_outcome(holm_passes: bool, low: float, high: float) -> str:
    """One of the four fixed H2 outcomes, from the Holm test and the 90% range."""
    inside = low >= -H2_MARGIN and high <= H2_MARGIN
    if holm_passes:
        return "different but within the margin" if inside else "different"
    return "equivalent" if inside else "inconclusive"


def is_true(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


class _Tags(BaseModel):
    model_config = ConfigDict(strict=True)

    w_answerable: bool


def w_answerable_tags(folder: Path, qids: Iterable[str]) -> dict[str, bool]:
    """The ``w_answerable`` tag of each question, from ``<folder>/<qid>.yaml``."""
    tags = {}
    for qid in sorted(qids):
        path = folder / f"{qid}.yaml"
        if not path.is_file():
            raise ConfigError(f"question {qid} has no file in {folder}")
        try:
            tags[qid] = _Tags.model_validate(
                yaml.safe_load(path.read_text())
            ).w_answerable
        except ValidationError:
            raise ConfigError(
                f"{path}: w_answerable is missing or not a bool"
            ) from None
    return tags


def _question_means(
    rows: Sequence[Mapping[str, str]],
) -> tuple[list[str], dict[Arm, np.ndarray]]:
    """The question ids and, per arm, each question's mean strict in that order."""
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        try:
            groups[row["agent"], row["question"]].append(float(row["strict"]))
        except ValueError:
            raise ConfigError(f"run {row['run_id']} has no strict score") from None
    questions = sorted({q for _, q in groups})
    missing = [f"{a}/{q}" for a in Arm for q in questions if (a, q) not in groups]
    if missing:
        raise ConfigError(f"no scored run for arm/question {missing}")
    means = {a: np.array([np.mean(groups[a, q]) for q in questions]) for a in Arm}
    return questions, means


def _wtl(gap: np.ndarray) -> list[int]:
    """Questions won, tied and lost. A tie is an equal per-question mean."""
    return [int((gap > 0).sum()), int((gap == 0).sum()), int((gap < 0).sum())]


def _table(header: Sequence[str], body: Sequence[Sequence[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return lines


def build_report(
    rows: Sequence[Mapping[str, str]], w_answerable: Mapping[str, bool], *, title: str
) -> str:
    """Markdown tables 1 to 3 from scores.csv rows and each question's tag."""
    questions, means = _question_means(rows)
    runs = Counter(row["agent"] for row in rows)
    lines = [f"# {title}", "", "## Disclosures", "", NO_KNOWLEDGE_ARM, "", FLOOR, ""]
    lines.append(
        f"Every table covers the {len(questions)} scored questions. Ranges are 95% "
        f"percentile bootstrap ranges over questions, with {N_BOOT} resamples and "
        f"seed {SEED}."
    )
    lines += ["", "## Table 1: primary metric", ""]
    body: list[list[Any]] = []
    for arm in Arm:
        cell = _estimate(means[arm], _boots(means[arm])).cell()
        body.append([arm, len(questions), runs[arm], cell])
    lines += _table(["arm", "questions", "runs", "strict [95% range]"], body)
    gaps = {f"{a} - {b}": means[a] - means[b] for a, b in COMPARISONS}
    boots = {name: _boots(gap) for name, gap in gaps.items()}
    raw = {name: p_value(b) for name, b in boots.items()}
    adjusted = dict(zip(gaps, holm(list(raw.values())), strict=True))
    passes = {name: p < ALPHA for name, p in adjusted.items()}
    lines += ["", "## Table 2: paired gaps", ""]
    body = [
        [
            name,
            _estimate(gap, boots[name]).cell(),
            f"{raw[name]:.4f}",
            f"{adjusted[name]:.4f}",
            "pass" if passes[name] else "fail",
            *_wtl(gap),
        ]
        for name, gap in gaps.items()
    ]
    header = ["gap", "mean [95% range]", "p", "Holm p", "Holm test"]
    lines += _table([*header, "win", "tie", "loss"], body)
    lines.append("")
    h1_names = list(gaps)[:2]
    for name in h1_names:
        passed = passes[name] and gaps[name].mean() > 0
        lines.append(f"H1, {name}: {'passes' if passed else 'fails'}.")
    h2 = list(gaps)[2]
    r90 = _estimate(gaps[h2], boots[h2], level=0.90)
    lines.append(
        f'H2, {h2}: "{h2_outcome(passes[h2], r90.low, r90.high)}". The 90% range is '
        f"[{r90.low:.3f}, {r90.high:.3f}], against the margin of plus or minus "
        f"{H2_MARGIN:.2f}."
        + (f" Arm {'D' if gaps[h2].mean() > 0 else 'N'} leads." if passes[h2] else "")
    )
    tagged = np.array([w_answerable[q] for q in questions])
    lines += ["", "## Table 3: H1 on the w_answerable questions", ""]
    lines.append(
        f"The {int(tagged.sum())} questions whose question file says "
        "`w_answerable: true`. This table is descriptive and outside Holm's correction."
    )
    lines.append("")
    body = []
    for name in h1_names:
        gap = gaps[name][tagged]
        cell = _estimate(gap, _boots(gap)).cell()
        body.append([name, int(tagged.sum()), cell, *_wtl(gap)])
    lines += _table(
        ["gap", "questions", "mean [95% range]", "win", "tie", "loss"], body
    )
    return "\n".join(lines) + "\n"
