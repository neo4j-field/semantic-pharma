"""Behavior of the deploy and its live key check, with fakes and no live call."""

import importlib.util
import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
import yaml

from pharma_infra.core.context import Context
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID
from pharma_infra.fabric.workspace import DEFAULT_LAKEHOUSE
from pharma_load.engines import EngineError
from pharma_semantic.databricks.deploy import select_steps

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
_ENV = {
    "DATABRICKS_WAREHOUSE_ID": "wh-bench",
    "PHARMA_GENIE_SPACE_ID": "space-1",
    "PHARMA_DBX_DATA_CATALOG": "pharma_b2",
    "PHARMA_DBX_FOREIGN_CATALOG": "supply_b2",
}
KEY = 98765
FACT: dict[str, object] = {"name": "total", "type": "value", "tolerance": {"abs": 0.5}}
FACT |= {"weight": "main", "key_source": "sql", "prompt": "Quote the sum."}
FACT |= {"key": KEY, "sql": "sql/CQ01.ref.sql"}
SPEC = FACT | {"name": "rule", "key_source": "spec", "sql": "sql/CQ01.ref-2.sql"}
ROUTE: dict[str, object] = {"tables_of_record": {}, "decoy_tables": []}
ROUTE |= {"crossing_keys": []}
QUESTION: dict[str, object] = {"id": "CQ01", "set": "dev", "skill": "C1"}
QUESTION |= {"difficulty": "easy"}
QUESTION |= {"platforms": ["databricks", "fabric"], "hop_count": 0, "role": "r"}
QUESTION |= {"w_answerable": True, "w_answerable_note": "n", "tool_shaped": None}
QUESTION |= {"author": "Claude", "purpose": [], "question": "Which hidden sum?"}
QUESTION |= {"reading": "r", "route_key": ROUTE | {"hop_count": 0}}
QUESTION |= {"answer_schema": [FACT], "forbidden_tables": [], "key_status": "final"}
QUESTION |= {"current_output": {}, "duckdb_seconds": {}, "misreadings": []}
QUESTION |= {"trap_notes": []}
BOTH = "SELECT SUM(units) FROM pharma_demo.core.sales CROSS JOIN supply_demo.dbo.stock"
FABRIC = "SELECT SUM(units) FROM supply_demo.dbo.stock"


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    monkeypatch.setattr(sys, "path", [str(_LIVE), *sys.path])
    spec = importlib.util.spec_from_file_location(
        "deploy_layers", _LIVE / "deploy_layers.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("deploy_layers")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "OUT_DIR", tmp_path / "live-keycheck")
    monkeypatch.setattr(module, "SEALED", tmp_path / "sealed")
    return module


def _space(warehouse_id: str) -> SimpleNamespace:
    space = SimpleNamespace(warehouse_id=warehouse_id)
    return SimpleNamespace(genie=SimpleNamespace(get_space=lambda space_id: space))


DONE = ["guard", "settings", "sign in"]
PASS = [0, 0, 0, 0]
SELECTIONS = [
    ["--only", "build"],
    ["--only", "metadata"],
    ["--section", "domains"],
    ["--section", "genie"],
]


ONLY = ["--key-check-only"]
BENCH = ("wh-bench", "wh-bench")


@pytest.mark.parametrize(
    ("main_argv", "refused", "warehouses", "deploy_codes", "steps"),
    [
        ([], True, BENCH, PASS, ["guard"]),
        ([], False, (SHARED_WAREHOUSE_ID, "wh-bench"), PASS, ["guard", "settings"]),
        ([], False, ("wh-bench", SHARED_WAREHOUSE_ID), PASS, DONE),
        ([], False, BENCH, [2], [*DONE, "deploy"]),
        ([], False, BENCH, [0, 0, 2], [*DONE, *["deploy"] * 3]),
        ([], False, BENCH, PASS, [*DONE, *["deploy"] * 4, "key check"]),
        (ONLY, True, BENCH, PASS, ["guard"]),
        (ONLY, False, (SHARED_WAREHOUSE_ID, "wh-bench"), PASS, ["guard", "settings"]),
        (ONLY, False, ("wh-bench", SHARED_WAREHOUSE_ID), PASS, DONE),
        (ONLY, False, BENCH, PASS, [*DONE, "key check"]),
        (["--deploy-only"], False, BENCH, PASS, []),
    ],
)
def test_guard_refusals_and_a_failed_deploy_stop_before_the_key_check(  # noqa: PLR0913, PLR0917
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    main_argv: list[str],
    refused: bool,
    warehouses: tuple[str, str],
    deploy_codes: list[int],
    steps: list[str],
) -> None:
    """``main_argv`` is the argv main gets. ``warehouses`` is the configured warehouse
    and the Genie space's warehouse. ``deploy_codes`` holds each deploy call's
    exit code, in order."""
    calls: list[str] = []
    argv: list[list[str]] = []

    def ready() -> None:
        calls.append("guard")
        if refused:
            sys.exit("live script refused")

    def sign_in(env: object) -> SimpleNamespace:
        calls.append("sign in")
        return _space(warehouses[1])

    def create(**kw: object) -> Context:
        calls.append("settings")
        env = _ENV | {"DATABRICKS_WAREHOUSE_ID": warehouses[0]}
        return Context(env=env, make_workspace=sign_in)

    def deploy(args: list[str]) -> int:
        calls.append("deploy")
        argv.append(args)
        return deploy_codes[len(argv) - 1]

    def key_check(ctx: Context) -> int:
        calls.append("key check")
        return 0

    monkeypatch.setattr(script.guard, "require_ready", ready)
    monkeypatch.setattr(script.Context, "create", create)
    monkeypatch.setattr(script.cli, "main", deploy)
    monkeypatch.setattr(script, "key_check", key_check)
    with pytest.raises(SystemExit) as stop:
        script.main(main_argv)
    assert calls == steps
    assert (stop.value.code == 0) is ("key check" in steps)
    if not steps:
        assert stop.value.code == 2, "argparse exits 2 on a usage error"
    if argv and deploy_codes[-1]:
        assert stop.value.code == f"deploy failed with exit code {deploy_codes[-1]}"
    assert [args[-2:] for args in argv] == SELECTIONS[: len(argv)]
    for args in argv:
        root = script.guard.ROOT
        assert args[0] == "deploy"
        options = dict(zip(args[1:-2:2], args[2:-2:2], strict=True))
        assert options["--manifest"] == str(root / "data" / "manifest.json")
        assert options["--data"] == str(root / "data")
        assert sorted(options) == [
            "--data",
            "--dev-questions",
            "--knowledge",
            "--manifest",
        ]
        assert all(Path(p).is_relative_to(root) for p in options.values())
        assert all(Path(p).is_absolute() for p in options.values())


def test_key_check_sets_the_default_lakehouse_when_unset(
    monkeypatch: pytest.MonkeyPatch, script: ModuleType
) -> None:
    seen: list[str] = []

    @contextmanager
    def connect(env: dict[str, str]) -> Iterator[object]:
        seen.append(env["FABRIC_LAKEHOUSE_NAME"])
        yield object()

    monkeypatch.setattr(script, "databricks_sql", connect)
    monkeypatch.setattr(script, "fabric_sql", connect)
    assert script.key_check(Context(env=dict(_ENV))) == 0
    assert seen == [DEFAULT_LAKEHOUSE, DEFAULT_LAKEHOUSE]


def test_no_deploy_call_runs_the_knowledge_pages(script: ModuleType) -> None:
    """Each call's filters, applied to a plan with one step per section."""
    sections = [("build", "schemas"), ("metadata", "tag_policies")]
    sections += [("knowledge", s) for s in ("domains", "pages", "genie")]
    plan = {"steps": [{"phase": p, "section": s} for p, s in sections]}
    ran = []
    for args in script.deploy_argv():
        assert "pages" not in args
        parsed = script.cli._parser().parse_args(args)
        selected = select_steps(plan, only=parsed.only, section=parsed.section)
        ran += [step["section"] for _, step in selected]
    assert ran == ["schemas", "tag_policies", "domains", "genie"]


class FakeEngine:
    """Returns rows, raises an error, or takes 31 s on a shared fake clock."""

    def __init__(self, clock: list[float], rows: object) -> None:
        self.clock, self.rows, self.seen = clock, rows, list[str]()

    def query(self, sql: str) -> object:
        self.seen.append(sql)
        self.clock[0] += 31 if self.rows == "slow" else 1
        if isinstance(self.rows, Exception):
            raise self.rows
        return [(KEY,)] if self.rows == "slow" else self.rows


A = "question-author/author"
G = "codex/gpt-fallback"
DBX = "SELECT SUM(units) FROM pharma_b2.core.sales CROSS JOIN supply_b2.dbo.stock"
ONE: tuple[list[str], list[str]] = ([DBX], [])
WRITE = {"ref": "DELETE FROM pharma_demo.core.sales WHERE units > 0"}
INTO = {"ref": "SELECT SUM(units) INTO t FROM pharma_demo.core.sales"}
TRUE = FACT | {"type": "boolean", "tolerance": "exact", "key": True}
FABRIC_BOOL = {"platforms": ["fabric"], "answer_schema": [TRUE]}


@pytest.mark.parametrize(
    ("half", "changes", "rows", "line", "sql"),
    [
        (A, {}, [(KEY + 0.4,)], "CQ01 pass, skipped 0", ONE),
        (A, {}, [(KEY + 0.6,)], "CQ01 fail, skipped 0", ONE),
        (A, {}, [(KEY, 1)], "CQ01 fail, skipped 0", ONE),
        (A, {}, EngineError("no table"), "CQ01 fail, skipped 0", ONE),
        (A, {}, "slow", "CQ01 slow, skipped 0", ONE),
        (A, {"answer_schema": [FACT, SPEC]}, [(KEY,)], "CQ01 pass, skipped 1", ONE),
        (A, {"dropped": True}, [(KEY,)], None, ([], [])),
        (A, WRITE, [(KEY,)], "CQ01 fail, skipped 0", ([], [])),
        (A, INTO, [(KEY,)], "CQ01 fail, skipped 0", ([], [])),
        (
            G,
            {"platforms": ["fabric"]},
            [(KEY,)],
            "CQ01 pass, skipped 0",
            (
                ["SELECT SUM(units) FROM supply_b2.dbo.stock"],
                ["SELECT SUM(units) FROM dbo.stock"],
            ),
        ),
        (
            G,
            FABRIC_BOOL,
            {"databricks": [(True,)], "fabric": [(1,)]},
            "CQ01 pass, skipped 0",
            (
                ["SELECT SUM(units) FROM supply_b2.dbo.stock"],
                ["SELECT SUM(units) FROM dbo.stock"],
            ),
        ),
    ],
)
def test_key_check_prints_one_status_per_question_and_no_content(  # noqa: PLR0913, PLR0917
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    capsys: pytest.CaptureFixture[str],
    half: str,
    changes: dict[str, object],
    rows: object,
    line: str | None,
    sql: tuple[list[str], list[str]],
) -> None:
    folder = script.SEALED / half
    (folder / "questions").mkdir(parents=True)
    question = QUESTION | {k: v for k, v in changes.items() if k != "ref"}
    (folder / "questions" / "CQ01.yaml").write_text(yaml.safe_dump(question))
    (folder / "sql").mkdir()
    ref = changes.get("ref", FABRIC if half == G else BOTH)
    (folder / "sql" / "CQ01.ref.sql").write_text(str(ref))
    clock = [0.0]
    engines = {
        p: FakeEngine(clock, rows[p] if isinstance(rows, dict) else rows)
        for p in ("databricks", "fabric")
    }

    def opener(name: str) -> object:
        @contextmanager
        def connect(env: object) -> Iterator[FakeEngine]:
            assert env == _ENV | {"FABRIC_LAKEHOUSE_NAME": DEFAULT_LAKEHOUSE}
            yield engines[name]

        return connect

    monkeypatch.setattr(script, "monotonic", lambda: clock[0])
    monkeypatch.setattr(script, "databricks_sql", opener("databricks"))
    monkeypatch.setattr(script, "fabric_sql", opener("fabric"))
    code = script.key_check(Context(env=dict(_ENV)))
    out = capsys.readouterr().out.splitlines()
    assert out[:-1] == ([] if line is None else [line])
    assert code == (1 if line and " fail" in line else 0)
    assert (engines["databricks"].seen, engines["fabric"].seen) == sql
    results = Path(out[-1])
    assert results.parent == script.OUT_DIR
    platforms = {q["id"]: sorted(q["seconds"]) for q in json.loads(results.read_text())}
    ran = [p for p, seen in zip(("databricks", "fabric"), sql, strict=True) if seen]
    assert platforms == ({} if line is None else {"CQ01": ran})
    (log,) = script.OUT_DIR.glob("*.log")
    text = "\n".join([*out, log.read_text(), results.read_text()])
    for secret in (
        str(KEY),
        "SELECT",
        "DELETE",
        "units",
        "hidden",
        "Quote",
        "no table",
    ):
        assert secret not in text
