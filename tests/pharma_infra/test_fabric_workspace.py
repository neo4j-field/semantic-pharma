"""``pharma-infra fabric workspace``.

create, show and delete run with a fake shell. The verify calls run over
recorded Fabric REST responses.

Rules for ``verify_workspace_id(s)``:

- They GET FABRIC_WORKSPACE_ID and FABRIC_LAKEHOUSE_ID, then compare ``id``,
  ``displayName`` and ``workspaceId`` with the settings and raise on a
  difference.
- Any failed read raises and names the step. A 404 raises too.
- A dry run sends no request and logs each REST label.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path

import pytest

from pharma_infra.core.context import Completed, Context, InfraError
from pharma_infra.fabric import workspace
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import (
    FabricApiError,
    FabricClient,
    FabricNotFoundError,
    Pacing,
)
from pharma_settings import read_env_file

from ..azure_replay import Fixture, ReplayTransport, StaticCredential
from ..pharma_load.fabric_replay import BASE, LH, WS, error_fx, fx, sent
from .conftest import ContextFactory

NAMES = {
    "FABRIC_WORKSPACE_NAME": "example-ws",
    "FABRIC_LAKEHOUSE_NAME": "example_lh",
    "FABRIC_CAPACITY_NAME": "F4 Capacity",
}
IDS = {**NAMES, "FABRIC_WORKSPACE_ID": WS, "FABRIC_LAKEHOUSE_ID": LH}
WORKSPACES = f"{BASE}/workspaces"
LAKEHOUSES = f"{WORKSPACES}/{WS}/lakehouses"
READ_ERRORS = pytest.mark.parametrize(
    ("status", "code"), [(403, "InsufficientScopes"), (500, "InternalError")]
)


def over(
    make_ctx: ContextFactory, env: Mapping[str, str], *fixtures: Fixture | str
) -> tuple[Context, ReplayTransport]:
    transport = ReplayTransport([fx(f) if isinstance(f, str) else f for f in fixtures])
    return make_ctx(
        dict(env), azure=AzureAuth(StaticCredential(), transport)
    ), transport


def printed(capsys: pytest.CaptureFixture[str]) -> tuple[list[str], str]:
    out, err = capsys.readouterr()
    return out.splitlines(), err


def labels(err: str) -> list[str]:
    return [s.removeprefix("+ ") for s in err.splitlines() if s.startswith("+ ")]


def changed(name: str, **fields: object) -> Fixture:
    """The fixture with some top-level fields of its body changed."""
    got = fx(name).response.body
    assert isinstance(got, dict)
    return fx(name, body={**got, **fields})


def at(fixture: Fixture, url: str) -> Fixture:
    """The fixture, answering ``url`` instead of its recorded URL."""
    request = fixture.request.model_copy(update={"url": url})
    return fixture.model_copy(update={"request": request})


@pytest.fixture
def no_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """Build the Fabric client with no retries, so a 500 raises at once."""
    monkeypatch.setattr(
        workspace,
        "FabricClient",
        lambda auth, _pacing: FabricClient(auth, Pacing(retry_total=0)),
    )


# create, show and delete over fab

FABRIC_ENV = {
    "FABRIC_WORKSPACE_NAME": "pharma-ws",
    "FABRIC_WORKSPACE_ID": "ws-id",
    "FABRIC_LAKEHOUSE_ID": "lh-id",
    "FABRIC_SQL_ENDPOINT": "abc.datawarehouse.fabric.microsoft.com",
}
LH_PATH = "pharma-ws.Workspace/SUPPLY_DEMO.Lakehouse"


def _exists(*paths: str):  # type: ignore[no-untyped-def]
    """A ``fab exists`` responder that reports only ``paths``."""

    def respond(command: list[str]) -> Completed:
        return Completed(0, "* true\n" if command[2] in paths else "* false\n")

    return respond


# workspace


def test_workspace_create(make_ctx, shell, capsys, tmp_path) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists()
    shell.responses[("fab", "get")] = lambda command: Completed(
        0, f'"{command[-1]}-value"\n'
    )
    env = {**FABRIC_ENV, "FABRIC_CAPACITY_NAME": "pharmacap"}
    assert workspace.run(make_ctx(env), "create") == 0
    assert [
        "fab",
        "mkdir",
        "pharma-ws.Workspace",
        "-P",
        "capacityName=pharmacap",
    ] in shell.calls
    assert ["fab", "mkdir", LH_PATH, "-P", "enableSchemas=true"] in shell.calls
    out = capsys.readouterr().out
    assert "FABRIC_WORKSPACE_ID=id-value" in out
    assert (
        "FABRIC_SQL_ENDPOINT=properties.sqlEndpointProperties.connectionString-value"
        in out
    )
    saved = read_env_file(tmp_path / ".env")
    assert saved["FABRIC_WORKSPACE_ID"] == "id-value"
    assert saved["FABRIC_LAKEHOUSE_ID"] == "id-value"


def test_workspace_show_writes_nothing(make_ctx, shell, tmp_path) -> None:  # type: ignore[no-untyped-def]
    assert workspace.run(make_ctx(FABRIC_ENV), "show") == 0
    assert not (tmp_path / ".env").exists()


def test_workspace_create_is_idempotent(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists("pharma-ws.Workspace", LH_PATH)
    env = {**FABRIC_ENV, "FABRIC_CAPACITY_NAME": "pharmacap"}
    workspace.run(make_ctx(env), "create")
    assert not shell.ran("fab", "mkdir")


def test_workspace_delete(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists("pharma-ws.Workspace")
    assert workspace.run(make_ctx(FABRIC_ENV), "delete") == 0
    assert shell.calls[-1] == ["fab", "rm", "pharma-ws.Workspace", "-f"]


# verify_workspace_id(s)


def test_verify_passes_when_everything_matches(make_ctx: ContextFactory) -> None:
    ctx, transport = over(make_ctx, IDS, "workspace_get", "lakehouse_get")
    workspace.verify_workspace_ids(ctx)
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}", f"GET {LAKEHOUSES}/{LH}"]


def test_verify_matches_ids_in_any_case(make_ctx: ContextFactory) -> None:
    # Fabric answers with lower-case ids. The settings hold upper-case ones.
    ws, lh = (
        "aaaaaaaa-1111-4111-8111-bbbbbbbbbbbb",
        "cccccccc-3333-4333-8333-dddddddddddd",
    )
    env = {
        **NAMES,
        "FABRIC_WORKSPACE_ID": ws.upper(),
        "FABRIC_LAKEHOUSE_ID": lh.upper(),
    }
    ws_url = f"{WORKSPACES}/{ws.upper()}"
    lh_url = f"{ws_url}/lakehouses/{lh.upper()}"
    ctx, transport = over(
        make_ctx,
        env,
        at(changed("workspace_get", id=ws), ws_url),
        at(changed("lakehouse_get", id=lh, workspaceId=ws), lh_url),
    )
    workspace.verify_workspace_ids(ctx)
    assert sent(transport) == [f"GET {ws_url}", f"GET {lh_url}"]
    transport.assert_all_used()


@pytest.mark.parametrize(
    ("env", "fixtures", "match"),
    [
        (IDS, [changed("workspace_get", id=LH)], f"expected id '{WS}', got '{LH}'"),
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "other-ws"},
            ["workspace_get"],
            "expected displayName 'other-ws', got 'example-ws'",
        ),
        (
            {**IDS, "FABRIC_WORKSPACE_NAME": "Example-WS"},
            ["workspace_get"],
            "expected displayName 'Example-WS', got 'example-ws'",
        ),
        (
            IDS,
            ["workspace_get", "lakehouse_get_wrong_name"],
            "expected displayName 'example_lh', got 'other_lh'",
        ),
        (
            {**IDS, "FABRIC_LAKEHOUSE_NAME": "Example_LH"},
            ["workspace_get", "lakehouse_get"],
            "expected displayName 'Example_LH', got 'example_lh'",
        ),
        (
            IDS,
            ["workspace_get", changed("lakehouse_get", id=WS)],
            f"expected id '{LH}', got '{WS}'",
        ),
        (
            IDS,
            ["workspace_get", changed("lakehouse_get", workspaceId=LH)],
            f"expected workspaceId '{WS}', got '{LH}'",
        ),
    ],
    ids=[
        "ws-id",
        "ws-name",
        "ws-name-case",
        "lh-name",
        "lh-name-case",
        "lh-id",
        "lh-workspace",
    ],
)
def test_verify_raises_on_a_difference(
    make_ctx: ContextFactory,
    env: Mapping[str, str],
    fixtures: Sequence[Fixture | str],
    match: str,
) -> None:
    ctx, _ = over(make_ctx, env, *fixtures)
    with pytest.raises(InfraError, match=match):
        workspace.verify_workspace_ids(ctx)


def test_verify_workspace_id_reads_only_the_workspace(
    make_ctx: ContextFactory,
) -> None:
    ctx, transport = over(make_ctx, IDS, "workspace_get")
    workspace.verify_workspace_id(ctx)
    assert sent(transport) == [f"GET {WORKSPACES}/{WS}"]


def test_verify_raises_on_a_404(make_ctx: ContextFactory) -> None:
    ctx, _ = over(make_ctx, IDS, error_fx("workspace_get", 404, "WorkspaceNotFound"))
    with pytest.raises(
        FabricNotFoundError, match=r"FABRIC_WORKSPACE_ID failed.*404"
    ) as excinfo:
        workspace.verify_workspace_id(ctx)
    assert excinfo.value.status == 404
    assert excinfo.value.error_code == "WorkspaceNotFound"


# failed reads

# Each case: the action, the settings, the responses before the failing read,
# and the fixture of the read that fails.
READS = [
    ("verify", IDS, [], "workspace_get"),
    ("verify", IDS, ["workspace_get"], "lakehouse_get"),
]


def act(ctx: Context, action: str) -> None:
    if action == "verify":
        workspace.verify_workspace_ids(ctx)
    else:
        workspace.run(ctx, action)


@pytest.mark.parametrize(("action", "env", "before", "failing"), READS)
@READ_ERRORS
@pytest.mark.usefixtures("no_retry")
def test_a_failed_read_raises_and_names_the_step(  # noqa: PLR0913, PLR0917
    make_ctx: ContextFactory,
    tmp_path: Path,
    action: str,
    env: Mapping[str, str],
    before: Sequence[str],
    failing: str,
    status: int,
    code: str,
) -> None:
    ctx, transport = over(make_ctx, env, *before, error_fx(failing, status, code))
    with pytest.raises(FabricApiError, match=f"Fabric .* failed: .* {status}: {code}"):
        act(ctx, action)
    assert not any(line.startswith(("POST", "DELETE")) for line in sent(transport))
    assert not (tmp_path / ".env").exists()
    transport.assert_all_used()


# dry runs


def test_verify_dry_run_sends_nothing(
    make_ctx: ContextFactory, capsys: pytest.CaptureFixture[str]
) -> None:
    workspace.verify_workspace_ids(make_ctx(IDS, dry_run=True))
    assert labels(printed(capsys)[1]) == [
        f"GET /v1/workspaces/{WS}",
        f"GET /v1/workspaces/{WS}/lakehouses/{LH}",
    ]
