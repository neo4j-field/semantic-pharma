"""``pharma-infra databricks principals`` with a fake account client."""

from __future__ import annotations

import re
import stat
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.service.iam import PatchOp, WorkspacePermission

from pharma_infra import cli
from pharma_infra.core.context import InfraConfigError, InfraError
from pharma_infra.databricks import principals
from pharma_settings import read_env_file, update_env

ROLES = ["FIELD_SALES", "COMP_ANALYST", "MARKET_ACCESS", "SUPPLY_PLANNER"]
SP_NAMES = [
    "pharma-sp-field-sales",
    "pharma-sp-comp-analyst",
    "pharma-sp-market-access",
    "pharma-sp-supply-planner",
]
ENV = {
    "DATABRICKS_ACCOUNT_PROFILE": "acct",
    "DATABRICKS_WORKSPACE_ID": "1234",
    "DATABRICKS_HOST": "https://adb-1.azuredatabricks.net",
}


def _name(scim_filter: str) -> str:
    match = re.fullmatch(r'displayName eq "(.+)"', scim_filter)
    assert match, scim_filter
    return match.group(1)


@dataclass
class FakeAccount:
    """An account with groups, service principals, assignments and secrets."""

    groups_by_name: dict[str, str] = field(default_factory=dict)
    sps_by_name: dict[str, tuple[str, str]] = field(default_factory=dict)
    members: dict[str, list[str]] = field(default_factory=dict)
    assignments: list[tuple[int, int, list[WorkspacePermission]]] = field(
        default_factory=list
    )
    secrets: list[tuple[str, str]] = field(default_factory=list)
    calls: list[str] = field(default_factory=list)

    @property
    def groups(self) -> Any:
        return SimpleNamespace(
            list=self._list_groups,
            create=self._create_group,
            patch=self._patch_group,
            delete=self._delete_group,
        )

    @property
    def service_principals(self) -> Any:
        return SimpleNamespace(
            list=self._list_sps, create=self._create_sp, delete=self._delete_sp
        )

    @property
    def workspace_assignment(self) -> Any:
        return SimpleNamespace(update=self._assign)

    @property
    def service_principal_secrets(self) -> Any:
        return SimpleNamespace(create=self._create_secret)

    def _list_groups(self, *, filter: str, attributes: str) -> list[Any]:
        gid = self.groups_by_name.get(_name(filter))
        return [SimpleNamespace(id=gid)] if gid else []

    def _create_group(self, *, display_name: str) -> Any:
        self.calls.append(f"group create {display_name}")
        gid = str(100 + len(self.groups_by_name))
        self.groups_by_name[display_name] = gid
        return SimpleNamespace(id=gid)

    def _patch_group(self, gid: str, *, operations: list[Any], schemas: Any) -> None:
        (op,) = operations
        assert op.op == PatchOp.ADD and op.path == "members"
        self.members.setdefault(gid, []).extend(v["value"] for v in op.value)

    def _delete_group(self, gid: str) -> None:
        self.calls.append(f"group delete {gid}")
        self.groups_by_name = {k: v for k, v in self.groups_by_name.items() if v != gid}

    def _list_sps(self, *, filter: str, attributes: str) -> list[Any]:
        found = self.sps_by_name.get(_name(filter))
        if not found:
            return []
        return [SimpleNamespace(id=found[0], application_id=found[1])]

    def _create_sp(self, *, display_name: str) -> Any:
        self.calls.append(f"sp create {display_name}")
        slug = display_name.removeprefix("pharma-sp-")
        self.sps_by_name[display_name] = (f"sp-{slug}", f"app-{slug}")
        return SimpleNamespace(id=f"sp-{slug}", application_id=f"app-{slug}")

    def _delete_sp(self, sp_id: str) -> None:
        self.calls.append(f"sp delete {sp_id}")
        self.sps_by_name = {k: v for k, v in self.sps_by_name.items() if v[0] != sp_id}

    def _assign(
        self, workspace_id: int, principal_id: int, *, permissions: Any
    ) -> None:
        self.assignments.append((workspace_id, principal_id, permissions))

    def _create_secret(self, sp_id: str, *, lifetime: str) -> Any:
        self.secrets.append((sp_id, lifetime))
        return SimpleNamespace(secret=f"secret-{sp_id}-{len(self.secrets)}")


@pytest.fixture
def account() -> FakeAccount:
    return FakeAccount()


