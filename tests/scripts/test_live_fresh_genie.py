"""Behavior of scripts/live/fresh_genie.py on fakes, rules 1 to 14 of
docs/b3/briefs/r4-fresh-genie.md. No test makes a live call."""

import hashlib
import importlib.util
import json
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from databricks.sdk.errors import DatabricksError
from databricks.sdk.service.dashboards import GenieListSpacesResponse, GenieSpace
from databricks.sdk.service.iam import (
    AccessControlRequest,
    AccessControlResponse,
    ComplexValue,
    Group,
    ObjectPermissions,
    Permission,
    PermissionLevel,
    ServicePrincipal,
)

from pharma_infra.core.context import Context
from pharma_infra.core.roles import role_names
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID
from pharma_semantic.databricks.common import (
    CONTEXT_STORE_FUNCTION,
    JOIN_PATHS_FUNCTION,
    TABLE_DOCS_FUNCTION,
    TOOLS_SCHEMA,
)
from pharma_settings import read_env_file
from pharma_settings.resources import BENCHMARK_ROLES, DEFAULT_NAMES, ResourceNames

REPO = Path(__file__).resolve().parents[2]
_LIVE = REPO / "scripts" / "live"
FIXTURES = REPO / "tests" / "pharma_semantic_shared" / "fixtures"
NEW_ID = "01f1new0space0id"
OLD_ID = "01f1old0space0id"
PARENT = "/Workspace/Shared/b3"
SERIALIZED = json.dumps({"instructions": {"sql_functions": []}, "version": 2})
SP = role_names(env={})[0].name
ROLE = BENCHMARK_ROLES[1]
TITLE = f"{DEFAULT_NAMES.genie_title} (B3 arm G)"
CERTIFIED = ("shortest_bom_path", "check_policy", "trace_supply_exposure")
POST_CREATE = "space exists and the env file holds its id"


def _entry(name: str, level: str, *, group: bool = False) -> AccessControlResponse:
    permission = Permission(permission_level=PermissionLevel(level))
    if group:
        return AccessControlResponse(group_name=name, all_permissions=[permission])
    return AccessControlResponse(display_name=name, all_permissions=[permission])


def _space(title: str, parent: str | None) -> GenieSpace:
    return GenieSpace(space_id=OLD_ID, title=title, parent_path=parent)


@dataclass
class Workspace:
    """Records every call. ``parents`` maps a principal to the groups it is in."""

    spaces: list[GenieSpace] = field(default_factory=list)
    parents: dict[str, list[str]] = field(default_factory=dict)
    acl: list[AccessControlResponse] = field(
        default_factory=lambda: [_entry("operator", "CAN_MANAGE")]
    )
    fail_grant: bool = False
    calls: list[str] = field(default_factory=list)
    created: dict[str, str] = field(default_factory=dict)
    granted: list[tuple[str | None, PermissionLevel | None]] = field(
        default_factory=list
    )

    def __getattr__(self, api: str) -> SimpleNamespace:
        if api.startswith("_") or api not in _APIS:
            raise AttributeError(api)
        return _Recorder(self, api)  # type: ignore[return-value]

    def genie_list_spaces(
        self, page_size: int | None = None, page_token: str | None = None
    ) -> GenieListSpacesResponse:
        """Two pages when there are two or more spaces."""
        half = len(self.spaces) // 2
        if page_token is None and half:
            first = self.spaces[:half]
            return GenieListSpacesResponse(next_page_token="2", spaces=first)  # noqa: S106
        return GenieListSpacesResponse(spaces=self.spaces[half if page_token else 0 :])

    def genie_create_space(
        self, warehouse_id: str, serialized_space: str, **kw: str
    ) -> GenieSpace:
        self.created = {"warehouse_id": warehouse_id, "serialized": serialized_space}
        self.created |= kw
        return GenieSpace(space_id=NEW_ID, title=kw["title"])

    def permissions_update(
        self, kind: str, space_id: str, access_control_list: list[AccessControlRequest]
    ) -> None:
        if self.fail_grant:
            raise DatabricksError(f"cannot update space {space_id}")
        assert (kind, space_id) == ("genie", NEW_ID)
        self.granted = [(a.group_name, a.permission_level) for a in access_control_list]
        for group, level in self.granted:
            assert group is not None and level is not None
            self.acl.append(_entry(group, level.value, group=True))

    def permissions_get(self, kind: str, space_id: str) -> ObjectPermissions:
        assert (kind, space_id) == ("genie", NEW_ID)
        return ObjectPermissions(access_control_list=self.acl)

    def groups_get(self, group_id: str) -> Group:
        return Group(display_name=group_id, groups=self._of(group_id))

    def groups_list(self, *, filter: str, attributes: str) -> list[Group]:
        name = filter.split('"')[1]
        return [Group(display_name=name, id=name, groups=self._of(name))]

    def service_principals_list(
        self, *, filter: str, attributes: str
    ) -> list[ServicePrincipal]:
        name = filter.split('"')[1]
        return [ServicePrincipal(display_name=name, groups=self._of(name))]

    def _of(self, name: str) -> list[ComplexValue]:
        return [ComplexValue(display=g, value=g) for g in self.parents.get(name, [])]


