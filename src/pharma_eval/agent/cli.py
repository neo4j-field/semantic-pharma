"""pharma-eval: run the agent harness.

pharma-eval run --batch B1 --arms W D N --replicates 5 --seed 7
    --holdout-questions eval/questions/holdout.yaml --layer-snapshot D=sha256:...
pharma-eval run --batch B1 --rerun-infra
pharma-eval schedule --batch B1 --replicates 5 --seed 7
pharma-eval dry-run --results-dir /tmp/dry
pharma-eval gateway-check [--dry-run]

pharma-eval run checks its frozen inputs before it connects to anything. The C1
manifest hash must match the one the golden answers were built from, and arm D's
--layer-snapshot must match semantic/databricks/snapshot.json. With holdout
questions, the --holdout-golden key must come from the same manifest and holdout
version, and have an entry with the same check text for every holdout question. A
question file must sit under the option that matches its own holdout flag. It
requires only the endpoint settings and credentials of the services the selected
arms and questions connect to (run_needs), and names every unset one in a single
error. With
harness.yaml fabric.auth set to azure_cli, Fabric needs no per-role keys: the run
warns that Fabric queries run as the operator's az login and checks that login for a
token before it connects. A run that uses Fabric opens one Fabric connection before
the first model call, and stops when the SQL driver cannot load OpenSSL or the
capacity is paused.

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
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from contextlib import ExitStack
from dataclasses import replace
from datetime import date
from pathlib import Path
from typing import Any

from pharma_eval.agent.arm_adapters import (
    arm_n_catalog,
    configure_arm_d,
    neo4j_settings,
    neo_graph,
)
from pharma_eval.agent.arm_tools import ArmDeps, build_registry
from pharma_eval.agent.base_tools import BaseTools, TableCatalog
from pharma_eval.agent.config import (
    ArmConfig,
    ConfigError,
    FabricAuth,
    HarnessConfig,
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
from pharma_eval.agent.cost import cost_usd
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
from pharma_eval.agent.registry import ToolHandler, ToolRegistry
from pharma_eval.agent.runner import Runner, build_schedule
from pharma_eval.agent.sql_backends import (
    SqlBackend,
    check_fabric_connection,
    closing_backends,
    databricks_backend,
    fabric_backend,
    probe_azure_cli_token,
)
from pharma_eval.agent.sql_guard import SemanticFence, semantic_fence
from pharma_eval.holdout_key import HoldoutKeyError, check_key_ids, load_holdout_key
from pharma_eval.questions import (
    Question,
    QuestionSet,
    QuestionSetError,
    load_questions,
)
from pharma_eval.records import CONTEXT_TOO_LONG, Arm, Role, RunRecord, read_runs
from pharma_semantic.shared.cli_common import (
    DEFAULT_CONFIG,
    DEFAULT_DEV_QUESTIONS,
    DEFAULT_GOLDEN,
    DEFAULT_MANIFEST,
    DEFAULT_QUESTIONS,
    EXIT_CONFIG,
    EXIT_INFRA,
    EXIT_OK,
    load_settings,
)
from pharma_semantic.shared.manifest import ManifestError, load_manifest
from pharma_semantic.shared.tool_contract import Platform

DEFAULT_RESULTS = Path("eval/results")
DEFAULT_DBX_SNAPSHOT = Path("semantic/databricks/snapshot.json")
DEFAULT_HOLDOUT_GOLDEN = Path("eval/golden/holdout_answers.json")


def _registries(
    arms_cfg: dict[Arm, ArmConfig],
    arms: list[Arm],
    base: BaseTools,
    genie_handler: ToolHandler | None,
    arm_bases: dict[Arm, BaseTools] | None = None,
    fence: SemanticFence | None = None,
) -> dict[Arm, ToolRegistry]:
    """One registry per arm. arm_bases gives an arm its own base tools.

    The arms the fence lists get a run_sql that refuses the semantic layer. The fence
    defaults to the one in policies.yaml.
    """
    bases = arm_bases or {}
    fence = fence or semantic_fence()

    def base_for(arm: Arm) -> BaseTools:
        arm_base = bases.get(arm, base)
        return replace(arm_base, fence=fence) if arm in fence.arms else arm_base

    return {
        arm: build_registry(
            arms_cfg[arm], ArmDeps(base=base_for(arm), genie_handler=genie_handler)
        )
        for arm in arms
    }


def _parse_snapshots(values: list[str]) -> dict[Arm, str]:
    snapshots = {}
    for value in values:
        arm, _, digest = value.partition("=")
        try:
            snapshots[Arm(arm)] = digest
        except ValueError as exc:
            raise ConfigError(f"--layer-snapshot {value!r} is not ARM=HASH") from exc
    return snapshots


def _json_document(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"{path} does not exist") from exc
    except json.JSONDecodeError as exc:
        raise ConfigError(f"{path} is not valid JSON: {exc}") from exc


def _json_field(path: Path, key: str) -> str:
    data = _json_document(path)
    value = data.get(key) if isinstance(data, dict) else None
    if not isinstance(value, str) or not value:
        raise ConfigError(f"{path} has no {key}")
    return value


def frozen_manifest_hash(manifest: Path, golden: Path) -> str:
    """The C1 manifest hash, refused unless the golden answers were built from it."""
    try:
        actual = load_manifest(manifest).manifest_hash
    except FileNotFoundError as exc:
        raise ConfigError(f"{manifest} does not exist; run pharma-data first") from exc
    except (ManifestError, json.JSONDecodeError) as exc:
        raise ConfigError(f"{manifest}: {exc}") from exc
    expected = _json_field(golden, "manifest_hash")
    if actual != expected:
        raise ConfigError(
            f"{manifest} has manifest hash {actual}, but {golden} was built from "
            f"{expected}. The data and the golden answers must come from one seed."
        )
    return actual


def check_holdout_key(
    manifest_hash: str, holdout_golden: Path, holdout_sets: Sequence[QuestionSet]
) -> None:
    """When the batch has holdout questions, the holdout key must come from the same
    C1 manifest and the same holdout version, and hold an entry with the same check
    text for every holdout question."""
    questions = [q for s in holdout_sets for q in s.questions]
    if not questions:
        return
    rebuild = "Rebuild it with `pharma-data golden --holdout`."
    try:
        key = load_holdout_key(holdout_golden)
        check_key_ids(key, holdout_golden, (q.id for q in questions))
    except HoldoutKeyError as exc:
        raise ConfigError(f"{exc}. {rebuild}") from exc
    if key.manifest_hash != manifest_hash:
        raise ConfigError(
            f"{holdout_golden} was built from manifest hash {key.manifest_hash}, but "
            f"the data has {manifest_hash}. {rebuild}"
        )
    for qset in holdout_sets:
        if qset.version != key.version:
            raise ConfigError(
                f"{holdout_golden} is the key for holdout version {key.version}, but "
                f"{qset.path} is version {qset.version}. {rebuild}"
            )
    missing = [q.id for q in questions if q.id not in key.answers]
    if missing:
        raise ConfigError(f"{holdout_golden} has no key entry for {missing}. {rebuild}")
    changed = [q.id for q in questions if key.answers[q.id].check != q.check]
    if changed:
        raise ConfigError(
            f"{holdout_golden} check text differs from the question file for "
            f"{changed}. {rebuild}"
        )


def check_layer_snapshots(
    snapshots: dict[Arm, str], arms: list[Arm], dbx_snapshot: Path
) -> None:
    """Arm D runs only against the frozen Databricks layer."""
    if Arm.DATABRICKS not in arms:
        return
    expected = _json_field(dbx_snapshot, "layer_snapshot")
    given = snapshots.get(Arm.DATABRICKS)
    if not given:
        raise ConfigError(
            f"arm D needs --layer-snapshot D=<hash>; {dbx_snapshot} has {expected}"
        )
    if given != expected:
        raise ConfigError(
            f"--layer-snapshot D={given} does not match {expected} in {dbx_snapshot}"
        )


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


def load_question_files(
    paths: list[Path], holdout_paths: list[Path]
) -> tuple[str, list[Question]]:
    """Every question from the eval and holdout files, for one interleaved batch."""
    return merge_question_sets(load_question_sets(paths, holdout_paths))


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


AZURE_CLI_WARNING = (
    "warning: fabric.auth is azure_cli. Fabric queries run as the operator's az "
    "login (workspace Admin), not per role. Only the read-only SQL guard blocks "
    "writes on Fabric."
)


def check_fabric_sign_in(needs: Needs, harness: HarnessConfig) -> None:
    """In azure_cli mode, when the run needs Fabric, warn on stderr and check that
    the az login gives a Fabric token. Raises ConfigError when it does not."""
    if Service.FABRIC_SQL not in needs:
        return
    if harness.fabric_auth is not FabricAuth.AZURE_CLI:
        return
    print(AZURE_CLI_WARNING, file=sys.stderr, flush=True)
    probe_azure_cli_token()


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
    snapshots = _parse_snapshots(args.layer_snapshot)
    check_layer_snapshots(snapshots, arms, args.dbx_snapshot)
    manifest_hash = frozen_manifest_hash(args.manifest, args.golden)
    holdout_sets = [s for s in question_sets if s.holdout]
    check_holdout_key(manifest_hash, args.holdout_golden, holdout_sets)
    catalog_path = Path(harness.table_catalog)
    if not catalog_path.exists():
        raise ConfigError(
            f"{catalog_path} does not exist; run `pharma-knowledge contracts` to "
            "derive it from the C1 manifest"
        )
    selected = select_questions(questions, args.ids)
    # Only what the run connects to is required, so a run can start without the
    # endpoint or keys of a service it never uses. The checks where each service
    # is built stay as a backstop.
    needs = run_needs(arms_cfg, arms, (q.role for q in selected))
    require_environment(needs, principals, harness)
    check_fabric_sign_in(needs, harness)
    dbx_roles = needs.get(Service.DATABRICKS_SQL, frozenset()) | needs.get(
        Service.GENIE, frozenset()
    )
    principals = resolve_application_ids(principals, roles=dbx_roles)
    backends: dict[Platform, SqlBackend] = {}
    if Service.DATABRICKS_SQL in needs:
        backends[Platform.DATABRICKS] = databricks_backend(
            harness.databricks_endpoint()
        )
    if Service.FABRIC_SQL in needs:
        backends[Platform.FABRIC] = fabric_backend(
            require_env(harness.fabric_server_env),
            harness.fabric["database"],
            harness.fabric_auth,
        )
    # Everything after the backends open runs inside the stack, so a failed check
    # or Databricks sign-in still closes the SQL connections.
    with ExitStack() as stack:
        stack.enter_context(closing_backends(dict(backends)))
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
        if Platform.FABRIC in backends:
            fabric_role = min(needs[Service.FABRIC_SQL])
            check_fabric_connection(backends[Platform.FABRIC], principals[fabric_role])
        if Arm.DATABRICKS in arms:
            dbx = backends[Platform.DATABRICKS]
            expected = load_deployed_governance(Path(harness.governance_sql))
            check_governance(dbx, principals.values(), expected)
            configure_arm_d(dbx)
        catalog = TableCatalog.load(catalog_path)
        base = BaseTools(catalog, backends, harness.describe_sample_rows)
        arm_bases: dict[Arm, BaseTools] = {}
        if Arm.NEO4J in arms:
            settings = neo4j_settings()
            graph = stack.enter_context(
                neo_graph(settings, date.fromisoformat(as_of) if as_of else None)
            )
            arm_bases[Arm.NEO4J] = replace(base, catalog=arm_n_catalog(catalog, graph))
        runner = Runner(
            results_dir=args.results_root / args.batch,
            harness=harness,
            arm_prompts={a: arms_cfg[a].prompt for a in arms},
            registries=_registries(arms_cfg, arms, base, genie_handler, arm_bases),
            principals=principals,
            llm=llm,
            as_of=as_of,
            manifest_hash=manifest_hash,
            layer_snapshots=snapshots,
        )
        schedule = build_schedule(
            args.batch, arms, selected, args.replicates, args.seed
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


def cmd_schedule(args: argparse.Namespace) -> int:
    _, questions = load_question_files(
        args.questions or [DEFAULT_QUESTIONS], args.holdout_questions
    )
    arms = [Arm(a) for a in args.arms]
    schedule = build_schedule(
        args.batch,
        arms,
        select_questions(questions, args.ids),
        args.replicates,
        args.seed,
    )
    for spec in schedule:
        print(spec.run_id)
    return EXIT_OK


def cmd_dry_run(args: argparse.Namespace) -> int:
    """Every arm on one dev question with fake clients. Validates the C4 output."""
    harness = load_harness_config(args.config_dir / "harness.yaml")
    arms_cfg = load_arms_config(args.config_dir / "arms.yaml")
    principals = load_principals(args.config_dir / "principals.yaml")
    qset = _load_question_file(args.questions, holdout=False)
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
    return EXIT_OK


CHECK_SYSTEM = "You are a connectivity check. Answer in one word."
CHECK_MESSAGE = "Reply with the word OK."
CHECK_MAX_TOKENS = 2048
CHECK_TAGS = {"purpose": "gateway-check"}


def cmd_gateway_check(args: argparse.Namespace) -> int:
    """One short message through the AI Gateway with the harness settings.

    It streams, with adaptive thinking, the effort and top-level prompt caching, so
    a gateway that refuses any of them fails here and not in the first run.
    """
    harness = load_harness_config(args.config_dir / "harness.yaml")
    gateway = Gateway.from_env(harness)
    factory = (
        AnthropicMessagesClient.for_preview
        if args.dry_run
        else AnthropicMessagesClient.for_gateway
    )
    llm = factory(
        gateway,
        model=harness.llm.endpoint,
        max_tokens=CHECK_MAX_TOKENS,
        effort=harness.effort,
        thinking_display=harness.thinking_display,
    )
    messages: list[dict[str, Any]] = [{"role": "user", "content": CHECK_MESSAGE}]
    if args.dry_run:
        preview = llm.preview(system=CHECK_SYSTEM, messages=messages, tags=CHECK_TAGS)
        print(f"{preview.method} {preview.url}")
        for name, value in sorted(preview.headers.items()):
            print(f"{name}: {value}")
        print(json.dumps(preview.body, indent=2))
        print(f"not sent. The token comes from Databricks profile {gateway.profile}.")
        return EXIT_OK
    response = llm.create(system=CHECK_SYSTEM, messages=messages, tags=CHECK_TAGS)
    text = "".join(
        block.get("text", "")
        for block in response.content
        if block.get("type") == "text"
    )
    print(f"model: {response.model}")
    print(f"stop_reason: {response.stop_reason}")
    print(f"blocks: {[block.get('type') for block in response.content]}")
    print(f"text: {text!r}")
    print(f"usage: {response.usage.as_dict()}")
    print(f"cost_usd: {cost_usd(response.usage, harness.prices)}")
    return EXIT_OK


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pharma-eval", description=__doc__.split("\n")[0]
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
        p.add_argument(
            "--arms", nargs="+", default=["W", "D", "N"], choices=["W", "D", "N"]
        )

    def question_files(p: argparse.ArgumentParser) -> None:
        p.add_argument(
            "--questions",
            type=Path,
            action="append",
            help=f"an eval question file; repeatable; default {DEFAULT_QUESTIONS}",
        )
        p.add_argument(
            "--holdout-questions",
            type=Path,
            action="append",
            default=[],
            help="a holdout question file; repeatable; runs in the same batch",
        )

    run = sub.add_parser("run", help="run a batch against the real platforms and API")
    common(run)
    question_files(run)
    run.add_argument("--batch", required=True)
    run.add_argument("--ids", nargs="*", help="question ids; default all")
    run.add_argument("--replicates", type=int, default=5)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--results-root", type=Path, default=DEFAULT_RESULTS)
    run.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    run.add_argument("--golden", type=Path, default=DEFAULT_GOLDEN)
    run.add_argument(
        "--holdout-golden",
        type=Path,
        default=DEFAULT_HOLDOUT_GOLDEN,
        help="the holdout key, checked when the batch has holdout questions",
    )
    run.add_argument("--dbx-snapshot", type=Path, default=DEFAULT_DBX_SNAPSHOT)
    run.add_argument(
        "--layer-snapshot",
        action="append",
        default=[],
        metavar="ARM=HASH",
        help="required for arm D",
    )
    run.add_argument(
        "--rerun-infra",
        action="store_true",
        help="re-run only runs whose last attempt failed for an infra reason",
    )
    run.set_defaults(func=cmd_run)

    sched = sub.add_parser("schedule", help="print the interleaved run order")
    common(sched)
    question_files(sched)
    sched.add_argument("--batch", required=True)
    sched.add_argument("--ids", nargs="*")
    sched.add_argument("--replicates", type=int, default=5)
    sched.add_argument("--seed", type=int, default=0)
    sched.set_defaults(func=cmd_schedule)

    dry = sub.add_parser("dry-run", help="every arm on one dev question with fakes")
    common(dry)
    dry.add_argument("--questions", type=Path, default=DEFAULT_DEV_QUESTIONS)
    dry.add_argument("--question-id", default="DEV01")
    dry.add_argument("--results-dir", type=Path, required=True)
    dry.set_defaults(func=cmd_dry_run)

    check = sub.add_parser(
        "gateway-check", help="send one short message through the AI Gateway"
    )
    check.add_argument("--config-dir", type=Path, default=DEFAULT_CONFIG)
    check.add_argument(
        "--dry-run",
        action="store_true",
        help="print the request with the token redacted, and send nothing",
    )
    check.set_defaults(func=cmd_gateway_check)
    return parser


def main(argv: list[str] | None = None) -> int:
    load_settings("pharma-eval")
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
