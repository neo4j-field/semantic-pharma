"""Report generator: per-arm and per-category tables with bootstrap intervals.

Every mean weighs each question equally: it is the mean of per-question means. The
bootstrap resamples questions with replacement and keeps all replicates of a drawn
question together, so the interval reflects question-to-question variation. Arm
differences are paired by question. Runs with an infra failure are counted and left
out of every score statistic. Completed runs with no score are listed by name and
left out too.

Holdout runs never enter an eval table. The score tables and the governance and cost
table come once for eval runs and once for holdout runs, and the drift and context
window tables count eval runs only. The infra failure, unscored run, fairness flag
and human review agreement tables cover both sets. The unscored run and fairness
flag tables have a holdout column.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from pharma_eval.records import CONTEXT_TOO_LONG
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


def unscored(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Completed runs with no checker, grader or human score."""
    return [
        r for r in rows if r.get("verdict") != INFRA_VERDICT and r.get("score") == ""
    ]


def split_replicates(
    replicates: Sequence[int],
) -> tuple[set[int], set[int], set[int]]:
    """Early half, late half and the left-out middle of the replicate numbers.

    Replicate numbers sort ascending. With an even count the lower half is early and
    the upper half is late. With an odd count the middle replicate goes in neither
    half, so both halves have the same size: with replicates 1 to 5, early is 1 and
    2, late is 4 and 5, and 3 is left out. The report names the left-out replicate.
    """
    ordered = sorted(set(replicates))
    half = len(ordered) // 2
    early = set(ordered[:half])
    late = set(ordered[len(ordered) - half :])
    return early, late, set(ordered) - early - late


