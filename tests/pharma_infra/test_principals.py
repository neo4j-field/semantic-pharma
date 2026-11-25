"""``pharma-infra fabric principals`` over replayed Graph fixtures and a fake fab."""

from __future__ import annotations

import stat
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import pytest
from pydantic import JsonValue

from pharma_eval.records import Role
from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.fabric import principals
from pharma_load.azure_auth import AzureAuth
from pharma_settings import read_env_file, update_env

from ..azure_replay import (
    Fixture,
    ReplayTransport,
    StaticAsyncCredential,
    StaticCredential,
    load_fixture,
)
from .conftest import ContextFactory, FakeShell
from .graph_replay import GraphReplay, at

GRAPH = "https://graph.microsoft.com/v1.0"
ME, TENANT, GROUP = (
    f"00000000-0000-0000-0000-0000000000{n}" for n in ("a1", "e1", "d1")
)
GROUP_FILTER = f"{GRAPH}/groups?$filter=displayName eq 'pharma-fabric-sps'"
ENV = {"FABRIC_WORKSPACE_NAME": "ws"}
TENANT_KEY = "AZURE_TENANT_ID"
Run = Callable[..., int]


@dataclass(frozen=True)
class Ids:
    """One role's app, object, service principal and fake secret."""

    role: Role
    name: str
    app: str
    obj: str
    sp: str
    secret: str

    @property
    def keys(self) -> tuple[str, str]:
        prefix = f"PHARMA_FABRIC_{self.role.value}"
        return f"{prefix}_CLIENT_ID", f"{prefix}_CLIENT_SECRET"

    @property
    def slot(self) -> str:
        return self.role.value.lower().replace("_", "-")


def _id(index: int, kind: str) -> str:
    return f"00000000-0000-0000-0000-{index:08x}{kind}"


ROLES = [
    Ids(role, f"pharma-sp-{role.value.lower().replace('_', '-')}",
        _id(i, "00b1"), _id(i, "00b2"), _id(i, "00c1"), f"fake-secret-{i}")
    for i, role in enumerate(Role)
]  # fmt: skip


def _fx(name: str, method: str = "", url: str = "", **body: JsonValue) -> Fixture:
    """A docs fixture, re-addressed when ``url`` is given, ``body`` merged in."""
    fixture = load_fixture("graph", name)
    if url:
        fixture = at(fixture, method, url)
    if not body:
        return fixture
    assert isinstance(fixture.response.body, dict)
    merged = {**fixture.response.body, **body}
    response = fixture.response.model_copy(update={"body": merged})
    return fixture.model_copy(update={"response": response})


def _first(name: str, **item: JsonValue) -> list[JsonValue]:
    """A one-item ``value`` from fixture ``name``, with ``item`` merged in."""
    body = load_fixture("graph", name).response.body
    assert isinstance(body, dict) and isinstance(body["value"], list)
    first = body["value"][0]
    assert isinstance(first, dict)
    return [{**first, **item}]


def _app_filter(r: Ids) -> str:
    return f"{GRAPH}/applications?$filter=displayName eq '{r.name}'"


def _sp_filter(r: Ids) -> str:
    return f"{GRAPH}/servicePrincipals?$filter=appId eq '{r.app}'"


def _none(url: str) -> Fixture:
    return at(load_fixture("graph", "applications_none"), "GET", url)


def _owners(url: str, *, mine: bool) -> Fixture:
    """An owner list with the signed-in user in it, or with only someone else."""
    return _fx("group_owners" if mine else "app_owners_page3", "GET", url)


def _member(r: Ids, *, member: bool) -> Fixture:
    url = f"{GRAPH}/directoryObjects/{r.sp}/checkMemberGroups"
    return _fx("check_member_groups", "POST", url, value=[GROUP] if member else [])


def _no_content(method: str, path: str) -> Fixture:
    return _fx("no_content", method, f"{GRAPH}{path}")


def _known_app(r: Ids) -> list[Fixture]:
    """The app and its service principal exist, and the signed-in user owns it."""
    return [
        _fx("applications_by_name", "GET", _app_filter(r),
            value=_first("applications_by_name", id=r.obj, appId=r.app)),
        _owners(f"{GRAPH}/applications/{r.obj}/owners", mine=True),
        _fx("service_principals_by_app", "GET", _sp_filter(r),
            value=_first("service_principals_by_app", id=r.sp, appId=r.app)),
    ]  # fmt: skip


