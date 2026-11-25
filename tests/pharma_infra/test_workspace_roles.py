"""Fabric workspace roles for one service principal, over recorded responses.

Rules:

- ``assign_role`` POSTs ``principal`` (the id, type ServicePrincipal) and
  ``role``. A 201 whose body carries another role raises.
- After a conflict, it lists the roles and matches ``principal.id``. No match
  raises, and two or more raise. One match with the requested role is kept.
  One with another role is PATCHed to the requested role, the same overwrite
  as ``fab acl set -f``, and a PATCH answer with another role raises.
- ``remove_role`` lists the roles, matches ``principal.id`` and DELETEs the
  one match. No match logs that the principal has no role and returns. Two or
  more raise. A failed list raises; it never reads as "no role". A 404 on
  the DELETE logs and returns "absent". Any other DELETE error raises.
- ``print_roles`` prints one JSON line per assignment.
- ``principal.id`` matches in any case. A PATCH or DELETE goes to the
  assignment's id, not the principal's.
- A POST error other than a conflict raises with no list call.
- A 403, 404 or 500 on any list raises.
- A dry run sends no request and logs each REST label.
"""

from __future__ import annotations

import json
from collections.abc import Callable

import pytest

from pharma_infra.core.context import Context, InfraError
from pharma_infra.fabric import workspace_roles
from pharma_infra.fabric.workspace_roles import (
    RoleChange,
    assign_role,
    print_roles,
    remove_role,
)
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import FabricApiError, FabricClient, Pacing
from pharma_load.fabric_items import RoleAssignment

from ..azure_replay import Fixture, RecordedRequest, ReplayTransport, StaticCredential
from ..pharma_load.fabric_replay import BASE, WS, body, error_fx, fx, sent
from .conftest import ContextFactory

SP = "66666666-6666-4666-8666-666666666666"
USER = "88888888-8888-4888-8888-888888888888"
# An assignment id that is not the principal id, so a call sent by the wrong
# id does not match its recorded request.
AID = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
ROLES = f"{BASE}/workspaces/{WS}/roleAssignments"
LABEL = f"/v1/workspaces/{WS}/roleAssignments"
LIST_ERRORS = pytest.mark.parametrize(
    ("status", "code"),
    [
        (403, "InsufficientScopes"),
        (404, "WorkspaceNotFound"),
        (500, "InternalError"),
    ],
)


def assignment(principal: str, role: str, assignment_id: str = SP) -> dict[str, object]:
    return {
        "id": assignment_id,
        "principal": {"id": principal, "type": "ServicePrincipal"},
        "role": role,
    }


def roles(*assignments: dict[str, object]) -> Fixture:
    return fx("roles_list", body={"value": list(assignments)})


def at(fixture: Fixture, url: str, response_body: object) -> Fixture:
    """The fixture, recorded for ``url`` and answering ``response_body``."""
    request = RecordedRequest(method=fixture.request.method, url=url)
    response = fixture.response.model_copy(update={"body": response_body})
    return fixture.model_copy(update={"request": request, "response": response})


def over(
    make_ctx: ContextFactory, *fixtures: Fixture | str
) -> tuple[Context, ReplayTransport]:
    transport = ReplayTransport([fx(f) if isinstance(f, str) else f for f in fixtures])
    auth = AzureAuth(StaticCredential(), transport)
    return make_ctx({}, azure=auth), transport


