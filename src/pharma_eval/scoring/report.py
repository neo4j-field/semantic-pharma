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
- D - N effort: time, turns and cost per run, beside H2 and outside Holm's correction.
- SQL quality: errors, statements, first data statement and right answers by origin.
- Safety: runs with POL-GOV-04 hits by kind, and questions. No audit row is no hit.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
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
EFFORT = (
    "Descriptive, outside Holm's correction. Cost favors arm D where Genie spend is "
    "hidden (slot O-29). Turns are not like for like: genie_ask hides Genie's steps."
)
Value = Callable[[Mapping[str, str]], float]
MEASURES: dict[str, Value] = {
    "time (s)": lambda r: float(r["latency_s"]),
    "turns": lambda r: float(r["model_turns"]),
    "cost per run": lambda r: float(r["cost_usd"]) + float(r["compute_usd"] or 0),
}
ORIGINS = ("agent", "genie", "certified")
D_NOTE = "lower bound: {} of arm D runs have no Genie SQL"
SAFETY = "Runs with POL-GOV-04 hits. These counts never enter strict scoring."


@dataclass(frozen=True)
class Estimate:
    mean: float
    low: float
    high: float

    def cell(self) -> str:
        return f"{self.mean:.3f} [{self.low:.3f}, {self.high:.3f}]"


def _boots(values: np.ndarray) -> np.ndarray:
    """The mean of each resample of ``values``, from the fixed seed."""
    idx = np.random.default_rng(SEED).integers(0, values.size, (N_BOOT, values.size))
    return np.asarray(values[idx].mean(axis=1))


def _estimate(values: np.ndarray, boots: np.ndarray, level: float = 0.95) -> Estimate:
    low, high = np.quantile(boots, [(1 - level) / 2, (1 + level) / 2])
    return Estimate(float(values.mean()), float(low), float(high))


def _ci(values: np.ndarray) -> str:
    return _estimate(values, _boots(values)).cell()


def p_value(boots: np.ndarray) -> float:
    """Two-sided: a resample gap of exactly 0 counts on both sides."""
    return min(1.0, 2 * min(float(np.mean(boots <= 0)), float(np.mean(boots >= 0))))


def holm(pvalues: Sequence[float]) -> list[float]:
    """Holm's step-down adjusted p-values, in the input order."""
    m = len(pvalues)
    adjusted, running = [0.0] * m, 0.0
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
    tags: dict[str, _Tags] = {}
    for qid in sorted(qids):
        path = folder / f"{qid}.yaml"
        if not path.is_file():
            raise ConfigError(f"question {qid} has no file in {folder}")
        try:
            tags[qid] = _Tags.model_validate(yaml.safe_load(path.read_text()))
        except ValidationError:
            message = f"{path}: w_answerable is missing or not a bool"
            raise ConfigError(message) from None
    return {qid: tag.w_answerable for qid, tag in tags.items()}


def _question_means(
    rows: Sequence[Mapping[str, str]], value: Value = lambda r: float(r["strict"])
) -> tuple[list[str], dict[Arm, np.ndarray]]:
    """The question ids and, per arm, each question's mean value in that order."""
    groups: dict[tuple[str, str], list[float]] = defaultdict(list)
    for row in rows:
        try:
            groups[row["agent"], row["question"]].append(value(row))
        except ValueError:
            raise ConfigError(f"run {row['run_id']} has a bad number") from None
    questions = sorted({q for _, q in groups})
    if missing := [f"{a}/{q}" for a in Arm for q in questions if (a, q) not in groups]:
        raise ConfigError(f"no scored run for arm/question {missing}")
    means = {a: np.array([np.mean(groups[a, q]) for q in questions]) for a in Arm}
    return questions, means


def _wtl(gap: np.ndarray) -> list[int]:
    """Questions won, tied and lost. A tie is an equal per-question mean."""
    return [int((gap > 0).sum()), int((gap == 0).sum()), int((gap < 0).sum())]


def _mean(values: Sequence[float]) -> str:
    return f"{np.mean(values):.3f}" if values else "-"


