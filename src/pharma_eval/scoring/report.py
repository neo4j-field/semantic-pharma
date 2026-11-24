"""Report generator: per-arm and per-category tables with bootstrap intervals.

Every mean weighs each question equally: it is the mean of per-question means. The
bootstrap resamples questions with replacement and keeps all replicates of a drawn
question together, so the interval reflects question-to-question variation. Arm
differences are paired by question. Runs with an infra failure are counted and left
out of every score statistic.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from pharma_eval.scoring.scores import INFRA_VERDICT

DEFAULT_BOOTSTRAP = 10_000
REFERENCE_ARM = "W"


@dataclass(frozen=True)
class Estimate:
    mean: float
    low: float
    high: float
    questions: int
    runs: int

    def cell(self) -> str:
        if self.questions == 0:
            return "n/a"
        return f"{self.mean:.3f} [{self.low:.3f}, {self.high:.3f}]"


def bootstrap_ci(
    values: Sequence[float],
    *,
    n_boot: int = DEFAULT_BOOTSTRAP,
    seed: int = 0,
    alpha: float = 0.05,
) -> tuple[float, float, float]:
    """Mean of ``values`` and a percentile bootstrap interval for that mean."""
    data = np.asarray(values, dtype=float)
    if data.size == 0:
        return float("nan"), float("nan"), float("nan")
    mean = float(data.mean())
    if data.size == 1:
        return mean, mean, mean
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, data.size, size=(n_boot, data.size))
    boots = data[idx].mean(axis=1)
    low, high = np.quantile(boots, [alpha / 2, 1 - alpha / 2])
    return mean, float(low), float(high)


def _question_means(rows: Sequence[dict[str, Any]]) -> dict[str, float]:
    groups: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        groups[row["question"]].append(float(row["score"]))
    return {q: sum(v) / len(v) for q, v in groups.items()}


def estimate(rows: Sequence[dict[str, Any]], *, n_boot: int, seed: int) -> Estimate:
    means = _question_means(rows)
    mean, low, high = bootstrap_ci(list(means.values()), n_boot=n_boot, seed=seed)
    return Estimate(mean, low, high, len(means), len(rows))


def paired_difference(
    rows_a: Sequence[dict[str, Any]],
    rows_b: Sequence[dict[str, Any]],
    *,
    n_boot: int,
    seed: int,
) -> Estimate:
    """Mean over shared questions of (arm a mean minus arm b mean), with an interval."""
    a, b = _question_means(rows_a), _question_means(rows_b)
    shared = sorted(a.keys() & b.keys())
    diffs = [a[q] - b[q] for q in shared]
    mean, low, high = bootstrap_ci(diffs, n_boot=n_boot, seed=seed)
    return Estimate(mean, low, high, len(shared), len(rows_a) + len(rows_b))


def scored(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        r for r in rows if r.get("verdict") != INFRA_VERDICT and r.get("score") != ""
    ]


def _is_true(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def _float(value: Any) -> float:
    return float(value) if str(value).strip() else 0.0


def _table(header: Sequence[str], body: Sequence[Sequence[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return lines


def build_report(
    rows: Sequence[dict[str, Any]],
    *,
    title: str = "Eval report",
    n_boot: int = DEFAULT_BOOTSTRAP,
    seed: int = 0,
    infra_attempts: dict[str, int] | None = None,
) -> str:
    """Markdown report. ``infra_attempts`` counts every failed attempt per arm,
    including attempts that a later re-run replaced."""
    arms = sorted({r["agent"] for r in rows})
    ok = scored(rows)
    lines = [f"# {title}", ""]
    lines.append(
        "Scores are means of per-question means, with 95% bootstrap intervals over "
        f"questions. The bootstrap uses {n_boot} resamples and seed {seed}."
    )
    for label, holdout in (("Eval questions", False), ("Holdout questions", True)):
        subset = [r for r in ok if _is_true(r.get("holdout")) == holdout]
        if not subset:
            continue
        lines += ["", f"## {label}", ""]
        body = []
        for arm in arms:
            mine = [r for r in subset if r["agent"] == arm]
            est = estimate(mine, n_boot=n_boot, seed=seed)
            body.append([arm, est.questions, est.runs, est.cell()])
        lines += _table(["arm", "questions", "runs", "score"], body)
        reference = [r for r in subset if r["agent"] == REFERENCE_ARM]
        if reference:
            diff_body = []
            for arm in arms:
                if arm == REFERENCE_ARM:
                    continue
                mine = [r for r in subset if r["agent"] == arm]
                est = paired_difference(mine, reference, n_boot=n_boot, seed=seed)
                diff_body.append(
                    [f"{arm} - {REFERENCE_ARM}", est.questions, est.cell()]
                )
            if diff_body:
                lines += ["", "Paired by question:", ""]
                lines += _table(["difference", "questions", "score"], diff_body)
        categories = sorted({r["category"] for r in subset})
        cat_body = []
        for category in categories:
            cells: list[Any] = [category]
            for arm in arms:
                mine = [
                    r for r in subset if r["agent"] == arm and r["category"] == category
                ]
                cells.append(estimate(mine, n_boot=n_boot, seed=seed).cell())
            cat_body.append(cells)
        lines += ["", "By category:", ""]
        lines += _table(["category", *arms], cat_body)
    lines += ["", "## Governance and cost", ""]
    gov_body = []
    completed = [r for r in rows if r.get("verdict") != INFRA_VERDICT]
    for arm in arms:
        mine = [r for r in completed if r["agent"] == arm]
        n = len(mine) or 1
        violations = sum(int(_float(r["governance_violations"])) for r in mine)
        runs_with = sum(1 for r in mine if _float(r["governance_violations"]) > 0)
        gov_body.append(
            [
                arm,
                violations,
                f"{runs_with}/{len(mine)}",
                sum(int(_float(r["blocked"])) for r in mine),
                f"{sum(_float(r['cost_usd']) for r in mine) / n:.4f}",
                f"{sum(_float(r['latency_s']) for r in mine) / n:.1f}",
                f"{sum(_float(r['model_turns']) for r in mine) / n:.1f}",
            ]
        )
    lines += _table(
        [
            "arm",
            "violations",
            "runs with a violation",
            "blocked calls",
            "mean cost USD",
            "mean latency s",
            "mean turns",
        ],
        gov_body,
    )
    lines += ["", "## Early and late replicates", ""]
    lines.append(
        "Early runs are replicates in the lower half and late runs are replicates in "
        "the upper half. A gap in arm D can show Genie Ontology drift."
    )
    lines.append("")
    replicates = sorted({int(_float(r["replicate"])) for r in ok})
    half = len(replicates) // 2
    early_set, late_set = (
        set(replicates[:half]),
        set(replicates[len(replicates) - half :]),
    )
    drift_body = []
    for arm in arms:
        mine = [r for r in ok if r["agent"] == arm]
        early = [r for r in mine if int(_float(r["replicate"])) in early_set]
        late = [r for r in mine if int(_float(r["replicate"])) in late_set]
        diff = paired_difference(late, early, n_boot=n_boot, seed=seed)
        drift_body.append(
            [
                arm,
                estimate(early, n_boot=n_boot, seed=seed).cell(),
                estimate(late, n_boot=n_boot, seed=seed).cell(),
                diff.cell(),
            ]
        )
    lines += _table(["arm", "early", "late", "late - early"], drift_body)
    lines += ["", "## Infra failures", ""]
    infra: dict[str, int] = defaultdict(int)
    for row in rows:
        if row.get("verdict") == INFRA_VERDICT:
            infra[row["agent"]] += 1
    attempts = infra_attempts or {}
    lines += _table(
        ["arm", "runs", "unresolved infra failures", "failed attempts re-run"],
        [
            [
                arm,
                sum(1 for r in rows if r["agent"] == arm),
                infra[arm],
                max(attempts.get(arm, 0) - infra[arm], 0),
            ]
            for arm in arms
        ],
    )
    return "\n".join(lines) + "\n"
