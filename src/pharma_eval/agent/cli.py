"""pharma-eval: run the agent harness.

pharma-eval run --batch B1 --arms W D N --replicates 5 --seed 7
pharma-eval run --batch B1 --rerun-infra
pharma-eval schedule --batch B1 --replicates 5 --seed 7
pharma-eval dry-run --results-dir /tmp/dry
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from pharma_eval.agent.arm_tools import ArmDeps, build_registry
from pharma_eval.agent.base_tools import BaseTools, TableCatalog
from pharma_eval.agent.config import (
    ArmConfig,
    ConfigError,
    load_arms_config,
    load_harness_config,
    load_principals,
    require_env,
)
from pharma_eval.agent.fakes import (
    DryRunLLM,
    FakeClock,
    FakeGenieClient,
    FakeSqlBackend,
    dry_run_catalog,
)
from pharma_eval.agent.genie import GenieAdapter, SdkGenieClient
from pharma_eval.agent.llm import AnthropicMessagesClient, LLMClient
from pharma_eval.agent.registry import ToolHandler, ToolRegistry
from pharma_eval.agent.runner import Runner, build_schedule
from pharma_eval.agent.sql_backends import (
    SqlBackend,
    closing_backends,
    databricks_backend,
    fabric_backend,
)
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, RunRecord, read_runs
from pharma_semantic.shared.tool_contract import Platform

DEFAULT_CONFIG = Path("eval/config")
DEFAULT_QUESTIONS = Path("eval/questions/questions.yaml")
DEFAULT_RESULTS = Path("eval/results")


def _registries(
    arms_cfg: dict[Arm, ArmConfig],
    arms: list[Arm],
    base: BaseTools,
    genie_handler: ToolHandler | None,
) -> dict[Arm, ToolRegistry]:
    deps = ArmDeps(base=base, genie_handler=genie_handler)
    return {arm: build_registry(arms_cfg[arm], deps) for arm in arms}


def _parse_snapshots(values: list[str]) -> dict[Arm, str]:
    snapshots = {}
    for value in values:
        arm, _, digest = value.partition("=")
        snapshots[Arm(arm)] = digest
    return snapshots


def _print_record(record: RunRecord) -> None:
    status = record.infra_error or "ok"
    print(
        f"{record.run_id}: turns={record.model_turns} tools={record.tool_calls} "
        f"cost=${record.cost_usd:.4f} {status}",
        flush=True,
    )


def cmd_run(args: argparse.Namespace) -> int:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    arms_cfg = load_arms_config(args.config_dir / "arms.yaml")
    principals = load_principals(args.config_dir / "principals.yaml")
    qset = load_questions(args.questions, holdout=args.holdout)
    arms = [Arm(a) for a in args.arms]
    catalog_path = Path(harness.table_catalog)
    if not catalog_path.exists():
        raise ConfigError(f"{catalog_path} does not exist yet; WS-KNOW writes it (C1)")
    host = require_env(harness.databricks["host_env"])
    backends: dict[Platform, SqlBackend] = {
        Platform.DATABRICKS: databricks_backend(
            host, require_env(harness.databricks["http_path_env"])
        ),
        Platform.FABRIC: fabric_backend(
            require_env(harness.fabric["server_env"]), harness.fabric["database"]
        ),
    }
    genie_handler = None
    if Arm.DATABRICKS in arms:
        adapter = GenieAdapter(
            space_id=require_env(harness.databricks["genie_space_id_env"]),
            client_for=lambda p: SdkGenieClient.for_principal(host, p),
            settings=harness.genie,
        )
        genie_handler = adapter.handler
    llm = AnthropicMessagesClient(
        model=harness.model,
        max_tokens=harness.max_tokens,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
    )
    with closing_backends(dict(backends)):
        base = BaseTools(
            TableCatalog.load(catalog_path), backends, harness.describe_sample_rows
        )
        runner = Runner(
            results_dir=args.results_root / args.batch,
            harness=harness,
            arm_prompts={a: arms_cfg[a].prompt for a in arms},
            registries=_registries(arms_cfg, arms, base, genie_handler),
            principals=principals,
            llm=llm,
            as_of=qset.as_of,
            manifest_hash=args.manifest_hash,
            layer_snapshots=_parse_snapshots(args.layer_snapshot),
        )
        schedule = build_schedule(
            args.batch, arms, qset.select(args.ids), args.replicates, args.seed
        )
        records = runner.run_all(
            schedule, only_failed=args.rerun_infra, on_record=_print_record
        )
    failures = sum(1 for r in records if r.infra_error)
    print(f"{len(records)} runs written, {failures} infra failures")
    return 0


def cmd_schedule(args: argparse.Namespace) -> int:
    qset = load_questions(args.questions)
    arms = [Arm(a) for a in args.arms]
    schedule = build_schedule(
        args.batch, arms, qset.select(args.ids), args.replicates, args.seed
    )
    for spec in schedule:
        print(spec.run_id)
    return 0


def cmd_dry_run(args: argparse.Namespace) -> int:
    """Every arm on one dev question with fake clients. Validates the C4 output."""
    harness = load_harness_config(args.config_dir / "harness.yaml")
    arms_cfg = load_arms_config(args.config_dir / "arms.yaml")
    principals = load_principals(args.config_dir / "principals.yaml")
    qset = load_questions(args.questions)
    question = qset.by_id(args.question_id)
    arms = [Arm(a) for a in args.arms]
    backends: dict[Platform, SqlBackend] = {
        p: FakeSqlBackend(platform=p) for p in Platform
    }
    clock = FakeClock()
    adapter = GenieAdapter(
        space_id="dry-run",
        client_for=lambda p: FakeGenieClient(polls_until_done=2),
        settings=harness.genie,
        sleep=clock.sleep,
        clock=clock,
    )
    base = BaseTools(dry_run_catalog(), backends, harness.describe_sample_rows)
    llm: LLMClient = DryRunLLM()
    runner = Runner(
        results_dir=args.results_dir,
        harness=harness,
        arm_prompts={a: arms_cfg[a].prompt for a in arms},
        registries=_registries(arms_cfg, arms, base, adapter.handler),
        principals=principals,
        llm=llm,
        as_of=qset.as_of,
        manifest_hash="dry-run",
    )
    schedule = build_schedule("dryrun", arms, [question], 1, seed=0)
    runner.run_all(schedule, on_record=_print_record)
    records = read_runs(runner.runs_path)
    by_arm = Counter(r.arm.value for r in records)
    print(f"validated {len(records)} C4 records in {runner.runs_path}: {dict(by_arm)}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-eval", description=__doc__.split("\n")[0]
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser, questions: Path = DEFAULT_QUESTIONS) -> None:
        p.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
        p.add_argument("--questions", type=Path, default=questions)
        p.add_argument(
            "--arms", nargs="+", default=["W", "D", "N"], choices=["W", "D", "N"]
        )

    run = sub.add_parser("run", help="run a batch against the real platforms and API")
    common(run)
    run.add_argument("--batch", required=True)
    run.add_argument("--ids", nargs="*", help="question ids; default all")
    run.add_argument("--replicates", type=int, default=5)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--results-root", type=Path, default=DEFAULT_RESULTS)
    run.add_argument("--manifest-hash", default="unknown")
    run.add_argument(
        "--layer-snapshot", action="append", default=[], metavar="ARM=HASH"
    )
    run.add_argument("--holdout", action="store_true", help="mark questions as holdout")
    run.add_argument(
        "--rerun-infra",
        action="store_true",
        help="re-run only runs whose last attempt failed for an infra reason",
    )
    run.set_defaults(func=cmd_run)

    sched = sub.add_parser("schedule", help="print the interleaved run order")
    common(sched)
    sched.add_argument("--batch", required=True)
    sched.add_argument("--ids", nargs="*")
    sched.add_argument("--replicates", type=int, default=5)
    sched.add_argument("--seed", type=int, default=0)
    sched.set_defaults(func=cmd_schedule)

    dry = sub.add_parser("dry-run", help="every arm on one dev question with fakes")
    common(dry, Path("eval/questions/dev.yaml"))
    dry.add_argument("--question-id", default="DEV01")
    dry.add_argument("--results-dir", type=Path, required=True)
    dry.set_defaults(func=cmd_dry_run)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
