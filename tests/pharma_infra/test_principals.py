"""``pharma-infra fabric principals`` with a fake az and fab."""

from __future__ import annotations

import stat

import pytest

from pharma_infra import cli
from pharma_infra.core.context import Completed, InfraError
from pharma_infra.fabric import principals
from pharma_settings import read_env_file, update_env

NAMES = [
    "pharma-sp-field-sales",
    "pharma-sp-comp-analyst",
    "pharma-sp-market-access",
    "pharma-sp-supply-planner",
]
MISSING = Completed(3, "", "not found")


def _after(command: list[str], flag: str) -> str:
    return command[command.index(flag) + 1]


def _ok(text: str) -> Completed:
    return Completed(0, text + "\n")


@pytest.fixture
def env() -> dict[str, str]:
    return {"FABRIC_WORKSPACE_NAME": "ws"}


@pytest.fixture
def entra(shell):  # type: ignore[no-untyped-def]
    """A fake tenant. ``apps`` maps display name to app id, ``owner`` owns them."""
    state: dict[str, object] = {"apps": {}, "sps": {}, "group": "", "owner": "me"}

    def app_list(command: list[str]) -> Completed:
        name = _after(command, "--display-name")
        app_id = state["apps"].get(name)  # type: ignore[attr-defined]
        return _ok(f"{app_id}\tobj-{app_id}") if app_id else _ok("")

    def app_create(command: list[str]) -> Completed:
        app_id = "app-" + _after(command, "--display-name").removeprefix("pharma-sp-")
        state["apps"][_after(command, "--display-name")] = app_id  # type: ignore[index]
        return _ok(app_id)

    def sp_show(command: list[str]) -> Completed:
        sp = state["sps"].get(_after(command, "--id"))  # type: ignore[attr-defined]
        return _ok(sp) if sp else MISSING

    def sp_create(command: list[str]) -> Completed:
        sp = "sp-" + _after(command, "--id")
        state["sps"][_after(command, "--id")] = sp  # type: ignore[index]
        return _ok(sp)

    def group_show(command: list[str]) -> Completed:
        return _ok(state["group"]) if state["group"] else MISSING  # type: ignore[arg-type]

    def group_create(command: list[str]) -> Completed:
        state["group"] = "grp-1"
        return _ok("grp-1")

    shell.responses.update(
        {
            ("az", "ad", "signed-in-user", "show"): _ok("me"),
            ("az", "account", "show"): _ok("tenant-1"),
            ("az", "ad", "group", "show"): group_show,
            ("az", "ad", "group", "create"): group_create,
            ("az", "ad", "group", "owner", "list"): lambda c: _ok(str(state["owner"])),
            ("az", "ad", "app", "owner", "list"): lambda c: _ok(str(state["owner"])),
            ("az", "ad", "app", "list"): app_list,
            ("az", "ad", "app", "create"): app_create,
            ("az", "ad", "sp", "show"): sp_show,
            ("az", "ad", "sp", "create"): sp_create,
            ("az", "ad", "group", "member", "check"): _ok("false"),
            ("az", "ad", "app", "credential", "reset"): lambda c: _ok(
                "secret-" + _after(c, "--id")
            ),
        }
    )
    return state


def _calls(shell, *prefix: str) -> list[list[str]]:  # type: ignore[no-untyped-def]
    return [c for c in shell.calls if tuple(c[: len(prefix)]) == prefix]


def test_create_writes_every_role_and_assigns_viewer(
    make_ctx, shell, entra, env, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    assert principals.run(make_ctx(env), "create") == 0
    env_file = tmp_path / ".env"
    values = read_env_file(env_file)
    assert values["AZURE_TENANT_ID"] == "tenant-1"
    assert values["PHARMA_FABRIC_FIELD_SALES_CLIENT_ID"] == "app-field-sales"
    assert values["PHARMA_FABRIC_FIELD_SALES_CLIENT_SECRET"] == (
        "secret-app-field-sales"
    )
    assert len(values) == 9
    assert stat.S_IMODE(env_file.stat().st_mode) == 0o600
    created = [
        _after(c, "--display-name") for c in _calls(shell, "az", "ad", "app", "create")
    ]
    assert created == NAMES
    assert len(_calls(shell, "az", "ad", "group", "member", "add")) == 4
    acls = _calls(shell, "fab", "acl", "set")
    assert acls[0][3:] == ["ws.Workspace", "-I", "sp-app-field-sales",
                                        "-R", "Viewer", "-f"]  # fmt: skip
    assert len(acls) == 4
    reset = _calls(shell, "az", "ad", "app", "credential", "reset")[0]
    assert "--append" in reset and _after(reset, "--display-name") == "pharma-infra"
    captured = capsys.readouterr()
    assert "secret-app" not in captured.out + captured.err
    assert "pharma-fabric-sps" in captured.err


def test_create_again_keeps_the_stored_secrets(make_ctx, shell, entra, env) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(env), "create")
    shell.calls.clear()
    principals.run(make_ctx(env), "create")
    assert not _calls(shell, "az", "ad", "app", "create")
    assert not _calls(shell, "az", "ad", "sp", "create")
    assert not _calls(shell, "az", "ad", "group", "create")
    assert not _calls(shell, "az", "ad", "app", "credential", "reset")
    assert len(_calls(shell, "fab", "acl", "set")) == 4


