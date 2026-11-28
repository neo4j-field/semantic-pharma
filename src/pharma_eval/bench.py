"""pharma-bench: run a benchmark plan, and write the input manifest it checks.

pharma-bench run --plan <plan.yaml>
pharma-bench manifest --plan <plan.yaml>

--plan is the only option. The plan file (pharma_eval.agent.plan) names the input
manifest, the eval and holdout question files, the holdout folder and the phases.

run loads the plan and the questions and checks each phase's question ids. The run
setup, pharma_eval.agent.cli.open_runner, then checks the manifest before any
backend connects. The phases run in plan order, each under eval/results/<phase>/.
A phase runs its planned runs that have no finished record, so a rerun starts no
finished run, and a phase with none is skipped. A phase whose earlier records reach
its cap does not start. A running phase stops after the record that reaches its
cap, exit 4, or that makes its infra stop fire over all of its attempts, exit 3.
The stop line is printed last. A config error or a refused model request exits 2.

manifest writes the plan's manifest for HEAD and its holdout folder, then prints
the manifest's path.
"""

# ruff: noqa: T201

from __future__ import annotations

import argparse
import sys
from dataclasses import replace
from pathlib import Path

from pharma_eval.agent.cli import (
    load_question_sets,
    merge_question_sets,
    open_runner,
    print_record,
    run_main,
)
from pharma_eval.agent.config import ConfigError, load_harness_config, require_env
from pharma_eval.agent.manifest import write_manifest
from pharma_eval.agent.plan import (
    Phase,
    cap_stop,
    infra_stop,
    load_plan,
    pending_runs,
    planned_runs,
)
from pharma_eval.agent.runner import Runner
from pharma_eval.questions import Question
from pharma_eval.records import RunRecord, read_runs
from pharma_semantic.shared.cli_common import DEFAULT_CONFIG, EXIT_INFRA, EXIT_OK

EXIT_CAP = 4


class PhaseStopError(Exception):
    """A phase stop, with its line and its exit code."""

    def __init__(self, reason: str, code: int) -> None:
        super().__init__(reason)
        self.code = code


def _stop(reason: str | None, code: int) -> None:
    if reason is not None:
        raise PhaseStopError(reason, code)


def _run_phase(phase: Phase, questions: list[Question], root: Runner) -> None:
    runner = replace(root, results_dir=root.results_dir / phase.name)
    planned = planned_runs(phase, questions)
    if not pending_runs(planned, runner.completed_ids()):
        return
    path = runner.runs_path
    records = read_runs(path) if path.exists() else []
    attempts = 1 + runner.harness.infra_retries
    _stop(cap_stop(phase, records), EXIT_CAP)

    def on_record(record: RunRecord) -> None:
        print_record(record)
        records.append(record)
        _stop(cap_stop(phase, records), EXIT_CAP)
        _stop(infra_stop(len(planned), records, attempts), EXIT_INFRA)

    runner.run_all(planned, on_record=on_record)


def cmd_run(args: argparse.Namespace) -> int:
    plan = load_plan(args.plan)
    sets = load_question_sets(plan.questions, plan.holdout_questions)
    as_of, questions = merge_question_sets(sets)
    by_id = {q.id: q for q in questions}
    named = list(dict.fromkeys(i for p in plan.phases for i in p.questions))
    if unknown := [i for i in named if i not in by_id]:
        raise ConfigError(f"plan {args.plan} names unknown question ids {unknown}")
    arms = list(dict.fromkeys(a for p in plan.phases for a in p.arms))
    used = [by_id[i] for i in named]
    try:
        with open_runner(arms, used, as_of, plan.manifest, plan.holdout_dir) as runner:
            for phase in plan.phases:
                _run_phase(phase, used, runner)
    except PhaseStopError as stop:
        print(stop, file=sys.stderr)
        return stop.code
    return EXIT_OK


def cmd_manifest(args: argparse.Namespace) -> int:
    plan = load_plan(args.plan)
    harness = load_harness_config(DEFAULT_CONFIG / "harness.yaml")
    space = require_env(harness.databricks_env("genie_space_id_env"))
    write_manifest(plan.manifest, harness, space, plan.holdout_dir, Path.cwd())
    print(plan.manifest)
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-bench", description="pharma-bench: run a benchmark plan."
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name, func, text in (
        ("run", cmd_run, "run the plan's phases in order"),
        ("manifest", cmd_manifest, "write the plan's input manifest for HEAD"),
    ):
        command = sub.add_parser(name, help=text)
        command.add_argument("--plan", type=Path, required=True)
        command.set_defaults(func=func)
    return parser


def main(argv: list[str] | None = None) -> int:
    return run_main("pharma-bench", build_parser(), argv)


if __name__ == "__main__":
    sys.exit(main())