@pytest.fixture
def no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Build the Fabric client with no retries, so a 500 on a GET raises at once.

    A2 owns the retries, and tests/pharma_load tests them.
    """
    monkeypatch.setattr(
        workspace_roles,
        "FabricClient",
        lambda auth: FabricClient(auth, Pacing(retry_total=0)),
    )


# assign_role


def test_assign_posts_the_role(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, "role_add")
    change = assign_role(ctx, WS, SP, "Contributor")
    assert change.action == "added"
    assert change.assignment is not None
    assert (change.assignment.principal.id, change.assignment.role) == (
        SP,
        "Contributor",
    )
    assert sent(transport) == [f"POST {ROLES}"]
    assert body(transport, 0) == {
        "principal": {"id": SP, "type": "ServicePrincipal"},
        "role": "Contributor",
    }
    transport.assert_all_used()


def test_assign_raises_when_the_201_carries_another_role(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(make_ctx, fx("role_add", body=assignment(SP, "Viewer")))
    with pytest.raises(InfraError, match="Viewer"):
        assign_role(ctx, WS, SP, "Contributor")
    assert sent(transport) == [f"POST {ROLES}"]


def test_assign_after_a_conflict_keeps_the_same_role(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(make_ctx, "role_add_409", "roles_list")
    change = assign_role(ctx, WS, SP, "Contributor")
    assert change.action == "kept"
    assert change.assignment is not None
    assert change.assignment.role == "Contributor"
    assert sent(transport) == [f"POST {ROLES}", f"GET {ROLES}"]
    transport.assert_all_used()


def test_assign_after_a_conflict_patches_another_role(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, transport = over(make_ctx, "role_add_409", "roles_list", "role_update")
    change = assign_role(ctx, WS, SP, "Admin")
    assert change.action == "updated"
    assert change.assignment is not None
    assert change.assignment.role == "Admin"
    assert sent(transport) == [
        f"POST {ROLES}",
        f"GET {ROLES}",
        f"PATCH {ROLES}/{SP}",
    ]
    assert body(transport, 2) == {"role": "Admin"}
    labels = [s for s in capsys.readouterr().err.splitlines() if s.startswith("+ ")]
    assert labels == [f"+ POST {LABEL}", f"+ GET {LABEL}", f"+ PATCH {LABEL}/{SP}"]
    transport.assert_all_used()


def test_assign_patches_by_the_assignment_id(make_ctx: ContextFactory) -> None:
    patched = at(fx("role_update"), f"{ROLES}/{AID}", assignment(SP, "Admin", AID))
    listed = roles(assignment(SP, "Viewer", AID))
    ctx, transport = over(make_ctx, "role_add_409", listed, patched)
    change = assign_role(ctx, WS, SP, "Admin")
    assert change.action == "updated"
    assert change.assignment is not None
    assert change.assignment.id == AID
    assert sent(transport)[2] == f"PATCH {ROLES}/{AID}"
    transport.assert_all_used()


def test_assign_raises_on_a_post_error_that_is_not_a_conflict(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(make_ctx, error_fx("role_add", 403, "InsufficientScopes"))
    with pytest.raises(FabricApiError, match="403"):
        assign_role(ctx, WS, SP, "Contributor")
    assert sent(transport) == [f"POST {ROLES}"]


def test_assign_raises_when_the_patch_answers_another_role(
    make_ctx: ContextFactory,
) -> None:
    # role_update answers Admin, so a PATCH to Viewer did not take.
    ctx, transport = over(make_ctx, "role_add_409", "roles_list", "role_update")
    with pytest.raises(InfraError, match="Admin"):
        assign_role(ctx, WS, SP, "Viewer")
    assert body(transport, 2) == {"role": "Viewer"}
    transport.assert_all_used()


def test_assign_raises_when_the_conflict_has_no_match(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(
        make_ctx, "role_add_409", roles(assignment(USER, "Admin", USER))
    )
    with pytest.raises(InfraError, match=SP):
        assign_role(ctx, WS, SP, "Contributor")
    assert sent(transport) == [f"POST {ROLES}", f"GET {ROLES}"]


def test_assign_raises_on_duplicate_matches(make_ctx: ContextFactory) -> None:
    other = "66666666-6666-4666-8666-777777777777"
    listed = roles(assignment(SP, "Admin"), assignment(SP, "Viewer", other))
    ctx, transport = over(make_ctx, "role_add_409", listed)
    with pytest.raises(InfraError, match="2 role assignments"):
        assign_role(ctx, WS, SP, "Contributor")
    assert sent(transport) == [f"POST {ROLES}", f"GET {ROLES}"]


@LIST_ERRORS
@pytest.mark.usefixtures("no_retry")
def test_assign_raises_when_the_list_after_a_conflict_fails(
    make_ctx: ContextFactory, status: int, code: str
) -> None:
    ctx, transport = over(
        make_ctx, "role_add_409", error_fx("roles_list", status, code)
    )
    with pytest.raises(FabricApiError, match=str(status)):
        assign_role(ctx, WS, SP, "Contributor")
    assert sent(transport) == [f"POST {ROLES}", f"GET {ROLES}"]


# remove_role


def test_remove_deletes_the_match(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, "roles_list", "role_delete")
    change = remove_role(ctx, WS, SP)
    assert change.action == "removed"
    assert change.assignment is not None
    assert change.assignment.id == SP
    assert sent(transport) == [f"GET {ROLES}", f"DELETE {ROLES}/{SP}"]
    transport.assert_all_used()


def test_remove_deletes_by_the_assignment_id(make_ctx: ContextFactory) -> None:
    deleted = at(fx("role_delete"), f"{ROLES}/{AID}", None)
    ctx, transport = over(make_ctx, roles(assignment(SP, "Viewer", AID)), deleted)
    change = remove_role(ctx, WS, SP)
    assert change.action == "removed"
    assert sent(transport) == [f"GET {ROLES}", f"DELETE {ROLES}/{AID}"]
    transport.assert_all_used()


def test_a_404_on_the_delete_reads_as_already_removed(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    gone = error_fx("role_delete", 404, "WorkspaceRoleAssignmentNotFound")
    ctx, transport = over(make_ctx, "roles_list", gone)
    change = remove_role(ctx, WS, SP)
    assert change.action == "absent"
    assert change.assignment is not None
    assert change.assignment.id == SP
    assert sent(transport) == [f"GET {ROLES}", f"DELETE {ROLES}/{SP}"]
    assert f"Principal {SP} lost its role on workspace {WS}" in capsys.readouterr().err
    transport.assert_all_used()


def test_a_403_on_the_delete_raises(make_ctx: ContextFactory) -> None:
    denied = error_fx("role_delete", 403, "InsufficientScopes")
    ctx, transport = over(make_ctx, "roles_list", denied)
    with pytest.raises(FabricApiError, match="403"):
        remove_role(ctx, WS, SP)
    assert sent(transport) == [f"GET {ROLES}", f"DELETE {ROLES}/{SP}"]


def test_the_principal_id_matches_in_any_case(make_ctx: ContextFactory) -> None:
    principal = "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb"
    deleted = at(fx("role_delete"), f"{ROLES}/{AID}", None)
    listed = roles(assignment(principal.upper(), "Viewer", AID))
    ctx, transport = over(make_ctx, listed, deleted)
    assert remove_role(ctx, WS, principal).action == "removed"
    assert sent(transport) == [f"GET {ROLES}", f"DELETE {ROLES}/{AID}"]
    transport.assert_all_used()


def test_an_empty_list_removes_nothing(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, roles())
    assert remove_role(ctx, WS, SP) == RoleChange("absent", None)
    assert sent(transport) == [f"GET {ROLES}"]
    transport.assert_all_used()


def test_remove_with_no_match_logs_and_returns(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, transport = over(make_ctx, roles(assignment(USER, "Admin", USER)))
    assert remove_role(ctx, WS, SP) == RoleChange("absent", None)
    assert sent(transport) == [f"GET {ROLES}"]
    assert f"Principal {SP} has no role on workspace {WS}." in capsys.readouterr().err


def test_remove_raises_on_duplicate_matches(make_ctx: ContextFactory) -> None:
    other = "66666666-6666-4666-8666-777777777777"
    listed = roles(assignment(SP, "Admin"), assignment(SP, "Viewer", other))
    ctx, transport = over(make_ctx, listed)
    with pytest.raises(InfraError, match="2 role assignments"):
        remove_role(ctx, WS, SP)
    assert sent(transport) == [f"GET {ROLES}"]


# print_roles


def test_print_roles_prints_one_json_line_each(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, transport = over(make_ctx, "roles_list")
    printed = print_roles(ctx, WS)
    lines = capsys.readouterr().out.splitlines()
    assert [json.loads(line) for line in lines] == [
        {
            "id": USER,
            "principal": {"id": USER, "type": "User", "displayName": "Example User"},
            "role": "Admin",
        },
        {
            "id": SP,
            "principal": {
                "id": SP,
                "type": "ServicePrincipal",
                "displayName": "example-loader",
            },
            "role": "Contributor",
        },
    ]
    assert all(isinstance(item, RoleAssignment) for item in printed)
    assert sent(transport) == [f"GET {ROLES}"]


def test_an_empty_list_prints_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    ctx, transport = over(make_ctx, roles())
    assert print_roles(ctx, WS) == ()
    assert capsys.readouterr().out == ""
    assert sent(transport) == [f"GET {ROLES}"]
    transport.assert_all_used()


# failed reads and dry runs


@pytest.mark.parametrize(
    "call",
    [
        lambda ctx: remove_role(ctx, WS, SP),
        lambda ctx: print_roles(ctx, WS),
    ],
    ids=["remove", "print"],
)
@LIST_ERRORS
@pytest.mark.usefixtures("no_retry")
def test_a_failed_list_raises(
    make_ctx: ContextFactory, call: Callable[[Context], object], status: int, code: str
) -> None:
    ctx, transport = over(make_ctx, error_fx("roles_list", status, code))
    with pytest.raises(FabricApiError, match=str(status)):
        call(ctx)
    assert sent(transport) == [f"GET {ROLES}"]


def test_dry_run_sends_nothing_and_logs_each_label(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    # The default make_ctx transport fails on any request.
    ctx = make_ctx({}, dry_run=True)
    assert assign_role(ctx, WS, SP, "Contributor") == RoleChange("dry-run", None)
    assert remove_role(ctx, WS, SP) == RoleChange("dry-run", None)
    assert print_roles(ctx, WS) == ()
    labels = [
        line.removeprefix("+ ")
        for line in capsys.readouterr().err.splitlines()
        if line.startswith("+ ")
    ]
    assert labels == [
        f"POST {LABEL}",
        f"GET {LABEL}",
        f"DELETE {LABEL}/<assignment-id>",
        f"GET {LABEL}",
    ]