def _known_group(*, mine: bool = True) -> list[Fixture]:
    return [
        load_fixture("graph", "groups_by_name"),
        _owners(f"{GRAPH}/groups/{GROUP}/owners", mine=mine),
    ]


def _start() -> list[Fixture]:
    return [load_fixture("graph", "me"), load_fixture("graph", "organization")]


def _new_tenant() -> list[Fixture]:
    """Nothing exists yet: every object is created."""
    found = [*_start(), _none(GROUP_FILTER), load_fixture("graph", "group_create"),
             _owners(f"{GRAPH}/groups/{GROUP}/owners", mine=False),
             _no_content("POST", f"/groups/{GROUP}/owners/$ref")]  # fmt: skip
    for r in ROLES:
        lookup = f"{GRAPH}/applications(appId='{r.app}')?$select=id"
        found += [
            _none(_app_filter(r)),
            _fx("application_create", id=r.obj, appId=r.app, displayName=r.name),
            _none(_sp_filter(r)),
            _fx("service_principal_create", id=r.sp, appId=r.app),
            _no_content("POST", f"/groups/{GROUP}/members/$ref"),
            _fx("application_object_id", "GET", lookup, id=r.obj),
            _fx("add_password", "POST", f"{GRAPH}/applications/{r.obj}/addPassword",
                secretText=r.secret),
        ]  # fmt: skip
    return found


@pytest.fixture
def served() -> Iterator[GraphReplay]:
    """Add fixtures to ``served.unused``; each must be requested by the end."""
    replay = GraphReplay([])
    yield replay
    replay.assert_all_used()


@pytest.fixture
def run(make_ctx: ContextFactory, served: GraphReplay) -> Run:
    """Run an action over ``served`` and the fake fab."""

    def go(action: str, env: dict[str, str] = ENV, *, dry_run: bool = False) -> int:
        auth = AzureAuth(
            StaticCredential(),
            ReplayTransport([]),
            graph_credential=StaticAsyncCredential(),
            graph_transport=httpx.MockTransport(served),
        )
        return principals.run(make_ctx(env, dry_run=dry_run, azure=auth), action)

    return go


def _writes(served: GraphReplay) -> list[tuple[str, str]]:
    """Every request that changes state, as (method, path under /v1.0)."""
    return [
        (s.method, s.path.removeprefix("/v1.0"))
        for s in served.sent
        if s.method != "GET" and not s.path.endswith("/checkMemberGroups")
    ]


def _fab(shell: FakeShell, verb: str) -> list[list[str]]:
    return [c for c in shell.calls if c[:3] == ["fab", "acl", verb]]


def _seed(tmp_path: Path, *roles: Ids, **extra: str) -> None:
    values = {TENANT_KEY: TENANT, **extra}
    for r in roles:
        values |= dict(zip(r.keys, (r.app, r.secret), strict=True))
    update_env(values, tmp_path / ".env")


