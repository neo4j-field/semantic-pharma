"""``pharma-infra databricks principals`` with a fake account client."""

from __future__ import annotations

import stat

import pytest
from databricks.sdk.service.iam import WorkspacePermission

from pharma_infra import cli
from pharma_infra.core.context import InfraConfigError, InfraError
from pharma_infra.databricks import principals
from pharma_settings import read_env_file, update_env

from ._dbx_account import ENV, FS_EXPIRES, ROLES, SP_NAMES
from ._dbx_account import account as account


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
    assert values["PHARMA_DBX_FIELD_SALES_SECRET_EXPIRES"] == "2027-02-22"
    assert len(values) == 13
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
    assert values["PHARMA_DBX_SUPPLY_PLANNER_SECRET_EXPIRES"] == ""
    assert values["DATABRICKS_HOST"] == ENV["DATABRICKS_HOST"]


def test_delete_skips_missing_objects(make_ctx, account) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "delete")
    assert account.calls == []


def test_delete_asks_first(make_ctx, account, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        principals.run(make_ctx(ENV, account=account, assume_yes=False), "delete")
    assert "Delete the role service principals and groups" in asker.prompts[0]


def test_delete_keeps_a_principal_with_another_application_id(
    make_ctx, account, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    """A same-name principal that .env does not name is someone else's."""
    principals.run(make_ctx(ENV, account=account), "create")
    update_env({"PHARMA_DBX_FIELD_SALES_CLIENT_ID": "other-app"}, tmp_path / ".env")
    account.calls.clear()
    principals.run(make_ctx(ENV, account=account), "delete")
    assert "sp delete sp-field-sales" not in account.calls
    assert "pharma-sp-field-sales" in account.sps_by_name
    # Its group still holds the kept principal, so the group is kept too.
    assert account.groups_by_name == {"FIELD_SALES": "100"}
    assert "sp delete sp-comp-analyst" in account.calls
    values = read_env_file(tmp_path / ".env")
    # The kept principal keeps both keys. A deleted role's keys are emptied.
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == "other-app"
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"] == "secret-sp-field-sales-1"
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET"] == ""
    err = capsys.readouterr().err
    assert (
        "WARN: Service principal pharma-sp-field-sales (app-field-sales) is not "
        "the one in PHARMA_DBX_FIELD_SALES_CLIENT_ID. It is not yours. "
        "Not deleting it, and keeping PHARMA_DBX_FIELD_SALES_CLIENT_ID, "
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET and "
        "PHARMA_DBX_FIELD_SALES_SECRET_EXPIRES in " in err
    )
    assert "other-app" not in err
    assert "secret-sp" not in err
    assert "WARN: Group FIELD_SALES (100) has members other than" in err


def test_delete_keeps_a_principal_when_env_has_no_client_id(
    make_ctx, account, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    update_env({"PHARMA_DBX_COMP_ANALYST_CLIENT_ID": ""}, tmp_path / ".env")
    account.calls.clear()
    principals.run(make_ctx(ENV, account=account), "delete")
    assert "sp delete sp-comp-analyst" not in account.calls
    assert "pharma-sp-comp-analyst" in account.sps_by_name
    assert "COMP_ANALYST" in account.groups_by_name
    assert "sp delete sp-field-sales" in account.calls
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET"] == "secret-sp-comp-analyst-2"
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"] == ""
    err = capsys.readouterr().err
    assert (
        "WARN: Service principal pharma-sp-comp-analyst (app-comp-analyst) exists "
        "but PHARMA_DBX_COMP_ANALYST_CLIENT_ID is empty" in err
    )
    assert (
        "keeping PHARMA_DBX_COMP_ANALYST_CLIENT_ID, "
        "PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET and "
        "PHARMA_DBX_COMP_ANALYST_SECRET_EXPIRES in " in err
    )
    assert "secret-sp" not in err


def test_delete_empties_the_keys_of_a_role_with_no_principal(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    update_env(
        {"PHARMA_DBX_MARKET_ACCESS_CLIENT_ID": "gone-app",
         "PHARMA_DBX_MARKET_ACCESS_CLIENT_SECRET": "gone-secret"},
        tmp_path / ".env",
    )  # fmt: skip
    principals.run(make_ctx(ENV, account=account), "delete")
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_DBX_MARKET_ACCESS_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_MARKET_ACCESS_CLIENT_SECRET"] == ""


def test_delete_keeps_a_group_with_other_members(make_ctx, account, capsys) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    gid = account.groups_by_name["MARKET_ACCESS"]
    account.members[gid].append("user-1")
    account.calls.clear()
    principals.run(make_ctx(ENV, account=account), "delete")
    assert "sp delete sp-market-access" in account.calls
    assert f"group delete {gid}" not in account.calls
    assert account.groups_by_name == {"MARKET_ACCESS": gid}
    err = capsys.readouterr().err
    assert f"WARN: Group MARKET_ACCESS ({gid}) has members other than" in err


def test_delete_removes_a_group_with_no_members(make_ctx, account) -> None:  # type: ignore[no-untyped-def]
    account.groups_by_name["SUPPLY_PLANNER"] = "100"
    principals.run(make_ctx(ENV, account=account), "delete")
    assert account.calls == ["group delete 100"]


@pytest.mark.parametrize("action", ["create", "show", "delete"])
def test_refuses_two_groups_with_a_role_name(make_ctx, account, action) -> None:  # type: ignore[no-untyped-def]
    account.groups_by_name["FIELD_SALES"] = "100"
    account.duplicates.add("FIELD_SALES")
    with pytest.raises(InfraError, match="2 account groups are named FIELD_SALES"):
        principals.run(make_ctx(ENV, account=account), action)
    assert account.calls == []


def test_delete_changes_nothing_when_a_later_role_has_two_groups(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    before = read_env_file(tmp_path / ".env")
    account.duplicates.add("COMP_ANALYST")
    account.calls.clear()
    with pytest.raises(InfraError, match="2 account groups are named COMP_ANALYST"):
        principals.run(make_ctx(ENV, account=account), "delete")
    assert account.calls == []
    assert read_env_file(tmp_path / ".env") == before


@pytest.mark.parametrize("action", ["create", "show", "delete"])
def test_refuses_two_principals_with_a_role_name(make_ctx, account, action) -> None:  # type: ignore[no-untyped-def]
    account.sps_by_name["pharma-sp-field-sales"] = ("sp-1", "app-1")
    account.duplicates.add("pharma-sp-field-sales")
    with pytest.raises(
        InfraError,
        match="2 account service principals are named pharma-sp-field-sales",
    ):
        principals.run(make_ctx(ENV, account=account), action)
    assert account.calls == []


def test_delete_keeps_earlier_roles_emptied_when_a_later_role_fails(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(ENV, account=account), "create")
    real_delete = account._delete_sp

    def fail_comp_analyst(sp_id: str) -> None:
        if sp_id == "sp-comp-analyst":
            raise InfraError("delete failed")
        real_delete(sp_id)

    account._delete_sp = fail_comp_analyst  # type: ignore[method-assign]
    with pytest.raises(InfraError, match="delete failed"):
        principals.run(make_ctx(ENV, account=account), "delete")
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"] == ""
    assert values[FS_EXPIRES] == ""
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_ID"] == "app-comp-analyst"
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET"] == "secret-sp-comp-analyst-2"
    assert values["PHARMA_DBX_COMP_ANALYST_SECRET_EXPIRES"] == "2027-02-22"


def test_delete_empties_the_keys_when_the_group_delete_fails(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    """The principal is gone, so its keys are emptied before the group delete."""
    principals.run(make_ctx(ENV, account=account), "create")

    def fail_group(gid: str) -> None:
        raise InfraError("group delete failed")

    account._delete_group = fail_group  # type: ignore[method-assign]
    with pytest.raises(InfraError, match="group delete failed"):
        principals.run(make_ctx(ENV, account=account), "delete")
    assert "pharma-sp-field-sales" not in account.sps_by_name
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_ID"] == ""
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"] == ""
    assert values[FS_EXPIRES] == ""
    assert values["PHARMA_DBX_COMP_ANALYST_CLIENT_ID"] == "app-comp-analyst"


def test_cli_parses_principals() -> None:
    args = cli.build_parser().parse_args(
        ["databricks", "principals", "delete", "--dry-run"]
    )
    assert (args.command, args.action, args.dry_run) == ("principals", "delete", True)
