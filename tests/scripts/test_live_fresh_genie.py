"""Behavior of scripts/live/fresh_genie.py on fakes, rules 1 to 6, 8, 10, 11,
13 and 14 of docs/b3/briefs/r4-fresh-genie.md. No test makes a live call."""

import hashlib
import importlib
import json
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
from databricks.sdk.errors import DatabricksError
from databricks.sdk.service.dashboards import GenieListSpacesResponse, GenieSpace
from databricks.sdk.service.iam import AccessControlRequest, PermissionLevel

from pharma_infra.core.context import Context
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID
from pharma_semantic.databricks import common
from pharma_settings import read_env_file
from pharma_settings.resources import BENCHMARK_ROLES, DEFAULT_NAMES, ResourceNames

REPO = Path(__file__).resolve().parents[2]
FIXTURES = REPO / "tests" / "pharma_semantic_shared" / "fixtures"
NEW_ID = "01f1new0space0id"
OLD_ID = "01f1old0space0id"
PARENT = "/Workspace/Shared/b3"
SERIALIZED = json.dumps({"instructions": {"sql_functions": []}, "version": 2})
TITLE = f"{DEFAULT_NAMES.genie_title} (B3 arm G)"
OTHER = GenieSpace(space_id=OLD_ID, title=DEFAULT_NAMES.genie_title, parent_path=PARENT)
CERTIFIED = ("shortest_bom_path", "check_policy", "trace_supply_exposure")
Run = tuple[object, list[str], Path]
Runner = Callable[..., Run]


def _space(parent: str) -> GenieSpace:
    return GenieSpace(space_id=OLD_ID, title=TITLE, parent_path=parent)


class Workspace:
    """Fake genie and permissions APIs; any other call raises AttributeError."""

    def __init__(self, spaces: list[GenieSpace], fail_grant: bool = False) -> None:
        self.genie = self.permissions = self
        self.spaces, self.fail_grant = spaces, fail_grant
        self.calls: list[str] = []
        self.created: dict[str, str] = {}
        self.granted: list[tuple[str | None, PermissionLevel | None]] = []

    def list_spaces(self, page_token: str | None = None) -> GenieListSpacesResponse:
        self.calls.append("list_spaces")
        half = len(self.spaces) // 2
        if page_token is None and half:
            first = self.spaces[:half]
            return GenieListSpacesResponse(next_page_token="2", spaces=first)  # noqa: S106
        return GenieListSpacesResponse(spaces=self.spaces[half if page_token else 0 :])

    def create_space(self, warehouse_id: str, serialized: str, **kw: str) -> GenieSpace:
        self.calls.append("create_space")
        self.created = {"warehouse_id": warehouse_id, "serialized": serialized, **kw}
        return GenieSpace(space_id=NEW_ID, title=kw["title"])

    def update(
        self, kind: str, space_id: str, access_control_list: list[AccessControlRequest]
    ) -> None:
        self.calls.append("permissions.update")
        if self.fail_grant:
            raise DatabricksError(f"cannot update space {space_id}")
        assert (kind, space_id) == ("genie", NEW_ID)
        self.granted = [(a.group_name, a.permission_level) for a in access_control_list]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(REPO / "scripts" / "live"))
    monkeypatch.delitem(sys.modules, "fresh_genie", raising=False)
    return importlib.import_module("fresh_genie")


