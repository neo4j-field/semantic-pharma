"""Fake Databricks account for principal management tests."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.service.iam import PatchOp, WorkspacePermission

FS_EXPIRES = "PHARMA_DBX_FIELD_SALES_SECRET_EXPIRES"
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
    secret_infos: dict[str, list[Any]] = field(default_factory=dict)
    expire_time: str | None = "2027-02-22T10:30:00Z"
    calls: list[str] = field(default_factory=list)
    duplicates: set[str] = field(default_factory=set)

    @property
    def groups(self) -> Any:
        return SimpleNamespace(
            list=self._list_groups,
            get=self._get_group,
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
        return SimpleNamespace(create=self._create_secret, list=self._list_secrets)

    def _list_groups(self, *, filter: str, attributes: str) -> list[Any]:
        name = _name(filter)
        gid = self.groups_by_name.get(name)
        found = [SimpleNamespace(id=gid)] if gid else []
        return found * 2 if name in self.duplicates else found

    def _get_group(self, gid: str) -> Any:
        members = self.members.get(gid)
        return SimpleNamespace(
            id=gid,
            members=[SimpleNamespace(value=m) for m in members] if members else None,
        )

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
        name = _name(filter)
        found = self.sps_by_name.get(name)
        if not found:
            return []
        sp = SimpleNamespace(id=found[0], application_id=found[1])
        return [sp, sp] if name in self.duplicates else [sp]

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
        return SimpleNamespace(
            secret=f"secret-{sp_id}-{len(self.secrets)}", expire_time=self.expire_time
        )

    def _list_secrets(self, sp_id: str) -> list[Any]:
        self.calls.append(f"secrets list {sp_id}")
        return self.secret_infos.get(sp_id, [])


@pytest.fixture
def account() -> FakeAccount:
    return FakeAccount()
