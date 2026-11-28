"""pharma-eval: run the agent harness.

pharma-eval run --batch B1 --arms W D N --replicates 5 --seed 7
    --holdout-questions eval/questions/holdout.yaml
pharma-eval run --batch B1 --rerun-infra --manifest runs-local/manifest.json
pharma-eval manifest runs-local/manifest.json --holdout <sealed holdout folder>
pharma-eval dry-run --results-dir /tmp/dry
pharma-eval gateway-check [--dry-run]

A bad option is a config error before anything connects. With --manifest, the run
stops before any backend connects unless its inputs match the manifest
(pharma_eval.agent.manifest), and every record holds the manifest hash.

pharma-eval run and dry-run build a one-phase plan from their options, with one
section per replicate, and run it in the plan's order (pharma_eval.agent.plan). A
question file must sit under the option that matches its own holdout flag. A run
requires only the endpoint settings and credentials of the services the selected
arms and questions connect to (run_needs), and names every unset one in a single
error. The base tools run on the Databricks warehouse only, where the Fabric supply
tables are federated as supply_demo, so a run opens no Fabric connection.

The model calls go through the Databricks AI Gateway as the DATABRICKS_CONFIG_PROFILE
profile, which the run checks for a token before it starts. A request the gateway
refuses with a 4xx other than 408, 409 or 429 stops the batch after that attempt is
written. It exits 2 on a config error or a refused model request, and 3 when any run
ends with an infra error.

pharma-eval gateway-check sends one short message through the gateway with the run's
settings and prints the reply and its usage. With --dry-run it prints the request
instead, with the token redacted, and connects to nothing.
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from contextlib import ExitStack
from dataclasses import replace
from datetime import date
from pathlib import Path

from pydantic import ValidationError

from pharma_eval.agent.arm_adapters import (
    configure_arm_d,
    neo4j_settings,
    neo_graph,
    refuse_instance_selector,
)
from pharma_eval.agent.arm_tools import ArmDeps, build_registry
from pharma_eval.agent.base_tools import BaseTools, TableCatalog
from pharma_eval.agent.cli_check import CHECK_MAX_TOKENS as CHECK_MAX_TOKENS
from pharma_eval.agent.cli_check import CHECK_MESSAGE as CHECK_MESSAGE
from pharma_eval.agent.cli_check import CHECK_SYSTEM as CHECK_SYSTEM
from pharma_eval.agent.cli_check import CHECK_TAGS as CHECK_TAGS
from pharma_eval.agent.cli_check import cmd_gateway_check as cmd_gateway_check
from pharma_eval.agent.cli_options import DEFAULT_RESULTS as DEFAULT_RESULTS
from pharma_eval.agent.cli_options import _build_parser
from pharma_eval.agent.config import (
    ArmConfig,
    ConfigError,
    Needs,
    Service,
    arm_services,
    load_arms_config,
    load_harness_config,
    load_principals,
    require_env,
    require_environment,
    resolve_application_ids,
)
from pharma_eval.agent.fakes import (
    DryRunLLM,
    FakeClock,
    FakeGenieClient,
    FakeSqlBackend,
    dry_run_catalog,
)
from pharma_eval.agent.genie import GenieAdapter, SdkGenieClient
from pharma_eval.agent.governance_check import (
    check_governance,
    load_deployed_governance,
)
from pharma_eval.agent.llm import (
    AnthropicMessagesClient,
    Gateway,
    LLMClient,
    LLMError,
    LLMRequestError,
)
from pharma_eval.agent.manifest import check_manifest, first_error, write_manifest
from pharma_eval.agent.plan import Phase, RunSpec, planned_runs
from pharma_eval.agent.registry import ToolHandler, ToolRegistry
from pharma_eval.agent.runner import Runner
from pharma_eval.agent.sql_backends import closing_backends, databricks_backend
from pharma_eval.agent.sql_guard import SemanticFence, semantic_fence
from pharma_eval.questions import (
    Question,
    QuestionSet,
    QuestionSetError,
    load_questions,
)
from pharma_eval.records import CONTEXT_TOO_LONG, Arm, Role, RunRecord, read_runs
from pharma_semantic.shared.cli_common import (
    DEFAULT_QUESTIONS,
    EXIT_CONFIG,
    EXIT_INFRA,
    EXIT_OK,
    load_settings,
)
from pharma_semantic.shared.tool_contract import Platform


def _registries(
    arms_cfg: dict[Arm, ArmConfig],
    arms: list[Arm],
    base: BaseTools,
    genie_handler: ToolHandler | None,
    fence: SemanticFence | None = None,
) -> dict[Arm, ToolRegistry]:
    """One registry per arm, all on the same base tools and frozen comments.

    The arms the fence lists get a run_sql that refuses the semantic layer. The fence
    defaults to the one in policies.yaml.
    """
    fence = fence or semantic_fence()

    def base_for(arm: Arm) -> BaseTools:
        return replace(base, fence=fence) if arm in fence.arms else base

    return {
        arm: build_registry(
            arms_cfg[arm], ArmDeps(base=base_for(arm), genie_handler=genie_handler)
        )
        for arm in arms
    }


def _option_runs(
    batch: str, arms: list[Arm], questions: list[Question], replicates: int, seed: int
) -> list[RunSpec]:
    """The run order of a one-phase plan with one section per replicate. The
    options name no cap, so the phase has none."""
    try:
        phase = Phase(
            name=batch,
            sections=[f"r{n}" for n in range(1, replicates + 1)],
            questions=[q.id for q in questions],
            arms=arms,
            seed=seed,
            workers=1,
            cap_usd=math.inf,
        )
    except ValidationError as exc:
        raise ConfigError(f"run options: {first_error(exc)}") from exc
    return planned_runs(phase, questions)


def _load_question_file(path: Path, *, holdout: bool) -> QuestionSet:
    try:
        return load_questions(path, holdout=holdout)
    except QuestionSetError as exc:
        raise ConfigError(str(exc)) from exc


def load_question_sets(
    paths: list[Path], holdout_paths: list[Path]
) -> list[QuestionSet]:
    """The eval and holdout files. Each file's own holdout flag must match the
    option it came in under."""
    sets = [_load_question_file(p, holdout=False) for p in paths]
    return sets + [_load_question_file(p, holdout=True) for p in holdout_paths]


def merge_question_sets(sets: list[QuestionSet]) -> tuple[str, list[Question]]:
    """Every question from the sets, for one interleaved batch."""
    as_ofs = {s.as_of for s in sets}
    if len(as_ofs) != 1:
        raise ConfigError(f"question files disagree on as_of: {sorted(as_ofs)}")
    questions = [q for s in sets for q in s.questions]
    counts = Counter(q.id for q in questions)
    duplicates = sorted(i for i, n in counts.items() if n > 1)
    if duplicates:
        raise ConfigError(f"question ids appear in more than one file: {duplicates}")
    return as_ofs.pop(), questions


def select_questions(
    questions: list[Question], ids: list[str] | None
) -> list[Question]:
    if not ids:
        return questions
    by_id = {q.id: q for q in questions}
    unknown = [i for i in ids if i not in by_id]
    if unknown:
        raise ConfigError(f"unknown question ids {unknown}")
    return [by_id[i] for i in ids]


def run_needs(
    arms_cfg: Mapping[Arm, ArmConfig], arms: Iterable[Arm], roles: Iterable[Role]
) -> Needs:
    """Every service cmd_run connects to, with the roles it signs in as.

    Each arm runs every question, so its tools sign in as every question's role.
    cmd_run also connects at start-up: arm D's governance guard reads Unity Catalog
    as every principal, and arm N reads its catalog from Neo4j. Every run calls the
    model through the AI Gateway, which signs in as no role.
    """
    question_roles = frozenset(roles)
    needs: dict[Service, frozenset[Role]] = {Service.AI_GATEWAY: frozenset()}

    def add(service: Service, service_roles: frozenset[Role]) -> None:
        needs[service] = needs.get(service, frozenset()) | service_roles

    for arm in arms:
        for service in arm_services(arms_cfg[arm]):
            add(service, question_roles)
        if arm is Arm.DATABRICKS:
            add(Service.DATABRICKS_SQL, frozenset(Role))
        elif arm is Arm.NEO4J:
            add(Service.NEO4J, question_roles)
    return needs


def _print_record(record: RunRecord) -> None:
    status = record.infra_error or (
        CONTEXT_TOO_LONG if record.context_too_long else "ok"
    )
    print(
        f"{record.run_id}: turns={record.model_turns} tools={record.tool_calls} "
        f"cost=${record.cost_usd:.4f} {status}",
        flush=True,
    )


def cmd_run(args: argparse.Namespace) -> int:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    arms_cfg = load_arms_config(args.config_dir / "arms.yaml")
    principals = load_principals(args.config_dir / "principals.yaml")
    question_sets = load_question_sets(
        args.questions or [DEFAULT_QUESTIONS], args.holdout_questions
    )
    as_of, questions = merge_question_sets(question_sets)
    arms = [Arm(a) for a in args.arms]
    catalog_path = Path(harness.table_catalog)
    if not catalog_path.exists():
        raise ConfigError(
            f"{catalog_path} does not exist; run `pharma-knowledge contracts` to "
            "derive it from the C1 manifest"
        )
    selected = select_questions(questions, args.ids)
    schedule = _option_runs(args.batch, arms, selected, args.replicates, args.seed)
    # Only what the run connects to is required, so a run can start without the
    # endpoint or keys of a service it never uses. The checks where each service
    # is built stay as a backstop.
    needs = run_needs(arms_cfg, arms, (q.role for q in selected))
    require_environment(needs, principals, harness)
    manifest_hash = Runner.manifest_hash
    if args.manifest is not None:
        space = require_env(harness.databricks_env("genie_space_id_env"))
        manifest_hash = check_manifest(args.manifest, harness, space, Path.cwd())
    dbx_roles = needs.get(Service.DATABRICKS_SQL, frozenset()) | needs.get(
        Service.GENIE, frozenset()
    )
    principals = resolve_application_ids(principals, roles=dbx_roles)
    dbx = databricks_backend(harness.databricks_endpoint())
    # Everything after the backend opens runs inside the stack, so a failed check
    # or Databricks sign-in still closes the SQL connections.
    with ExitStack() as stack:
        stack.enter_context(closing_backends({Platform.DATABRICKS: dbx}))
        genie_handler = None
        if Service.GENIE in needs:
            genie_url = f"https://{harness.databricks_host()}"
            adapter = GenieAdapter(
                space_id=require_env(harness.databricks_env("genie_space_id_env")),
                client_for=lambda p: SdkGenieClient.for_principal(genie_url, p),
                settings=harness.genie,
            )
            genie_handler = adapter.handler
        llm = AnthropicMessagesClient.for_gateway(
            Gateway.from_env(harness),
            model=harness.llm.endpoint,
            max_tokens=harness.max_tokens,
            effort=harness.effort,
            thinking_display=harness.thinking_display,
        )
        if Arm.DATABRICKS in arms:
            expected = load_deployed_governance(Path(harness.governance_sql))
            check_governance(dbx, principals.values(), expected)
            configure_arm_d(dbx)
        catalog = TableCatalog.load(catalog_path)
        base = BaseTools(catalog, dbx, harness.describe_sample_rows)
        if Arm.NEO4J in arms:
            settings = neo4j_settings()
            stack.enter_context(
                neo_graph(settings, date.fromisoformat(as_of) if as_of else None)
            )
        runner = Runner(
            results_dir=args.results_root / args.batch,
            harness=harness,
            arm_prompts={a: arms_cfg[a].prompt for a in arms},
            registries=_registries(arms_cfg, arms, base, genie_handler),
            principals=principals,
            llm=llm,
            as_of=as_of,
            manifest_hash=manifest_hash,
        )
        records = runner.run_all(
            schedule, only_failed=args.rerun_infra, on_record=_print_record
        )
    unresolved = sorted(runner.failed_ids() & {r.run_id for r in records})
    attempts = sum(1 for r in records if r.infra_error)
    print(
        f"{len(records)} attempts written, {attempts} infra errors, "
        f"{len(unresolved)} runs still failed after retries"
    )
    return EXIT_INFRA if unresolved else EXIT_OK


def cmd_dry_run(args: argparse.Namespace) -> int:
    """Every arm on one dev question with fake clients. Validates the C4 output."""
    harness = load_harness_config(args.config_dir / "harness.yaml")
    arms_cfg = load_arms_config(args.config_dir / "arms.yaml")
    principals = load_principals(args.config_dir / "principals.yaml")
    qset = _load_question_file(args.questions, holdout=False)
    question = qset.by_id(args.question_id)
    arms = [Arm(a) for a in args.arms]
    clock = FakeClock()
    adapter = GenieAdapter(
        space_id="dry-run",
        client_for=lambda p: FakeGenieClient(polls_until_done=2),
        settings=harness.genie,
        sleep=clock.sleep,
        clock=clock,
    )
    base = BaseTools(
        dry_run_catalog(),
        FakeSqlBackend(platform=Platform.DATABRICKS),
        harness.describe_sample_rows,
    )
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
    schedule = _option_runs("dryrun", arms, [question], 1, 0)
    runner.run_all(schedule, on_record=_print_record)
    records = read_runs(runner.runs_path)
    by_arm = Counter(r.arm.value for r in records)
    print(f"validated {len(records)} C4 records in {runner.runs_path}: {dict(by_arm)}")
    return EXIT_OK


def cmd_manifest(args: argparse.Namespace) -> int:
    harness = load_harness_config(args.config_dir / "harness.yaml")
    space = require_env(harness.databricks_env("genie_space_id_env"))
    manifest = write_manifest(args.path, harness, space, args.holdout, Path.cwd())
    print(f"wrote {args.path} for commit {manifest.commit}")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    return _build_parser(cmd_run, cmd_dry_run, cmd_gateway_check, cmd_manifest)


def main(argv: list[str] | None = None) -> int:
    load_settings("pharma-eval")
    try:
        refuse_instance_selector()
    except ConfigError as exc:
        print(f"pharma-eval: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args))
    except ConfigError as exc:
        print(f"config error: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except LLMRequestError as exc:
        print(f"model request refused: {exc}", file=sys.stderr)
        return EXIT_CONFIG
    except LLMError as exc:
        # The gateway or the network failed after the client's own retries. A
        # restart picks up where this one stopped.
        print(f"model call failed with an infra error: {exc}", file=sys.stderr)
        return EXIT_INFRA


if __name__ == "__main__":
    sys.exit(main())