@pytest.fixture
def run(script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Runner:
    """Run main on a fake. ``refuse`` names the guard check that refuses."""

    def runner(
        ws: Workspace, env: dict[str, str] | None = None, refuse: str = "", **body: str
    ) -> Run:
        env_file = tmp_path / "pharma.env"
        env_file.write_text(f"A=1\nPHARMA_GENIE_SPACE_ID={OLD_ID}\nB=2\n")
        settings = {"DATABRICKS_WAREHOUSE_ID": "wh-bench", "GENIE_PARENT_PATH": PARENT}
        settings |= {"PHARMA_GENIE_SPACE_ID": OLD_ID, "PHARMA_ENV_FILE": str(env_file)}
        steps: list[str] = []

        def check(name: str) -> Callable[[], None]:
            return lambda: steps.append(name) if refuse != name else sys.exit(name)

        def create(**kw: object) -> Context:
            steps.append("settings")
            return Context(env=settings | (env or {}), make_workspace=lambda e: ws)

        monkeypatch.setattr(script.guard, "require_ready", check("ready"))
        monkeypatch.setattr(script.guard, "require_data", check("data"), raising=False)
        monkeypatch.setattr(script.Context, "create", create)
        made = script.SpaceBody("d", body.get("serialized", SERIALIZED))
        monkeypatch.setattr(script, "space_body", lambda manifest, data: made)
        with pytest.raises(SystemExit) as stop:
            script.main()
        return stop.value.code, steps, env_file

    return runner


@pytest.mark.parametrize(
    ("env", "parents", "refuse", "steps"),
    [
        ({}, [], "ready", []),
        ({}, [], "data", ["ready"]),
        ({"DATABRICKS_WAREHOUSE_ID": SHARED_WAREHOUSE_ID}, [], "", ["settings"]),
        ({}, ["/Shared/b3"], "", ["settings"]),
        ({"GENIE_PARENT_PATH": ""}, ["/Users/x"], "", ["settings"]),
        ({"PHARMA_GENIE_SPACE_TITLE": TITLE}, [], "", ["settings"]),
    ],
)
def test_refusals_before_any_write(
    run: Runner, env: dict[str, str], parents: list[str], refuse: str, steps: list[str]
) -> None:
    """Rules 1, 2 and 11: guard, then data, then each refusal before any write."""
    ws = Workspace([*map(_space, [*parents, "/Users/y"]), OTHER])
    code, done, env_file = run(ws, env, refuse)
    assert code not in {0, None}
    assert done == (["ready", "data", *steps] if steps == ["settings"] else steps)
    assert set(ws.calls) <= {"list_spaces"}
    assert f"PHARMA_GENIE_SPACE_ID={OLD_ID}" in env_file.read_text()


def test_repo_body_lists_no_store_function(script: ModuleType) -> None:
    """Rule 3 on the body compiled from the repo, as pharma-dbx deploy does it."""
    body = script.space_body(FIXTURES / "manifest.json", FIXTURES)
    names = ResourceNames.from_env()
    assert script.store_functions(body, names) == []
    listed = json.loads(body.serialized)["instructions"]["sql_functions"]
    certified = {names.physical(f"{common.TOOLS_SCHEMA}.{n}") for n in CERTIFIED}
    assert certified <= {f["identifier"] for f in listed}


@pytest.mark.parametrize("store", ["TABLE_DOCS", "JOIN_PATHS", "CONTEXT_STORE"])
def test_a_store_function_is_refused(run: Runner, store: str) -> None:
    """Rule 3: each of D's store functions stops the script before any call."""
    function: str = getattr(common, f"{store}_FUNCTION")
    listed = [{"identifier": ResourceNames.from_env().physical(function)}]
    ws = Workspace([])
    body = json.dumps({"instructions": {"sql_functions": listed}})
    code, _, _ = run(ws, serialized=body)
    assert function.rsplit(".", 1)[1] in str(code)
    assert ws.calls == []


def test_create_grant_id_hidden_hash_printed(
    run: Runner, script: ModuleType, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rules 1, 2, 4 to 6, 13 and 14: one create, CAN_RUN per role group, the id
    only in the env file, the hash printed and no tracked file changed."""
    before = script.guard.git("status", "--porcelain")
    ws = Workspace([_space("/Users/x"), OTHER])
    code, _, env_file = run(ws)
    assert (code, script.TITLE) == (0, TITLE)
    assert ws.calls == ["list_spaces"] * 2 + ["create_space", "permissions.update"]
    sent = {"warehouse_id": "wh-bench", "serialized": SERIALIZED, "title": TITLE}
    assert ws.created == sent | {"description": "d", "parent_path": PARENT}
    assert ws.granted == [(group, PermissionLevel.CAN_RUN) for group in BENCHMARK_ROLES]
    printed = "".join(capsys.readouterr())
    assert [i for i in (NEW_ID, OLD_ID) if i in printed] == []
    digest = hashlib.sha256(SERIALIZED.encode()).hexdigest()
    assert f"serialized space sha256 {digest}" in printed.splitlines()
    saved = read_env_file(env_file)
    assert saved == {"A": "1", "PHARMA_GENIE_SPACE_ID": NEW_ID, "B": "2"}
    assert script.guard.git("status", "--porcelain") == before


def test_a_failure_after_the_create_says_where_the_id_is(
    run: Runner, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rule 8: the grant fails, the message hides the id, the env file holds it."""
    code, _, env_file = run(Workspace([], fail_grant=True))
    assert "space exists and the env file holds its id" in str(code)
    assert NEW_ID not in "".join(capsys.readouterr()) + str(code)
    assert read_env_file(env_file)["PHARMA_GENIE_SPACE_ID"] == NEW_ID
