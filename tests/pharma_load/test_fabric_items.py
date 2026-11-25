"""The Fabric item operations, driven over recorded responses.

Rules:

- Each operation sends the documented method, URL and body, and parses the
  response into its model.
- Name lookups match ``displayName`` exactly. No match returns None, and two
  or more raise. With no exact match, a name that differs only in case raises
  and names the match, for workspaces, capacities and lakehouses alike.
  Each error has its own type: ``FabricDuplicateNameError`` for two exact
  matches, ``FabricCaseOnlyNameError`` for a case-only match.
- Creating a lakehouse enables schemas and returns the created item, whether
  Fabric answers 201 or 202. A table load polls its 202 and reads no result.
- A SQL endpoint refresh returns each table's status, after a 200 or a 202.
  Any ``Failure`` raises, and a missing or malformed ``value`` raises.
- A lakehouse read keeps its SQL endpoint and default schema. One whose
  endpoint is still provisioning has no endpoint id. Checking the name is
  the caller's job.
- A create whose target already exists raises ``FabricConflictError``,
  matched on the Fabric ``errorCode`` at any status, or on a 409. Learn
  documents ``ItemDisplayNameAlreadyInUse`` for create lakehouse, with no
  status. It documents no such code for create workspace or add role
  assignment, so ``WorkspaceNameAlreadyExists`` (seen with a 409 in
  Microsoft's fabric-toolbox) and ``PrincipalAlreadyHasWorkspaceRolePermissions``
  are assumed. A 409 is a conflict whatever its code. Any other error code
  stays a plain ``FabricApiError``, even one that means "exists" for
  another create.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest

from pharma_load.fabric_api import (
    FabricApiError,
    FabricCaseOnlyNameError,
    FabricConflictError,
    FabricDuplicateNameError,
)
from pharma_load.fabric_items import FabricItems

from ..azure_replay import Fixture, ReplayTransport
from .fabric_replay import (
    BASE,
    LH,
    OP_URL,
    WS,
    WS2,
    FakeTime,
    body,
    error_fx,
    fx,
    replay,
    sent,
)

CAP2 = "22222222-2222-4222-8222-333333333333"
LH2 = "33333333-3333-4333-8333-444444444444"
SQL = "44444444-4444-4444-8444-444444444444"
SP = "66666666-6666-4666-8666-666666666666"
Make = Callable[..., tuple[FabricItems, ReplayTransport, FakeTime]]


@pytest.fixture
def make() -> Iterator[Make]:
    with replay() as build:

        def items(
            *fixtures: Fixture | str, poll_timeout_s: float = 1800.0
        ) -> tuple[FabricItems, ReplayTransport, FakeTime]:
            client, transport, time = build(*fixtures, poll_timeout_s=poll_timeout_s)
            return FabricItems(client), transport, time

        yield items


def test_get_workspace(make: Make) -> None:
    items, transport, _ = make("workspace_get")
    workspace = items.get_workspace(WS)
    assert (workspace.id, workspace.display_name, workspace.type) == (
        WS,
        "example-ws",
        "Workspace",
    )
    assert sent(transport) == [f"GET {BASE}/workspaces/{WS}"]


def test_list_workspaces_reads_every_page(make: Make) -> None:
    items, _, _ = make("workspaces_list", "workspaces_list_page2")
    names = [w.display_name for w in items.list_workspaces()]
    assert names == ["example-ws", "other-ws", "dup-ws", "dup-ws"]


@pytest.mark.parametrize(("name", "expected"), [("other-ws", WS2), ("absent", None)])
def test_find_workspace_by_name(make: Make, name: str, expected: str | None) -> None:
    items, _, _ = make("workspaces_list", "workspaces_list_page2")
    found = items.find_workspace(name)
    assert (found.id if found else None) == expected


def test_two_workspaces_with_one_name_raise(make: Make) -> None:
    items, _, _ = make("workspaces_list", "workspaces_list_page2")
    with pytest.raises(FabricDuplicateNameError) as raised:
        items.find_workspace("dup-ws")
    error = raised.value
    assert (str(error), error.what, error.name, error.count) == (
        "2 workspaces named 'dup-ws'",
        "workspaces",
        "dup-ws",
        2,
    )


@pytest.mark.parametrize(("name", "expected"), [("F8 Capacity", CAP2), ("F2", None)])
def test_find_capacity_by_name(make: Make, name: str, expected: str | None) -> None:
    items, transport, _ = make("capacities_list")
    found = items.find_capacity(name)
    assert (found.id if found else None) == expected
    assert sent(transport) == [f"GET {BASE}/capacities"]


@pytest.mark.parametrize(
    ("fixtures", "find", "message"),
    [
        (
            ("workspaces_list", "workspaces_list_page2"),
            lambda items: items.find_workspace("Example-WS"),
            "no workspaces named exactly 'Example-WS'; 'example-ws' differs only "
            "in case",
        ),
        (
            ("capacities_list",),
            lambda items: items.find_capacity("f8 capacity"),
            "no capacities named exactly 'f8 capacity'; 'F8 Capacity' differs only "
            "in case",
        ),
        (
            ("lakehouses_list",),
            lambda items: items.find_lakehouse(WS, "Example_LH"),
            "no lakehouses named exactly 'Example_LH'; 'example_lh' differs only "
            "in case",
        ),
    ],
    ids=["workspace", "capacity", "lakehouse"],
)
def test_a_name_that_differs_only_in_case_raises(
    make: Make,
    fixtures: tuple[str, ...],
    find: Callable[[FabricItems], object],
    message: str,
) -> None:
    items, transport, _ = make(*fixtures)
    with pytest.raises(FabricCaseOnlyNameError) as raised:
        find(items)
    assert str(raised.value) == message
    transport.assert_all_used()


def test_create_and_delete_workspace(make: Make) -> None:
    items, transport, _ = make("workspace_create", "workspace_delete")
    assert items.create_workspace("example-ws", "cap-1").id == WS
    items.delete_workspace(WS)
    assert body(transport, 0) == {"displayName": "example-ws", "capacityId": "cap-1"}
    assert sent(transport) == [
        f"POST {BASE}/workspaces",
        f"DELETE {BASE}/workspaces/{WS}",
    ]


@pytest.mark.parametrize(
    ("name", "lakehouse", "endpoint", "status"),
    [
        ("lakehouse_get", "example_lh", SQL, "Success"),
        ("lakehouse_get_wrong_name", "other_lh", SQL, "Success"),
        ("lakehouse_get_provisioning", "example_lh", None, "InProgress"),
    ],
)
def test_get_lakehouse_reads_the_sql_endpoint(
    make: Make, name: str, lakehouse: str, endpoint: str | None, status: str
) -> None:
    items, transport, _ = make(name)
    got = items.get_lakehouse(WS, LH)
    sql = got.properties.sql_endpoint_properties
    assert sql is not None
    assert (got.display_name, sql.id, sql.provisioning_status) == (
        lakehouse,
        endpoint,
        status,
    )
    assert got.properties.default_schema == "dbo"
    assert sent(transport) == [f"GET {BASE}/workspaces/{WS}/lakehouses/{LH}"]


def test_a_lakehouse_without_properties_raises(make: Make) -> None:
    items, _, _ = make(fx("lakehouse_get", body={"id": LH, "displayName": "x"}))
    with pytest.raises(FabricApiError, match="malformed Lakehouse"):
        items.get_lakehouse(WS, LH)


@pytest.mark.parametrize(("name", "expected"), [("other_lh", LH2), ("absent", None)])
def test_find_lakehouse_by_name(make: Make, name: str, expected: str | None) -> None:
    items, transport, _ = make("lakehouses_list")
    found = items.find_lakehouse(WS, name)
    assert (found.id if found else None) == expected
    assert sent(transport) == [f"GET {BASE}/workspaces/{WS}/lakehouses"]


def test_create_lakehouse_polls_then_reads_the_result(make: Make) -> None:
    items, transport, time = make(
        "lakehouse_create_202",
        "operation_running",
        "operation_succeeded",
        "lakehouse_create_result",
    )
    assert items.create_lakehouse(WS, "example_lh").id == LH
    assert body(transport, 0) == {
        "displayName": "example_lh",
        "creationPayload": {"enableSchemas": True},
    }
    assert sent(transport)[-1] == f"GET {OP_URL}/result"
    assert time.sleeps == [30.0, 20.0]


def test_create_lakehouse_reads_a_201_body(make: Make) -> None:
    created = {"id": LH, "displayName": "example_lh", "workspaceId": WS}
    items, transport, time = make(fx("lakehouse_create_202", status=201, body=created))
    lakehouse = items.create_lakehouse(WS, "example_lh")
    assert (lakehouse.id, lakehouse.workspace_id) == (LH, WS)
    assert (len(transport.received), time.sleeps) == (1, [])


def test_load_table_waits_and_reads_no_result(make: Make) -> None:
    items, transport, time = make("load_table_202", "operation_succeeded")
    items.load_table(WS, LH, "dbo", "drug", "Files/drug.parquet")
    url = f"{BASE}/workspaces/{WS}/lakehouses/{LH}/schemas/dbo/tables/drug/load"
    assert sent(transport) == [f"POST {url}?beta=True", f"GET {OP_URL}"]
    assert body(transport, 0) == {
        "relativePath": "Files/drug.parquet",
        "pathType": "File",
        "mode": "Overwrite",
        "recursive": False,
        "formatOptions": {"format": "Parquet"},
    }
    assert time.sleeps == [30.0]


def test_refresh_returns_each_table_status(make: Make) -> None:
    items, transport, time = make(
        "refresh_202", "operation_succeeded", "refresh_result"
    )
    statuses = items.refresh_sql_endpoint(WS, SQL)
    assert [(s.table_name, s.status) for s in statuses] == [
        ("drug", "Success"),
        ("trial", "NotRun"),
    ]
    assert transport.received[0].body == b"{}"
    assert sent(transport)[0] == (
        f"POST {BASE}/workspaces/{WS}/sqlEndpoints/{SQL}/refreshMetadata"
    )
    assert sent(transport)[-1] == f"GET {OP_URL}/result"
    assert time.sleeps == [60.0]


def test_refresh_reads_a_200_body(make: Make) -> None:
    result = fx("refresh_result").response.body
    items, transport, time = make(fx("refresh_202", status=200, body=result))
    statuses = items.refresh_sql_endpoint(WS, SQL)
    assert [s.table_name for s in statuses] == ["drug", "trial"]
    assert (len(transport.received), time.sleeps) == (1, [])


def test_a_refresh_failure_raises(make: Make) -> None:
    items, _, _ = make("refresh_202", "operation_succeeded", "refresh_result_failure")
    with pytest.raises(FabricApiError, match="trial"):
        items.refresh_sql_endpoint(WS, SQL)


@pytest.mark.parametrize(
    "result",
    [fx("refresh_result_malformed"), fx("refresh_result", body={"value": "drug"})],
)
def test_a_malformed_refresh_result_raises(make: Make, result: Fixture) -> None:
    items, _, _ = make("refresh_202", "operation_succeeded", result)
    with pytest.raises(FabricApiError, match="TableSyncStatus"):
        items.refresh_sql_endpoint(WS, SQL)


def test_role_assignments(make: Make) -> None:
    items, transport, _ = make("roles_list", "role_add", "role_update", "role_delete")
    roles = items.list_role_assignments(WS)
    assert [(r.principal.type, r.role) for r in roles] == [
        ("User", "Admin"),
        ("ServicePrincipal", "Contributor"),
    ]
    assert items.add_role_assignment(WS, SP, "Contributor").id == SP
    assert items.update_role_assignment(WS, SP, "Admin").role == "Admin"
    items.delete_role_assignment(WS, SP)
    assert body(transport, 1) == {
        "principal": {"id": SP, "type": "ServicePrincipal"},
        "role": "Contributor",
    }
    assert body(transport, 2) == {"role": "Admin"}
    assert sent(transport) == [
        f"GET {BASE}/workspaces/{WS}/roleAssignments",
        f"POST {BASE}/workspaces/{WS}/roleAssignments",
        f"PATCH {BASE}/workspaces/{WS}/roleAssignments/{SP}",
        f"DELETE {BASE}/workspaces/{WS}/roleAssignments/{SP}",
    ]


def test_an_existing_role_raises_a_conflict(make: Make) -> None:
    items, _, _ = make("role_add_409")
    with pytest.raises(FabricConflictError) as raised:
        items.add_role_assignment(WS, SP, "Contributor")
    assert raised.value.error_code == "PrincipalAlreadyHasWorkspaceRolePermissions"


ROLE_EXISTS = "PrincipalAlreadyHasWorkspaceRolePermissions"


def failed_operation(code: str) -> Fixture:
    error = {"errorCode": code, "message": "no"}
    return fx("operation_failed", body={"status": "Failed", "error": error})


def test_an_existing_role_raises_a_conflict_at_any_status(make: Make) -> None:
    items, _, _ = make(error_fx("role_add", 400, ROLE_EXISTS))
    with pytest.raises(FabricConflictError) as raised:
        items.add_role_assignment(WS, SP, "Contributor")
    assert (raised.value.status, raised.value.error_code) == (400, ROLE_EXISTS)


def test_an_existing_workspace_raises_a_conflict(make: Make) -> None:
    items, _, _ = make(error_fx("workspace_create", 400, "WorkspaceNameAlreadyExists"))
    with pytest.raises(FabricConflictError) as raised:
        items.create_workspace("example-ws", "cap-1")
    assert raised.value.status == 400


@pytest.mark.parametrize(
    ("fixtures", "status"),
    [
        ([error_fx("lakehouse_create_202", 400, "ItemDisplayNameAlreadyInUse")], 400),
        (
            ["lakehouse_create_202", failed_operation("ItemDisplayNameAlreadyInUse")],
            None,
        ),
    ],
)
def test_an_existing_lakehouse_raises_a_conflict(
    make: Make, fixtures: list[Fixture], status: int | None
) -> None:
    items, _, _ = make(*fixtures)
    with pytest.raises(FabricConflictError) as raised:
        items.create_lakehouse(WS, "example_lh")
    assert (raised.value.status, raised.value.error_code) == (
        status,
        "ItemDisplayNameAlreadyInUse",
    )


@pytest.mark.parametrize(
    ("create", "fixture"),
    [
        (
            lambda items: items.create_lakehouse(WS, "example_lh"),
            error_fx("lakehouse_create_202", 400, "WorkspaceNameAlreadyExists"),
        ),
        (
            lambda items: items.create_workspace("example-ws", "cap-1"),
            error_fx("workspace_create", 400, ROLE_EXISTS),
        ),
        (
            lambda items: items.add_role_assignment(WS, SP, "Admin"),
            error_fx("role_add", 400, "InvalidPrincipal"),
        ),
        (
            lambda items: items.add_role_assignment(WS, SP, "Admin"),
            error_fx("role_add", 400, "ItemDisplayNameAlreadyInUse"),
        ),
    ],
)
def test_another_error_code_is_not_a_conflict(
    make: Make, create: Callable[[FabricItems], object], fixture: Fixture
) -> None:
    items, _, _ = make(fixture)
    with pytest.raises(FabricApiError) as raised:
        create(items)
    assert type(raised.value) is FabricApiError


@pytest.mark.parametrize(
    ("create", "name"),
    [
        (
            lambda items: items.create_workspace("example-ws", "cap-1"),
            "workspace_create",
        ),
        (
            lambda items: items.create_lakehouse(WS, "example_lh"),
            "lakehouse_create_202",
        ),
        (lambda items: items.add_role_assignment(WS, SP, "Admin"), "role_add"),
    ],
)
def test_a_409_with_another_code_is_still_a_conflict(
    make: Make, create: Callable[[FabricItems], object], name: str
) -> None:
    items, _, _ = make(error_fx(name, 409, "SomethingElse"))
    with pytest.raises(FabricConflictError) as raised:
        create(items)
    assert (raised.value.status, raised.value.error_code) == (409, "SomethingElse")