_APIS = ("genie", "permissions", "groups", "service_principals", "config")


class _Recorder:
    """One API of the fake. Records each call, then runs ``<api>_<method>``."""

    def __init__(self, workspace: Workspace, api: str) -> None:
        self._workspace = workspace
        self._api = api
        self.host = "https://dbx"

    def __getattr__(self, method: str) -> Callable[..., object]:
        def call(*args: object, **kw: object) -> object:
            self._workspace.calls.append(f"{self._api}.{method}")
            handler: Callable[..., object] = getattr(
                self._workspace, f"{self._api}_{method}"
            )
            return handler(*args, **kw)

        return call


@dataclass
class Run:
    code: int | str | None
    steps: list[str]
    workspace: Workspace
    env_file: Path


Runner = Callable[..., Run]


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location(
        "fresh_genie", _LIVE / "fresh_genie.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("fresh_genie")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def run(script: ModuleType, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Runner:
    """Run main on the fakes. ``refuse`` names the guard check that refuses."""

    def runner(
        env: dict[str, str] | None = None,
        workspace: Workspace | None = None,
        serialized: str = SERIALIZED,
        refuse: str = "",
    ) -> Run:
        env_file = tmp_path / "pharma.env"
        env_file.write_text(f"A=1\nPHARMA_GENIE_SPACE_ID={OLD_ID}\nB=2\n")
        settings = {"DATABRICKS_WAREHOUSE_ID": "wh-bench", "GENIE_PARENT_PATH": PARENT}
        settings |= {"PHARMA_GENIE_SPACE_ID": OLD_ID, "PHARMA_ENV_FILE": str(env_file)}
        settings |= env or {}
        ws = workspace or Workspace()
        steps: list[str] = []

        def check(name: str) -> Callable[[], None]:
            def call() -> None:
                steps.append(name)
                if refuse == name:
                    sys.exit(f"live script refused: {name}")

            return call

        def create(**kw: object) -> Context:
            steps.append("settings")
            return Context(env=settings, make_workspace=lambda env: ws)

        monkeypatch.setattr(script.guard, "require_ready", check("ready"))
        monkeypatch.setattr(script.guard, "require_data", check("data"), raising=False)
        monkeypatch.setattr(script.Context, "create", create)
        body = script.SpaceBody(description="d", serialized=serialized)
        monkeypatch.setattr(script, "space_body", lambda manifest, data: body)
        code: int | str | None = 0
        try:
            script.main()
        except SystemExit as stop:
            code = stop.code
        return Run(code, steps, ws, env_file)

    return runner


@pytest.mark.parametrize(
    ("env", "parents", "refuse", "steps"),
    [
        ({}, [], "ready", ["ready"]),
        ({}, [], "data", ["ready", "data"]),
        ({"DATABRICKS_WAREHOUSE_ID": SHARED_WAREHOUSE_ID}, [], "", ["settings"]),
        ({}, ["/Shared/b3"], "", ["settings"]),
        ({"GENIE_PARENT_PATH": ""}, ["/Users/x"], "", ["settings"]),
        ({"PHARMA_GENIE_SPACE_TITLE": TITLE}, [], "", ["settings"]),
    ],
)
def test_refusals_before_any_write(
    run: Runner,
    env: dict[str, str],
    parents: list[str],
    refuse: str,
    steps: list[str],
) -> None:
    """Rules 1, 2 and 11: guard, then data, then each refusal before any write."""
    held = [_space(TITLE, parent) for parent in parents]
    held.append(_space(DEFAULT_NAMES.genie_title, PARENT))
    done = run(env, Workspace(held), refuse=refuse)
    assert done.code not in {0, None}
    expected = ["ready", "data", *steps] if steps == ["settings"] else steps
    assert done.steps == expected
    assert [c for c in done.workspace.calls if c != "genie.list_spaces"] == []
    assert f"PHARMA_GENIE_SPACE_ID={OLD_ID}" in done.env_file.read_text()


def test_title_is_distinct_and_a_same_title_elsewhere_is_allowed(
    run: Runner, script: ModuleType
) -> None:
    """Rules 1 and 2: with GENIE_PARENT_PATH set, only that folder counts."""
    assert script.TITLE == TITLE
    done = run(workspace=Workspace([_space(TITLE, "/Users/x")]))
    assert done.code == 0
    assert done.workspace.created["title"] == TITLE
    assert done.workspace.created["parent_path"] == PARENT


def test_repo_body_lists_no_store_function(script: ModuleType) -> None:
    """Rule 3 on the body compiled from the repo, as pharma-dbx deploy does it."""
    body = script.space_body(FIXTURES / "manifest.json", FIXTURES)
    names = ResourceNames.from_env()
    assert script.store_functions(body, names) == []
    listed = json.loads(body.serialized)["instructions"]["sql_functions"]
    certified = {names.physical(f"{TOOLS_SCHEMA}.{name}") for name in CERTIFIED}
    assert certified <= {f["identifier"] for f in listed}


@pytest.mark.parametrize(
    "function", [TABLE_DOCS_FUNCTION, JOIN_PATHS_FUNCTION, CONTEXT_STORE_FUNCTION]
)
def test_a_store_function_is_refused_before_the_create(
    run: Runner, function: str
) -> None:
    """Rule 3: each of D's store functions stops the script before any call."""
    listed = [{"id": "1", "identifier": ResourceNames.from_env().physical(function)}]
    done = run(serialized=json.dumps({"instructions": {"sql_functions": listed}}))
    assert function.rsplit(".", 1)[1] in str(done.code)
    assert done.workspace.calls == []


def test_create_only_id_hidden_hash_printed(
    run: Runner, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rules 4, 5, 8 and 13: one create, no update, trash or delete, the id
    only in the env file, and the hash of the space as created."""
    held = [_space(DEFAULT_NAMES.genie_title, PARENT), _space("x", None)]
    done = run(workspace=Workspace(held))
    assert done.code == 0
    calls = done.workspace.calls
    genie = sorted({c for c in calls if c.startswith("genie.")})
    assert genie == ["genie.create_space", "genie.list_spaces"]
    assert calls.count("genie.create_space") == 1
    assert done.workspace.created["warehouse_id"] == "wh-bench"
    assert done.workspace.created["serialized"] == SERIALIZED
    out = capsys.readouterr()
    for space_id in (NEW_ID, OLD_ID):
        assert space_id not in out.out + out.err
    digest = hashlib.sha256(SERIALIZED.encode()).hexdigest()
    assert f"serialized space sha256 {digest}" in out.out.splitlines()
    saved = read_env_file(done.env_file)
    assert saved == {"A": "1", "PHARMA_GENIE_SPACE_ID": NEW_ID, "B": "2"}


def test_role_groups_get_can_run_only(run: Runner) -> None:
    """Rule 6: one grant, CAN_RUN for each role group, nothing higher."""
    done = run()
    assert done.code == 0
    assert done.workspace.calls.count("permissions.update") == 1
    assert done.workspace.granted == [
        (group, PermissionLevel.CAN_RUN) for group in BENCHMARK_ROLES
    ]


@pytest.mark.parametrize(
    ("held", "parents", "named"),
    [
        ([_entry(ROLE, "CAN_MANAGE", group=True)], {}, f"{ROLE}: CAN_MANAGE"),
        ([_entry(SP, "CAN_EDIT")], {}, f"{SP}: CAN_EDIT"),
        (
            [_entry("team", "CAN_EDIT", group=True)],
            {SP: ["inner"], "inner": ["team"]},
            "team: CAN_EDIT",
        ),
        ([], {SP: ["inner"], "inner": ["admins"]}, f"{SP} is a workspace admin"),
        ([], {ROLE: ["admins"]}, f"{ROLE} is a workspace admin"),
    ],
)
def test_learning_check_fails_on_an_editing_role(
    run: Runner,
    capsys: pytest.CaptureFixture[str],
    held: list[AccessControlResponse],
    parents: dict[str, list[str]],
    named: str,
) -> None:
    """Rules 7, 8 and 12: exit 1 after the create, naming principals and levels."""
    workspace = Workspace(parents=parents)
    workspace.acl += held
    done = run(workspace=workspace)
    out = capsys.readouterr()
    assert POST_CREATE in str(done.code)
    assert named in out.out + str(done.code)
    assert NEW_ID not in out.out + out.err + str(done.code)
    reads = ("list", "get", "list_spaces")
    writes = {c for c in done.workspace.calls if not c.endswith(reads)}
    assert writes == {"genie.create_space", "permissions.update"}


def test_a_failure_after_the_create_says_where_the_id_is(
    run: Runner, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rule 8: the grant fails, the message hides the id, the env file holds it."""
    done = run(workspace=Workspace(fail_grant=True))
    assert POST_CREATE in str(done.code)
    out = capsys.readouterr()
    assert NEW_ID not in out.out + out.err + str(done.code)
    assert read_env_file(done.env_file)["PHARMA_GENIE_SPACE_ID"] == NEW_ID


def test_writes_no_tracked_file(run: Runner, script: ModuleType) -> None:
    """Rule 14: git status is the same before and after a run."""
    before = script.guard.git("status", "--porcelain")
    assert run().code == 0
    assert script.guard.git("status", "--porcelain") == before