def test_create_makes_every_role(
    run: Run, served: GraphReplay, shell: FakeShell, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    first = ROLES[0]
    update_env({first.keys[0]: "old-app", first.keys[1]: "old", "OTHER": "kept"},
               tmp_path / ".env")  # fmt: skip
    served.unused += _new_tenant()
    day = datetime.now(UTC).date() + timedelta(days=7)
    assert run("create", {**ENV, "FABRIC_PRINCIPAL_SECRET_DAYS": "7"}) == 0

    env_file = tmp_path / ".env"
    expected = {TENANT_KEY: TENANT, "OTHER": "kept"}
    for r in ROLES:
        expected |= dict(zip(r.keys, (r.app, r.secret), strict=True))
    assert read_env_file(env_file) == expected
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    per_role = [
        [("POST", "/applications"), ("POST", "/servicePrincipals"),
         ("POST", f"/groups/{GROUP}/members/$ref"),
         ("POST", f"/applications/{r.obj}/addPassword")]
        for r in ROLES
    ]  # fmt: skip
    assert _writes(served) == [
        ("POST", "/groups"),
        ("POST", f"/groups/{GROUP}/owners/$ref"),
        *(write for role in per_role for write in role),
    ]
    posts = [s for s in served.sent if s.method == "POST"]
    refs = [s.body for s in posts if s.path.endswith("/$ref")]
    assert refs == [{"@odata.id": f"{GRAPH}/directoryObjects/{i}"}
                    for i in (ME, *(r.sp for r in ROLES))]  # fmt: skip
    apps = [s.body for s in posts if s.path == "/v1.0/applications"]
    assert [b["displayName"] for b in apps if isinstance(b, dict)] == [
        r.name for r in ROLES
    ]
    sps = [s.body for s in posts if s.path == "/v1.0/servicePrincipals"]
    assert [b["appId"] for b in sps if isinstance(b, dict)] == [r.app for r in ROLES]
    secret = {"displayName": "pharma-infra", "endDateTime": f"{day}T00:00:00+00:00"}
    added = [s.body for s in posts if s.path.endswith("/addPassword")]
    assert added == [{"passwordCredential": secret}] * len(ROLES)
    assert [c[3:] for c in _fab(shell, "set")] == [
        ["ws.Workspace", "-I", r.sp, "-R", "Viewer", "-f"] for r in ROLES
    ]
    captured = capsys.readouterr()
    assert not any(r.secret in captured.out + captured.err for r in ROLES)


def test_create_again_keeps_the_stored_secrets(
    run: Run, served: GraphReplay, shell: FakeShell, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    _seed(tmp_path, *ROLES)
    before = read_env_file(tmp_path / ".env")
    served.unused += [*_start(), *_known_group()]
    for r in ROLES:
        served.unused += [*_known_app(r), _member(r, member=True)]
    run("create")
    assert _writes(served) == []
    assert read_env_file(tmp_path / ".env") == before
    assert [c[5] for c in _fab(shell, "set")] == [r.sp for r in ROLES]
    err = capsys.readouterr().err
    assert err.count("already holds a secret") == len(ROLES)
    assert "Wrote" not in err


def _checks(served: GraphReplay) -> list[str]:
    """The service principal ids sent to checkMemberGroups, in order."""
    return [
        s.path.split("/")[3]
        for s in served.sent
        if s.path.endswith("/checkMemberGroups")
    ]


def test_create_adds_a_new_sp_to_the_group_without_checking(
    run: Run, served: GraphReplay
) -> None:
    # Graph can lag on checkMemberGroups for an object made seconds before.
    served.unused += _new_tenant()
    run("create")
    assert _checks(served) == []
    members = [w for w in _writes(served) if w[1] == f"/groups/{GROUP}/members/$ref"]
    assert len(members) == len(ROLES)


def test_create_checks_membership_for_an_existing_sp(
    run: Run, served: GraphReplay, tmp_path: Path
) -> None:
    _seed(tmp_path, *ROLES)
    served.unused += [*_start(), *_known_group()]
    added = _no_content("POST", f"/groups/{GROUP}/members/$ref")
    for r in ROLES:
        served.unused += [*_known_app(r), _member(r, member=False), added]
    run("create")
    assert _checks(served) == [r.sp for r in ROLES]
    assert _writes(served) == [("POST", f"/groups/{GROUP}/members/$ref")] * len(ROLES)


def test_create_refuses_an_app_someone_else_owns(run: Run, served: GraphReplay) -> None:
    r = ROLES[0]
    theirs = _owners(f"{GRAPH}/applications/{r.obj}/owners", mine=False)
    served.unused += [*_start(), *_known_group(), _known_app(r)[0], theirs]
    with pytest.raises(InfraError) as raised:
        run("create")
    assert str(raised.value) == (
        f"Entra app {r.name} ({r.app}) exists but you do not own it. "
        "Pick another name in eval/config/principals.yaml or ask its owner."
    )
    assert _writes(served) == []


def test_create_refuses_two_apps_with_one_name(run: Run, served: GraphReplay) -> None:
    r = ROLES[0]
    two = at(load_fixture("graph", "applications_duplicate"), "GET", _app_filter(r))
    served.unused += [*_start(), *_known_group(), two]
    with pytest.raises(InfraError) as raised:
        run("create")
    assert str(raised.value) == (
        f"GET /applications?$filter=displayName eq '{r.name}' "
        "returned 2 matches; expected at most one"
    )
    assert _writes(served) == []


def test_a_denied_lookup_raises(run: Run, served: GraphReplay) -> None:
    served.unused += [*_start(), load_fixture("graph", "error_403")]
    with pytest.raises(InfraError) as raised:
        run("create")
    assert str(raised.value) == (
        "GET /groups?$filter=displayName eq 'pharma-fabric-sps' failed: "
        "403 Authorization_RequestDenied: "
        "Insufficient privileges to complete the operation."
    )
    assert _writes(served) == []


DENIED = (
    "403 Authorization_RequestDenied: "
    "Insufficient privileges to complete the operation."
)


def test_a_failed_sp_lookup_raises_and_creates_nothing(
    run: Run, served: GraphReplay
) -> None:
    # A failed lookup never reads as "no service principal".
    r = ROLES[0]
    denied = at(load_fixture("graph", "error_403"), "GET", _sp_filter(r))
    served.unused += [*_start(), *_known_group(), *_known_app(r)[:2], denied]
    with pytest.raises(InfraError) as raised:
        run("create")
    assert str(raised.value) == (
        f"GET /servicePrincipals?$filter=appId eq '{r.app}' failed: {DENIED}"
    )
    assert _writes(served) == []


def test_a_failed_member_check_raises_and_adds_nothing(
    run: Run, served: GraphReplay
) -> None:
    # A failed check never reads as "not a member".
    r = ROLES[0]
    url = f"{GRAPH}/directoryObjects/{r.sp}/checkMemberGroups"
    denied = at(load_fixture("graph", "error_403"), "POST", url)
    served.unused += [*_start(), *_known_group(), *_known_app(r), denied]
    with pytest.raises(InfraError) as raised:
        run("create")
    assert str(raised.value) == (
        f"POST /directoryObjects/{r.sp}/checkMemberGroups failed: {DENIED}"
    )
    assert _checks(served) == [r.sp]
    assert _writes(served) == []


def test_create_checks_the_secret_lifetime(run: Run) -> None:
    with pytest.raises(InfraError, match="1 to 365"):
        run("create", {**ENV, "FABRIC_PRINCIPAL_SECRET_DAYS": "400"})


def _plus_lines(err: str) -> list[str]:
    return [line for line in err.splitlines() if line.startswith("+ ")]


def test_create_dry_run_sends_nothing(
    run: Run, served: GraphReplay, shell: FakeShell, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    assert run("create", dry_run=True) == 0
    assert (served.sent, shell.calls) == ([], [])
    assert not (tmp_path / ".env").exists()
    expected = ["+ GET /me", "+ GET /organization",
                "+ GET /groups?$filter=displayName eq 'pharma-fabric-sps'",
                "+ POST /groups", "+ GET /groups/<group-id>/owners"]  # fmt: skip
    for r in ROLES:
        app = f"<app-id-{r.slot}>"
        expected += [
            f"+ GET /applications?$filter=displayName eq '{r.name}'",
            "+ POST /applications",
            f"+ GET /servicePrincipals?$filter=appId eq '{app}'",
            "+ POST /servicePrincipals",
            "+ POST /groups/<group-id>/members/$ref",
            f"+ GET /applications(appId='{app}')?$select=id",
            "+ POST /applications/<app-object-id>/addPassword",
        ]
    expected += [f"+ fab acl set ws.Workspace -I '<sp-object-id-{r.slot}>' "
                 "-R Viewer -f" for r in ROLES]  # fmt: skip
    err = capsys.readouterr().err
    assert _plus_lines(err) == expected
    assert "[dry-run] Would write" in err


def test_show_prints_expiries_and_never_a_secret(
    run: Run, served: GraphReplay, shell: FakeShell, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    first = ROLES[0]
    _seed(tmp_path, first)
    passwords = f"{GRAPH}/applications(appId='{first.app}')?$select=passwordCredentials"
    served.unused += [load_fixture("graph", "me"), *_known_group()[:1],
                      *_known_app(first),
                      _fx("application_passwords", "GET", passwords),
                      *(_none(_app_filter(r)) for r in ROLES[1:])]  # fmt: skip
    run("show")
    captured = capsys.readouterr()
    assert captured.out.splitlines() == [
        f"FIELD_SALES: {first.name} app {first.app} sp {first.sp} secrets expire "
        "2026-12-24T00:00:00+00:00, 2027-01-23T00:00:00+00:00 in .env: yes",
        *(f"{r.role.value}: {r.name} missing" for r in ROLES[1:]),
    ]
    assert f"Group pharma-fabric-sps: {GROUP}" in captured.err
    assert first.secret not in captured.out + captured.err
    assert shell.calls == [["fab", "acl", "ls", "ws.Workspace"]]


def test_a_real_run_needs_only_fab_on_path(
    run: Run, served: GraphReplay, tmp_path: Path
) -> None:
    # make_ctx stubs az and fab. Graph replaces az, so a real run with az
    # gone must not raise "az is not installed".
    (tmp_path / "bin" / "az").unlink()
    first = ROLES[0]
    _seed(tmp_path, first)
    passwords = f"{GRAPH}/applications(appId='{first.app}')?$select=passwordCredentials"
    served.unused += [load_fixture("graph", "me"), *_known_group()[:1],
                      *_known_app(first),
                      _fx("application_passwords", "GET", passwords),
                      *(_none(_app_filter(r)) for r in ROLES[1:])]  # fmt: skip
    assert run("show") == 0


def _emptied() -> dict[str, str]:
    return dict.fromkeys([TENANT_KEY, *(k for r in ROLES for k in r.keys)], "")


def test_delete_removes_roles_apps_group_and_keys(
    run: Run, served: GraphReplay, shell: FakeShell, tmp_path: Path
) -> None:
    _seed(tmp_path, *ROLES, OTHER="kept")
    served.unused.append(load_fixture("graph", "me"))
    for r in ROLES:
        delete = _no_content("DELETE", f"/applications(appId='{r.app}')")
        served.unused += [*_known_app(r), delete]
    served.unused += [*_known_group(), _no_content("DELETE", f"/groups/{GROUP}")]
    run("delete")
    assert _writes(served) == [
        *(("DELETE", f"/applications(appId='{r.app}')") for r in ROLES),
        ("DELETE", f"/groups/{GROUP}"),
    ]
    assert [c[3:] for c in _fab(shell, "rm")] == [
        ["ws.Workspace", "-I", r.sp, "-f"] for r in ROLES
    ]
    assert read_env_file(tmp_path / ".env") == {**_emptied(), "OTHER": "kept"}


def test_delete_keeps_a_group_it_does_not_own(
    run: Run, served: GraphReplay, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    served.unused += [load_fixture("graph", "me"),
                      *(_none(_app_filter(r)) for r in ROLES),
                      *_known_group(mine=False)]  # fmt: skip
    run("delete")
    assert _writes(served) == []
    err = capsys.readouterr().err
    assert (
        f"WARN: Group pharma-fabric-sps ({GROUP}) is not yours. Not deleting it." in err
    )
    assert read_env_file(tmp_path / ".env") == _emptied()


def test_delete_dry_run_sends_nothing(
    run: Run, served: GraphReplay, shell: FakeShell, tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:  # fmt: skip
    assert run("delete", dry_run=True) == 0
    assert (served.sent, shell.calls) == ([], [])
    assert not (tmp_path / ".env").exists()
    expected = ["+ GET /me"]
    for r in ROLES:
        app, sp = f"<app-id-{r.slot}>", f"<sp-object-id-{r.slot}>"
        expected += [
            f"+ GET /applications?$filter=displayName eq '{r.name}'",
            f"+ GET /servicePrincipals?$filter=appId eq '{app}'",
            f"+ fab acl rm ws.Workspace -I '{sp}' -f",
            f"+ DELETE /applications(appId='{app}')",
        ]
    expected += ["+ GET /groups?$filter=displayName eq 'pharma-fabric-sps'",
                 "+ DELETE /groups/<group-id>"]  # fmt: skip
    err = capsys.readouterr().err
    assert _plus_lines(err) == expected
    assert "[dry-run] Would write" in err


def test_cli_parses_principals() -> None:
    args = cli.build_parser().parse_args(["fabric", "principals", "show"])
    assert (args.command, args.action) == ("principals", "show")
