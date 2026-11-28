"""The design 10.4 go rules of each plan phase with records: G1 no infra stop, G2 a
finished record per planned run, G3 an extract row per run that needs one, G4 (p0
only) a mean cost of at most $0.37 a run, G6 the plan manifest's hash on each record."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pharma_eval.agent import plan as plans
from pharma_eval.agent.config import HarnessConfig
from pharma_eval.agent.cost import cost_usd
from pharma_eval.records import read_runs
from pharma_eval.scoring.report import _table
from pharma_eval.scoring.scores import latest_runs, needs_extract, read_extracts
from pharma_eval.scoring.scoring_files import questions

P0, P0_MAX_USD = "p0", 0.37


@dataclass(frozen=True)
class GoResult:
    """One rule of one phase. It fails when its reason is not empty."""

    phase: str
    rule: str
    reason: str


def check(plan: plans.Plan, d: Path, harness: HarnessConfig) -> list[GoResult]:
    """Every rule of each phase with a record in d's runs.jsonl, in plan order. The
    manifest hash is the sha256 of its bytes, as pharma-bench run reads it."""
    records = read_runs(runs := d / "runs.jsonl")
    finished, extracts = plans.finished_ids(runs), read_extracts(d / "extract.jsonl")
    priced = {i: cost_usd(e.usage, harness.prices) for i, e in extracts.items()}
    asked = list(questions([*plan.questions, *plan.holdout_questions]).values())
    manifest = hashlib.sha256(plan.manifest.read_bytes()).hexdigest()
    results = []
    for phase in plan.phases:
        if not (tried := [r for r in records if r.batch == phase.name]):
            continue
        planned, runs = plans.planned_runs(phase, asked), latest_runs(tried)
        unfinished = [s.run_id for s in plans.pending_runs(planned, finished)]
        bare = [r.run_id for r in runs if needs_extract(r) and r.run_id not in extracts]
        other = [r.run_id for r in tried if r.manifest_hash != manifest]
        stop = plans.infra_stop(len(planned), tried, 1 + harness.infra_retries)
        why = {"G1": stop or ""}
        why["G2"] = f"runs {unfinished} have no finished record" if unfinished else ""
        why["G3"] = f"runs {bare} have no row in extract.jsonl" if bare else ""
        if phase.name == P0:
            mean = sum(r.cost_usd + priced.get(r.run_id, 0) for r in runs) / len(runs)
            cost = f"mean cost ${mean:.4f} a run is over ${P0_MAX_USD}"
            why["G4"] = cost if mean > P0_MAX_USD else ""
        why["G6"] = f"runs {other} record another manifest_hash" if other else ""
        results += [GoResult(phase.name, rule, why[rule]) for rule in sorted(why)]
    return results


def section(rows: Sequence[GoResult]) -> list[str]:
    """The go rules section: per phase and rule, PASS or FAIL and the reason."""
    body = [[r.phase, r.rule, "FAIL" if r.reason else "PASS", r.reason] for r in rows]
    return ["", "## Go rules", "", *_table(["phase", "rule", "result", "reason"], body)]