def _is_true(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes"}


def _float(value: Any) -> float:
    return float(value) if str(value).strip() else 0.0


def _table(header: Sequence[str], body: Sequence[Sequence[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return lines


def _context_section(ok: Sequence[dict[str, Any]], arms: Sequence[str]) -> list[str]:
    """Runs that ended because the conversation no longer fit the context window,
    out of the scored eval runs."""
    lines = ["", "## Runs that outgrew the context window", ""]
    lines.append(
        "These runs ended when the conversation no longer fit the model's context "
        "window. Each scores 0 unless a reviewer gave it a human score. Only eval "
        "questions count; infra failures and holdout runs are left out."
    )
    lines.append("")
    eval_rows = [r for r in ok if not _is_true(r.get("holdout"))]
    body = []
    for arm in arms:
        mine = [r for r in eval_rows if r["agent"] == arm]
        too_long = sum(1 for r in mine if r.get("verdict") == CONTEXT_TOO_LONG)
        body.append([arm, len(mine), too_long])
    return lines + _table(["arm", "eval runs", "context too long"], body)


def _drift_section(
    ok: Sequence[dict[str, Any]], arms: Sequence[str], *, n_boot: int, seed: int
) -> list[str]:
    """Early against late replicates, on eval questions only."""
    lines = ["", "## Early and late replicates", ""]
    lines.append(
        "Early runs are replicates in the lower half and late runs are replicates in "
        "the upper half. A gap in arm D can show Genie Ontology drift. Only eval "
        "questions count; holdout runs are left out."
    )
    eval_rows = [r for r in ok if not _is_true(r.get("holdout"))]
    early_set, late_set, middle = split_replicates(
        [int(_float(r["replicate"])) for r in eval_rows]
    )
    if middle:
        names = ", ".join(str(m) for m in sorted(middle))
        lines.append(
            f"The replicate count is odd, so replicate {names} sits in neither half."
        )
    lines.append("")
    drift_body = []
    for arm in arms:
        mine = [r for r in eval_rows if r["agent"] == arm]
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
    return [*lines, *_table(["arm", "early", "late", "late - early"], drift_body)]


def _unscored_section(rows: Sequence[dict[str, Any]]) -> list[str]:
    lines = ["", "## Unscored runs", ""]
    missing = unscored(rows)
    if not missing:
        return [*lines, "Every completed run has a score."]
    lines.append(
        f"{len(missing)} completed runs have no checker, grader or human score. They "
        "are left out of every score statistic."
    )
    body = [
        [r.get("run_id", ""), r["agent"], r["question"], r.get("holdout", "")]
        for r in sorted(missing, key=lambda r: str(r.get("run_id", "")))
    ]
    return [*lines, "", *_table(["run", "arm", "question", "holdout"], body)]


def _fairness_section(
    rows: Sequence[dict[str, Any]], audits: Mapping[str, dict[str, Any]]
) -> list[str]:
    """Runs whose audit.jsonl row carries flags, one table row per run."""
    lines = ["", "## Fairness flags", ""]
    lines.append(
        "Arms W and N may not use the semantic layer. run_sql refuses their "
        "statements that name pharma_semantic, read information_schema or the "
        "system catalog, call IDENTIFIER(...) or TABLE_CHANGES(...), or run SHOW or "
        "DESCRIBE. The auditor flags each one, so a flag usually marks a refused "
        "attempt. A flag does not change a score. Each flagged run is reviewed by "
        "hand and disclosed."
    )
    by_run = {r.get("run_id", ""): r for r in rows}
    body = []
    for run_id in sorted(audits):
        flags = audits[run_id].get("flags") or []
        if not flags:
            continue
        row = by_run.get(run_id, {})
        what = "; ".join(
            f"call {f.get('call_index')} {f.get('tool')}: {f.get('what')}"
            for f in flags
        )
        body.append(
            [
                run_id,
                row.get("agent", audits[run_id].get("arm", "")),
                row.get("question", ""),
                row.get("holdout", ""),
                len(flags),
                what,
            ]
        )
    if not body:
        return [*lines, "", "No run was flagged."]
    header = ["run", "arm", "question", "holdout", "flags", "what"]
    return [*lines, "", *_table(header, body)]


def _score_or_none(value: Any) -> float | None:
    text = "" if value is None else str(value).strip()
    return float(text) if text else None


def _agreement_section(
    rows: Sequence[dict[str, Any]], forced: Collection[str] | None
) -> list[str]:
    """Exact agreement on the 0, 0.5, 1 scale between the human and each scorer.

    Only the random draw enters the agreement figures. The runs in ``forced``
    joined the sample by the Q12 rule, so they are listed on their own. None means
    no key file was found, so every reviewed run counts as drawn."""
    lines = ["", "## Human review agreement", ""]
    all_reviewed = [
        r
        for r in rows
        if r.get("verdict") != INFRA_VERDICT
        and _score_or_none(r.get("human_score")) is not None
    ]
    if not all_reviewed:
        return [*lines, "No run has a human score yet."]
    ruled_ids: Collection[str] = frozenset() if forced is None else forced
    reviewed = [r for r in all_reviewed if r.get("run_id") not in ruled_ids]
    ruled = [r for r in all_reviewed if r.get("run_id") in ruled_ids]
    lines.append(
        f"{len(reviewed)} runs of the random draw have a human score. Agreement "
        "means the same score on the 0, 0.5, 1 scale. Runs the other scorer did not "
        "score are left out."
    )
    if forced is None:
        lines += [
            "",
            "No human_review_key.csv was found, so every reviewed run counts as part "
            "of the random draw.",
        ]
    body = []
    for label, column in (
        ("checker", "deterministic_score"),
        ("grader", "grader_score"),
    ):
        compared = [
            (human, other)
            for r in reviewed
            if (human := _score_or_none(r["human_score"])) is not None
            and (other := _score_or_none(r.get(column))) is not None
        ]
        agree = sum(1 for human, other in compared if human == other)
        rate = f"{agree / len(compared):.3f}" if compared else "n/a"
        body.append([f"human vs {label}", len(compared), agree, rate])
    lines += ["", *_table(["comparison", "runs", "agree", "rate"], body)]
    if ruled:
        lines += [
            "",
            f"{len(ruled)} more runs joined the sample by the Q12 rule, not by the "
            "random draw. They are left out of the figures above:",
            "",
        ]
        lines += _table(
            ["run", "question", "arm", "human", "checker", "grader"],
            [
                [
                    r["run_id"],
                    r["question"],
                    r["agent"],
                    r["human_score"],
                    r.get("deterministic_score") or "",
                    r.get("grader_score") or "",
                ]
                for r in sorted(ruled, key=lambda r: r["run_id"])
            ],
        )
    return lines


def _governance_table(
    completed: Sequence[dict[str, Any]], arms: Sequence[str]
) -> list[str]:
    gov_body = []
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
    return _table(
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


def _governance_section(
    rows: Sequence[dict[str, Any]], arms: Sequence[str]
) -> list[str]:
    """Governance and cost over completed runs, once for eval and once for holdout
    runs, so a holdout run's violations stay apart from the eval runs'."""
    lines = ["", "## Governance and cost", ""]
    lines.append(
        "Completed runs only. Eval and holdout runs are counted apart, and each "
        "table appears only when the batch has runs of that kind."
    )
    completed = [r for r in rows if r.get("verdict") != INFRA_VERDICT]
    if not completed:
        return [*lines, "", "No completed runs."]
    holdout_runs = [r for r in completed if _is_true(r.get("holdout"))]
    eval_runs = [r for r in completed if not _is_true(r.get("holdout"))]
    if eval_runs:
        lines += ["", "Eval questions:", ""]
        lines += _governance_table(eval_runs, arms)
    if holdout_runs:
        lines += ["", "Holdout questions:", ""]
        lines += _governance_table(holdout_runs, arms)
    return lines


def build_report(
    rows: Sequence[dict[str, Any]],
    *,
    title: str = "Eval report",
    n_boot: int = DEFAULT_BOOTSTRAP,
    seed: int = 0,
    infra_attempts: dict[str, int] | None = None,
    audits: Mapping[str, dict[str, Any]] | None = None,
    forced: Collection[str] | None = frozenset(),
) -> str:
    """Markdown report. ``infra_attempts`` counts every failed attempt per arm,
    including attempts that a later re-run replaced. ``audits`` maps run id to its
    audit.jsonl row; the rows with flags fill the fairness section. ``forced``
    holds the run ids the Q12 rule added to the human review sample, or None when
    no key file was found."""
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
    lines += _governance_section(rows, arms)
    lines += _drift_section(ok, arms, n_boot=n_boot, seed=seed)
    lines += ["", "## Infra failures", ""]
    lines.append(
        "This table covers eval and holdout runs together. An infra failure has no "
        "score, so it enters no score table."
    )
    lines.append("")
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
    lines += _context_section(ok, arms)
    lines += _unscored_section(rows)
    lines += _fairness_section(rows, audits or {})
    lines += _agreement_section(rows, forced)
    return "\n".join(lines) + "\n"