def test_create_makes_groups_principals_and_secrets(
    make_ctx, account, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    assert principals.run(make_ctx(ENV, account=account), "create") == 0
    assert [c for c in account.calls if c.startswith("group create")] == [
        f"group create {role}" for role in ROLES
    ]
    assert [c for c in account.calls if c.startswith("sp create")] == [
        f"sp create {name}" for name in SP_NAMES
    ]
    gid = account.groups_by_name["FIELD_SALES"]
    assert account.members[gid] == ["sp-field-sales"]
    assert account.assignments[0] == (1234, int(gid), [WorkspacePermission.USER])
    assert len(account.assignments) == 4
    assert account.secrets[0] == ("sp-field-sales", "7776000s")

    env_file = tmp_path / ".env"
    values = read_env_file(env_file)
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == "app-field-sales"
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"] == "secret-sp-field-sales-1"
    assert values["PHARMA_DBX_SUPPLY_PLANNER_CLIENT_ID"] == "app-supply-planner"
    assert values["DATABRICKS_HOST"] == ENV["DATABRICKS_HOST"]
    assert len(values) == 9
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    captured = capsys.readouterr()
    assert "secret-sp" not in captured.out + captured.err
    assert "Next: pharma-infra databricks grants" in captured.err


def test_create_again_reuses_everything_and_keeps_secrets(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    before = read_env_file(tmp_path / ".env")
    account.calls.clear()
    account.secrets.clear()
    principals.run(make_ctx(ENV, account=account), "create")
    assert account.calls == []
    assert account.secrets == []
    assert read_env_file(tmp_path / ".env") == before


def test_create_replaces_a_stale_secret(make_ctx, account, tmp_path) -> None:  # type: ignore[no-untyped-def]
    """A stored client id that is not the principal's application id is stale."""
    env_file = tmp_path / ".env"
    update_env(
        {"DATABRICKS_HOST": "https://kept", "OTHER": "kept",
         "PHARMA_DBX_FIELD_SALES_CLIENT_ID": "old-app",
         "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET": "old-secret",
         "PHARMA_DBX_COMP_ANALYST_CLIENT_ID": "app-comp-analyst",
         "PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET": "current"},
        env_file,
    )  # fmt: skip
    account.sps_by_name["pharma-sp-comp-analyst"] = (
        "sp-comp-analyst",
        "app-comp-analyst",
    )
    principals.run(make_ctx(ENV, account=account), "create")
    values = read_env_file(env_file)
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == "app-field-sales"
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"].startswith("secret-")
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET"] == "current"
    assert values["DATABRICKS_HOST"] == "https://kept"
    assert values["OTHER"] == "kept"
    made = [sp_id for sp_id, _ in account.secrets]
    assert made == ["sp-field-sales", "sp-market-access", "sp-supply-planner"]


def test_create_makes_a_secret_when_only_the_id_is_stored(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    update_env(
        {"PHARMA_DBX_FIELD_SALES_CLIENT_ID": "app-field-sales"}, tmp_path / ".env"
    )
    account.sps_by_name["pharma-sp-field-sales"] = ("sp-field-sales", "app-field-sales")
    principals.run(make_ctx(ENV, account=account), "create")
    assert ("sp-field-sales", "7776000s") in account.secrets


def test_create_uses_the_secret_lifetime(make_ctx, account) -> None:  # type: ignore[no-untyped-def]
    env = {**ENV, "DATABRICKS_SP_SECRET_LIFETIME_SECONDS": "3600"}
    principals.run(make_ctx(env, account=account), "create")
    assert {lifetime for _, lifetime in account.secrets} == {"3600s"}


def test_create_rejects_a_workspace_id_that_is_not_a_number(make_ctx, account) -> None:  # type: ignore[no-untyped-def]
    env = {**ENV, "DATABRICKS_WORKSPACE_ID": "adb-1"}
    with pytest.raises(InfraConfigError, match="DATABRICKS_WORKSPACE_ID"):
        principals.run(make_ctx(env, account=account), "create")
    assert account.calls == []


def test_create_needs_the_workspace_settings(make_ctx, account) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraConfigError, match="DATABRICKS_WORKSPACE_ID"):
        principals.run(
            make_ctx({"DATABRICKS_ACCOUNT_PROFILE": "acct"}, account=account), "create"
        )


def test_dry_run_builds_no_client_and_writes_nothing(
    make_ctx, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    for action in ("create", "show", "delete"):
        ctx = make_ctx({}, dry_run=True)

        def no_client(env: object) -> object:
            raise AssertionError("a dry run built a client")

        ctx.make_account = no_client
        ctx.make_workspace = no_client
        assert principals.run(ctx, action) == 0
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    assert "+ account groups create --display-name FIELD_SALES" in err
    assert (
        "+ account service-principals create --display-name pharma-sp-field-sales"
        in err
    )
    assert (
        "+ account service-principal-secrets create <sp-id-FIELD_SALES> "
        "--lifetime 7776000s" in err
    )
    assert "+ account service-principals delete <sp-id-SUPPLY_PLANNER>" in err
    assert "+ account groups delete <group-id-SUPPLY_PLANNER>" in err
    assert "[dry-run] Would write" in err
    assert "DATABRICKS_ACCOUNT_PROFILE is not set" in err


def test_show_prints_ids_and_no_secret(make_ctx, account, capsys) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    capsys.readouterr()
    principals.run(make_ctx(ENV, account=account), "show")
    captured = capsys.readouterr()
    gid = account.groups_by_name["FIELD_SALES"]
    assert f"FIELD_SALES group={gid} sp=app-field-sales" in captured.out
    assert "secret-sp" not in captured.out + captured.err


def test_show_reports_missing_objects_as_empty(make_ctx, account, capsys) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "show")
    assert "MARKET_ACCESS group= sp=\n" in capsys.readouterr().out


def test_delete_removes_principals_groups_and_keys(make_ctx, account, tmp_path) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    account.calls.clear()
    principals.run(make_ctx(ENV, account=account), "delete")
    assert account.calls[:2] == ["sp delete sp-field-sales", "group delete 100"]
    assert len(account.calls) == 8
    assert account.groups_by_name == {} and account.sps_by_name == {}
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_SUPPLY_PLANNER_CLIENT_SECRET"] == ""
    assert values["DATABRICKS_HOST"] == ENV["DATABRICKS_HOST"]


def test_delete_skips_missing_objects(make_ctx, account) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "delete")
    assert account.calls == []


def test_delete_asks_first(make_ctx, account, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        principals.run(make_ctx(ENV, account=account, assume_yes=False), "delete")
    assert "Delete the role service principals and groups" in asker.prompts[0]


def test_cli_parses_principals() -> None:
    args = cli.build_parser().parse_args(
        ["databricks", "principals", "delete", "--dry-run"]
    )
    assert (args.command, args.action, args.dry_run) == ("principals", "delete", True)
