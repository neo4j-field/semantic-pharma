"""pharma-bench: run a benchmark plan, and write the input manifest it checks.

pharma-bench run --plan <plan.yaml>
pharma-bench manifest --plan <plan.yaml>

The plan file names the manifest, the question files, the holdout folder and the
phases. Each phase runs in order, under eval/results/<phase>/, only its runs with no
finished record. A cap stop exits 4 and an infra stop 3, with the stop line last.
Both commands load the plan's harness file, so a plan's manifest pins its model.
"""

# ruff: noqa: T201

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from pharma_eval.agent import cli
from pharma_eval.agent import plan as plans
from pharma_eval.agent.config import ConfigError, load_harness_config, require_env
from pharma_eval.agent.manifest import write_manifest
from pharma_eval.agent.runner import Runner
from pharma_eval.records import RunRecord, read_runs
from pharma_semantic.shared.cli_common import EXIT_INFRA, EXIT_OK

EXIT_CAP = 4


class PhaseStopError(Exception):
    """A phase stop: its line and its exit code."""


def _stop(line: str | None, code: int) -> None:
    if line is not None:
        raise PhaseStopError(line, code)


def _run_phase(phase: plans.Phase, planned: list[plans.RunSpec], root: Runner) -> None:
    def check(*new: RunRecord) -> None:
        for record in new:
            cli.print_record(record)
        records.extend(new)
        _stop(plans.cap_stop(phase, records), EXIT_CAP)
        _stop(plans.infra_stop(len(planned), records, attempts), EXIT_INFRA)

    runner = replace(root, results_dir=root.results_dir / phase.name)
    if not plans.pending_runs(planned, plans.finished_ids(runner.runs_path)):
        return
    records = read_runs(runner.runs_path) if runner.runs_path.exists() else []
    attempts = 1 + runner.harness.infra_retries
    check()
    runner.run_all(planned, on_record=check)


def cmd_run(args: argparse.Namespace) -> int:
    plan = plans.load_plan(args.plan)
    sets = cli.load_question_sets(plan.questions, plan.holdout_questions)
    as_of, questions = cli.merge_question_sets(sets)
    by_id = {q.id: q for q in questions}
    named = list(dict.fromkeys(i for p in plan.phases for i in p.questions))
    if unknown := [i for i in named if i not in by_id]:
        raise ConfigError(f"plan {args.plan} names unknown question ids {unknown}")
    arms = list(dict.fromkeys(a for p in plan.phases for a in p.arms))
    used = [by_id[i] for i in named]
    try:
        with cli.open_runner(plan, arms, used, as_of) as r:
            for phase in plan.phases:
                _run_phase(phase, plans.planned_runs(phase, used), r)
    except PhaseStopError as stop:
        print(stop.args[0], file=sys.stderr)
        return int(stop.args[1])
    return EXIT_OK


def cmd_manifest(args: argparse.Namespace) -> int:
    plan = plans.load_plan(args.plan)
    harness = load_harness_config(plan.harness)
    space = require_env(harness.databricks_env("genie_space_id_env"))
    write_manifest(plan.manifest, harness, space, plan.holdout_dir, Path.cwd())
    print(plan.manifest)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="pharma-bench")
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func in (("run", cmd_run), ("manifest", cmd_manifest)):
        command = sub.add_parser(name)
        command.add_argument("--plan", type=Path, required=True)
        command.set_defaults(func=func)
    return parser


def main(argv: list[str] | None = None) -> int:
    return cli.run_main("pharma-bench", build_parser(), argv)