def test_create_replaces_a_secret_for_a_new_app_id(
    make_ctx, shell, entra, env, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    env_file = tmp_path / ".env"
    update_env(
        {"PHARMA_FABRIC_FIELD_SALES_CLIENT_ID": "old-app",
         "PHARMA_FABRIC_FIELD_SALES_CLIENT_SECRET": "old", "OTHER": "kept"},
        env_file,
    )  # fmt: skip
    principals.run(make_ctx(env), "create")
    values = read_env_file(env_file)
    assert values["PHARMA_FABRIC_FIELD_SALES_CLIENT_ID"] == "app-field-sales"
    assert values["OTHER"] == "kept"
    assert len(_calls(shell, "az", "ad", "app", "credential", "reset")) == 4


def test_create_refuses_an_app_someone_else_owns(make_ctx, shell, entra, env) -> None:  # type: ignore[no-untyped-def]
    entra["apps"]["pharma-sp-field-sales"] = "theirs"
    entra["owner"] = "someone-else"
    entra["group"] = "grp-1"
    with pytest.raises(InfraError, match="you do not own it"):
        principals.run(make_ctx(env), "create")
    assert not _calls(shell, "az", "ad", "app", "credential", "reset")


def test_create_checks_the_secret_lifetime(make_ctx, entra, env) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="1 to 365"):
        principals.run(
            make_ctx({**env, "FABRIC_PRINCIPAL_SECRET_DAYS": "400"}), "create"
        )


def test_create_dry_run_changes_nothing(make_ctx, shell, env, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    assert principals.run(make_ctx(env, dry_run=True), "create") == 0
    assert shell.calls == []
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    assert "+ az ad app create --display-name pharma-sp-field-sales" in err
    assert "+ fab acl set ws.Workspace -I '<sp-object-id-FIELD_SALES>'" in err
    assert "[dry-run] Would write" in err


def test_show_never_prints_a_secret(make_ctx, shell, entra, env, capsys) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(env), "create")
    capsys.readouterr()
    principals.run(make_ctx(env), "show")
    captured = capsys.readouterr()
    assert "FIELD_SALES: pharma-sp-field-sales app app-field-sales" in captured.out
    assert "in .env: yes" in captured.out
    assert "secret-app" not in captured.out + captured.err


def test_delete_removes_roles_apps_group_and_keys(
    make_ctx, shell, entra, env, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    principals.run(make_ctx(env), "create")
    shell.calls.clear()
    principals.run(make_ctx(env), "delete")
    removed = _calls(shell, "fab", "acl", "rm")
    assert len(removed) == 4
    assert _after(removed[0], "-I") == "sp-app-field-sales"
    deleted = [_after(c, "--id") for c in _calls(shell, "az", "ad", "app", "delete")]
    assert deleted[0] == "app-field-sales" and len(deleted) == 4
    assert _calls(shell, "az", "ad", "group", "delete")
    values = read_env_file(tmp_path / ".env")
    assert values["PHARMA_FABRIC_FIELD_SALES_CLIENT_SECRET"] == ""
    assert values["AZURE_TENANT_ID"] == ""


def test_delete_keeps_a_group_it_does_not_own(
    make_ctx, shell, entra, env, capsys
) -> None:  # type: ignore[no-untyped-def]
    entra["group"] = "grp-1"
    entra["owner"] = "someone-else"
    principals.run(make_ctx(env), "delete")
    assert not _calls(shell, "az", "ad", "group", "delete")
    assert "is not yours" in capsys.readouterr().err


def test_cli_parses_principals() -> None:
    args = cli.build_parser().parse_args(["fabric", "principals", "show"])
    assert (args.command, args.action) == ("principals", "show")
