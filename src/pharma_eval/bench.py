"""pharma-bench: run a benchmark plan, and write the input manifest it checks.

pharma-bench run --plan <plan.yaml>       runs one section, then exits
pharma-bench manifest --plan <plan.yaml>

The plan file names the manifest, the question files, the holdout folder and the
phases. run runs the first section, in plan order, with a pending run, under
eval/results/<phase>/, and prints "section done: <phase> <section>" last, or "plan
done" when no run is pending. A cap stop exits 4 and an infra stop 3, with the stop
line last. Both commands load the plan's harness file, so its manifest pins its model.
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


def _run_phase(phase: plans.Phase, planned: list[plans.RunSpec], root: Runner) -> bool:
    def check(*new: RunRecord) -> None:
        for record in new:
            cli.print_record(record)
        records.extend(new)
        if line := plans.cap_stop(phase, records, place):
            raise PhaseStopError(line, EXIT_CAP)
        if line := plans.infra_stop(len(planned), records, attempts):
            raise PhaseStopError(line, EXIT_INFRA)

    runner = replace(root, results_dir=root.results_dir / phase.name)
    if not (left := plans.pending_runs(planned, plans.finished_ids(runner.runs_path))):
        return False
    place = left[0].replicate
    records = read_runs(runner.runs_path) if runner.runs_path.exists() else []
    attempts = 1 + runner.harness.infra_retries
    check()
    runner.run_all([s for s in planned if s.replicate == place], on_record=check)
    print(f"section done: {phase.name} {phase.sections[place - 1]}")
    return True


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
                if _run_phase(phase, plans.planned_runs(phase, used), r):
                    return EXIT_OK
    except PhaseStopError as stop:
        print(stop.args[0], file=sys.stderr)
        return int(stop.args[1])
    print("plan done")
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
