"""Databricks service principal secret expiration and reconciliation."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from pharma_infra.databricks import principals
from pharma_settings import read_env_file, update_env

from ._dbx_account import ENV, FS_EXPIRES, FakeAccount
from ._dbx_account import account as account


def _secret(expire_time: str | None, status: str | None = "ACTIVE") -> Any:
    return SimpleNamespace(expire_time=expire_time, status=status)


def _keep_field_sales_secret(account: FakeAccount, tmp_path: Any) -> None:
    """Store FIELD_SALES's id and secret with no expiry, as before the expiry key."""
    update_env(
        {"PHARMA_DBX_FIELD_SALES_CLIENT_ID": "app-field-sales",
         "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET": "kept-secret"},
        tmp_path / ".env",
    )  # fmt: skip
    account.sps_by_name["pharma-sp-field-sales"] = ("sp-field-sales", "app-field-sales")


def test_create_writes_never_for_a_secret_with_no_expiry(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    account.expire_time = None
    principals.run(make_ctx(ENV, account=account), "create")
    assert read_env_file(tmp_path / ".env")[FS_EXPIRES] == "never"


def test_create_leaves_an_unreadable_expiry_empty(
    make_ctx, account, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    account.expire_time = "soon"
    principals.run(make_ctx(ENV, account=account), "create")
    values = read_env_file(tmp_path / ".env")
    assert values[FS_EXPIRES] == ""
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"].startswith("secret-")
    err = capsys.readouterr().err
    assert (
        "WARN: The new secret for pharma-sp-field-sales has an expiry time that "
        f"cannot be read. Leaving {FS_EXPIRES} empty." in err
    )


def test_create_fills_the_expiry_of_a_kept_secret(make_ctx, account, tmp_path) -> None:  # type: ignore[no-untyped-def]
    _keep_field_sales_secret(account, tmp_path)
    account.secret_infos["sp-field-sales"] = [_secret("2027-03-01T08:00:00Z")]
    principals.run(make_ctx(ENV, account=account), "create")
    values = read_env_file(tmp_path / ".env")
    assert values[FS_EXPIRES] == "2027-03-01"
    assert values["PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"] == "kept-secret"
    assert values["DATABRICKS_HOST"] == ENV["DATABRICKS_HOST"]
    assert "secrets list sp-field-sales" in account.calls
    assert "sp-field-sales" not in [sp_id for sp_id, _ in account.secrets]


def test_create_writes_never_for_a_kept_secret_with_no_expiry(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    _keep_field_sales_secret(account, tmp_path)
    account.secret_infos["sp-field-sales"] = [_secret(None)]
    principals.run(make_ctx(ENV, account=account), "create")
    assert read_env_file(tmp_path / ".env")[FS_EXPIRES] == "never"


def test_create_writes_the_earliest_expiry_of_several_active_secrets(
    make_ctx, account, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    _keep_field_sales_secret(account, tmp_path)
    account.secret_infos["sp-field-sales"] = [
        _secret("2027-05-01T08:00:00Z"),
        _secret(None),
        _secret("2027-03-01T08:00:00Z"),
        _secret("2027-01-01T08:00:00Z", status="EXPIRED"),
    ]
    principals.run(make_ctx(ENV, account=account), "create")
    assert read_env_file(tmp_path / ".env")[FS_EXPIRES] == "2027-03-01"
    err = capsys.readouterr().err
    assert "WARN: Service principal pharma-sp-field-sales has 3 active secrets" in err


def test_create_leaves_the_expiry_empty_with_no_active_secret(
    make_ctx, account, tmp_path, capsys
) -> None:  # type: ignore[no-untyped-def]
    _keep_field_sales_secret(account, tmp_path)
    account.secret_infos["sp-field-sales"] = [_secret("2027-03-01", "EXPIRED")]
    principals.run(make_ctx(ENV, account=account), "create")
    assert read_env_file(tmp_path / ".env").get(FS_EXPIRES, "") == ""
    err = capsys.readouterr().err
    assert (
        "WARN: Service principal pharma-sp-field-sales has no active secret in "
        f"the account. Leaving {FS_EXPIRES} empty." in err
    )


def test_create_keeps_a_stored_expiry_without_listing_secrets(
    make_ctx, account, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    _keep_field_sales_secret(account, tmp_path)
    update_env({FS_EXPIRES: "2027-04-01"}, tmp_path / ".env")
    principals.run(make_ctx(ENV, account=account), "create")
    assert read_env_file(tmp_path / ".env")[FS_EXPIRES] == "2027-04-01"
    assert "secrets list sp-field-sales" not in account.calls