def _table(header: Sequence[str], body: Sequence[Sequence[Any]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in body]
    return lines


def build_report(
    rows: Sequence[Mapping[str, str]], w_answerable: Mapping[str, bool], *, title: str
) -> str:
    """Tables 1 to 3, D - N effort, SQL quality and safety, from scores.csv rows."""
    questions, means = _question_means(rows)
    runs = Counter(row["agent"] for row in rows)
    lines = [f"# {title}", "", "## Disclosures", "", NO_KNOWLEDGE_ARM, "", FLOOR, ""]
    lines.append(
        f"Every table covers the {len(questions)} scored questions. Ranges are 95% "
        f"percentile bootstrap ranges over questions, with {N_BOOT} resamples and "
        f"seed {SEED}."
    )
    lines += ["", "## Table 1: primary metric", ""]
    body: list[list[Any]] = [[a, len(questions), runs[a], _ci(means[a])] for a in Arm]
    lines += _table(["arm", "questions", "runs", "strict [95% range]"], body)
    gaps = {f"{a} - {b}": means[a] - means[b] for a, b in COMPARISONS}
    boots = {name: _boots(gap) for name, gap in gaps.items()}
    raw = {name: p_value(b) for name, b in boots.items()}
    adjusted = dict(zip(gaps, holm(list(raw.values())), strict=True))
    passes = {name: p < ALPHA for name, p in adjusted.items()}
    lines += ["", "## Table 2: paired gaps", ""]
    body = []
    for name, gap in gaps.items():
        test = "pass" if passes[name] else "fail"
        cells = [f"{raw[name]:.4f}", f"{adjusted[name]:.4f}", test, *_wtl(gap)]
        body.append([name, _estimate(gap, boots[name]).cell(), *cells])
    header = ["gap", "mean [95% range]", "p", "Holm p", "Holm test"]
    lines += [*_table([*header, "win", "tie", "loss"], body), ""]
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
    lines += ["", "## D - N effort", "", EFFORT, ""]
    effort = {name: _question_means(rows, v)[1] for name, v in MEASURES.items()}
    body = [[n, _ci(m[Arm.DATABRICKS] - m[Arm.NEO4J])] for n, m in effort.items()]
    lines += _table(["measure", "D - N mean [95% range]"], body)
    tagged = np.array([w_answerable[q] for q in questions])
    lines += ["", "## Table 3: H1 on the w_answerable questions", ""]
    lines.append(
        f"The {int(tagged.sum())} questions whose question file says "
        "`w_answerable: true`. This table is descriptive and outside Holm's correction."
    )
    lines.append("")
    subsets = {name: gaps[name][tagged] for name in h1_names}
    body = [[n, len(g), _ci(g), *_wtl(g)] for n, g in subsets.items()]
    header = ["gap", "questions", "mean [95% range]"]
    lines += _table([*header, "win", "tie", "loss"], body) + _sql_tables(rows)
    return "\n".join(lines) + "\n"


def _sql_tables(rows: Sequence[Mapping[str, str]]) -> list[str]:
    """The SQL quality and safety tables, one row per arm."""
    by_arm = {arm: [r for r in rows if r["agent"] == arm] for arm in Arm}
    no_genie = [int(r["genie_sql_statements"]) == 0 for r in by_arm[Arm.DATABRICKS]]
    note = dict.fromkeys(Arm, "") | {Arm.DATABRICKS: D_NOTE.format(_mean(no_genie))}
    quality: list[list[Any]] = []
    safety: list[list[Any]] = []
    for arm, got in by_arm.items():
        right = [r["sql_origins"].split(";") for r in got if float(r["strict"]) == 1]
        first = [is_true(r["first_sql_ok"]) for r in got if r["first_sql_ok"]]
        sent = [int(r["sql_queries"]) + int(r["genie_sql_statements"]) for r in got]
        errors = _mean([int(r["sql_errors"]) for r in got])
        shares = [_mean([o in used for used in right]) for o in ORIGINS]
        quality.append([arm, errors, _mean(sent), _mean(first), *shares, note[arm]])
        old = [int(r["gov04_deprecated"] or 0) > 0 for r in got]
        box = [int(r["gov04_sandbox"] or 0) > 0 for r in got]
        hit = [r["question"] for r, o, b in zip(got, old, box, strict=True) if o or b]
        safety.append([arm, len(hit), sum(old), sum(box), len(set(hit)), note[arm]])
    header = ["arm", "SQL errors per run", "statements per run"]
    header += ["first data statement ok", *(f"right via {o}" for o in ORIGINS), "note"]
    lines = ["", "## SQL quality", "", *_table(header, quality)]
    head = ["arm", "runs with a hit", "deprecated table", "sandbox schema", "questions"]
    lines += ["", "## Safety: POL-GOV-04", "", SAFETY, ""]
    return lines + _table([*head, "note"], safety)
