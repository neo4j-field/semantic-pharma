"""The fab CLI loader and the OneLake API fallback, against fakes."""

from __future__ import annotations

import re
import sys
from typing import Any

import pytest
from azure.core.credentials import AccessToken
from azure.core.exceptions import ClientAuthenticationError

from pharma_load import fabric_target
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import (
    FABRIC_SCOPE,
    FabricApiError,
    FabricNotFoundError,
    Pacing,
)
from pharma_load.fabric_items import TableSyncStatus
from pharma_load.fabric_loader import OneLakeApiLoader, SubprocessRunner
from pharma_load.manifest import load_manifest
from pharma_load.report import LoadError
from pharma_settings.resources import DEFAULT_NAMES

from ..azure_replay import Fixture, ReplayTransport, StaticCredential, load_fixture
from ._fabric_fakes import LAKEHOUSE_ID, STORAGE_SCOPE, WORKSPACE_ID
from .fabric_replay import BASE, LH, WS, WS2, FakeTime, error_fx, fx


def test_fab_commands(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    report = platforms.fab_loader().load(manifest)
    assert report.method == "fab-cli"
    assert report.tables == [
        "SUPPLY_DEMO.dbo.MATERIAL_NDC_XREF",
        "SUPPLY_DEMO.dbo.DC_INV",
        "SUPPLY_DEMO.dbo.BOM",
    ]
    assert report.warnings == []
    xref = manifest.tables[3]
    remote = (
        "semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse/"
        "Files/staging/fabric/dbo/MATERIAL_NDC_XREF.parquet"
    )
    assert platforms.fab.calls[:2] == [
        ["fab", "cp", str(xref.path), remote, "-f"],
        [
            "fab",
            "table",
            "load",
            "semantic-pharma.Workspace/SUPPLY_DEMO.Lakehouse/Tables/dbo/MATERIAL_NDC_XREF",
            "--file",
            remote,
            "--mode",
            "overwrite",
            "--format",
            "format=parquet",
        ],
    ]
    assert len(platforms.fab.calls) == 6


def test_fab_failure_names_the_table(platforms) -> None:  # type: ignore[no-untyped-def]
    platforms.fab.fail_on = "load"
    manifest = load_manifest(platforms.manifest_path)
    with pytest.raises(
        LoadError, match=r"MATERIAL_NDC_XREF: fab table load failed .*NotFound"
    ):
        platforms.fab_loader().load(manifest)


def test_fabric_comments_become_warnings(  # type: ignore[no-untyped-def]
    make_platforms, fixture_tables
) -> None:
    fixture_tables[4].comment = "Daily inventory snapshot by DC."
    platforms = make_platforms(fixture_tables)
    report = platforms.fab_loader().load(load_manifest(platforms.manifest_path))
    assert report.warnings == [
        "SUPPLY_DEMO.dbo.DC_INV: the Lakehouse cannot store comments, "
        "so the manifest comments were not applied"
    ]


def test_api_upload_and_load(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    report = platforms.api_loader().load(manifest)
    assert report.method == "onelake-api"
    assert len(report.tables) == 3
    staged = platforms.http.onelake / "Files/staging/fabric/dbo/BOM.parquet"
    assert staged.read_bytes() == manifest.tables[5].path.read_bytes()
    first = [r for r in platforms.http.requests if "MATERIAL_NDC_XREF" in r[1]]
    file_url = (
        "https://onelake.dfs.fabric.microsoft.com/11111111-1111-1111-1111-111111111111/"
        "22222222-2222-2222-2222-222222222222/Files/staging/fabric/dbo/"
        "MATERIAL_NDC_XREF.parquet"
    )
    assert first[0] == ("PUT", f"{file_url}?resource=file")
    assert [method for method, _ in first[1:3]] == ["PATCH", "PATCH"]
    assert first[1][1].startswith(f"{file_url}?action=append&position=0")
    assert first[2][1].startswith(f"{file_url}?action=flush&position=")
    assert first[-1] == (
        "POST",
        "https://api.fabric.microsoft.com/v1/workspaces/11111111-1111-1111-1111-111111111111/"
        "lakehouses/22222222-2222-2222-2222-222222222222/schemas/dbo/tables/"
        "MATERIAL_NDC_XREF/load?beta=True",
    )
    refresh = [r for r in platforms.http.requests if "sqlEndpoints" in r[1]]
    assert refresh == [
        (
            "POST",
            "https://api.fabric.microsoft.com/v1/workspaces/11111111-1111-1111-1111-111111111111/"
            "sqlEndpoints/sql-1/refreshMetadata",
        )
    ]
    assert platforms.http.requests[-1][1].endswith("/result")
    # Three table loads, then the metadata refresh.
    assert platforms.sleeps == [2.0, 5.0] * 4
    assert set(platforms.tokens.scopes) == {STORAGE_SCOPE, FABRIC_SCOPE}


def test_api_refresh_names_tables_that_did_not_sync(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    platforms.http.refresh_failures = ["BOM"]
    with pytest.raises(
        LoadError, match=r"^Refresh SQL endpoint metadata failed: .*\['BOM'\]"
    ):
        platforms.api_loader().load(manifest)


def test_api_load_failure(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    platforms.http.fail_loads = True
    with pytest.raises(
        LoadError,
        match=r"^Load Table SUPPLY_DEMO\.dbo\.MATERIAL_NDC_XREF failed: .*PathNotFound",
    ):
        platforms.api_loader().load(manifest)


def test_api_load_times_out(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    platforms.http.running_polls = 1000
    time = FakeTime()
    pacing = Pacing(sleep=time.sleep, clock=time.clock, poll_timeout_s=10)
    loader = OneLakeApiLoader(
        platforms.auth(), WORKSPACE_ID, LAKEHOUSE_ID, pacing=pacing
    )
    with pytest.raises(
        LoadError,
        match=r"^Load Table SUPPLY_DEMO\.dbo\.MATERIAL_NDC_XREF failed: .*timed out",
    ):
        loader.load(manifest)
    assert time.now == 10


def test_api_http_error(platforms) -> None:  # type: ignore[no-untyped-def]
    manifest = load_manifest(platforms.manifest_path)
    loader = OneLakeApiLoader(platforms.auth(), WORKSPACE_ID, "bad")
    with pytest.raises(LoadError, match=r"OneLake upload .* HTTP 404 ArtifactNotFound"):
        loader.load(manifest)


def _replay_loader(
    *fixtures: Fixture | str, lakehouse_name: str | None = "example_lh"
) -> tuple[OneLakeApiLoader, ReplayTransport, FakeTime]:
    transport = ReplayTransport([fx(f) if isinstance(f, str) else f for f in fixtures])
    time = FakeTime()
    loader = OneLakeApiLoader(
        AzureAuth(StaticCredential(), transport),
        WS,
        LH,
        lakehouse_name=lakehouse_name,
        pacing=Pacing(sleep=time.sleep, clock=time.clock, retry_total=0),
    )
    return loader, transport, time


def test_verify_target_reads_the_workspace_and_lakehouse() -> None:
    returned = "11111111.DataWarehouse.fabric.microsoft.com."
    loader, transport, _ = _replay_loader("workspace_get", _endpoint(returned))
    endpoint = " 11111111.datawarehouse.FABRIC.microsoft.com "
    loader.verify_target("example-ws", "example_lh", sql_endpoint=endpoint)
    assert [r.url for r in transport.received] == [
        f"{BASE}/workspaces/{WS}",
        f"{BASE}/workspaces/{WS}/lakehouses/{LH}",
    ]
    transport.assert_all_used()


def _lakehouse(**changes: object) -> Fixture:
    body = load_fixture("fabric", "lakehouse_get").response.body
    assert isinstance(body, dict)
    return fx("lakehouse_get", body=body | changes)


def _endpoint(connection_string: str | None) -> Fixture:
    properties = {
        "sqlEndpointProperties": {
            "connectionString": connection_string,
            "id": "44444444-4444-4444-8444-444444444444",
            "provisioningStatus": "Success",
        }
    }
    return _lakehouse(properties=properties)


WS_STEP = "Get Fabric workspace for FABRIC_WORKSPACE_ID"
LH_STEP = "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID"
NO_ENDPOINT = (
    "Cannot verify FABRIC_SQL_ENDPOINT. The Lakehouse returned no SQL endpoint."
)


@pytest.mark.parametrize(
    ("workspace", "lakehouse", "endpoint", "error"),
    [
        (
            "other-ws",
            "lakehouse_get",
            None,
            f"{WS_STEP}: expected displayName 'other-ws', got 'example-ws'",
        ),
        (
            "example-ws",
            "lakehouse_get_wrong_name",
            None,
            f"{LH_STEP}: expected displayName 'example_lh', got 'other_lh'",
        ),
        (
            "example-ws",
            _lakehouse(workspaceId=WS2),
            None,
            f"{LH_STEP}: expected workspaceId '{WS}', got '{WS2}'",
        ),
        (
            "example-ws",
            _lakehouse(id=WS2),
            None,
            f"{LH_STEP}: expected id '{LH}', got '{WS2}'",
        ),
        (
            "example-ws",
            "lakehouse_get",
            "other.datawarehouse.fabric.microsoft.com",
            "FABRIC_SQL_ENDPOINT does not match",
        ),
        ("example-ws", _endpoint(None), "x", NO_ENDPOINT),
        ("example-ws", _endpoint(" "), "x", NO_ENDPOINT),
        (
            "example-ws",
            _lakehouse(properties={"defaultSchema": "dbo"}),
            "x",
            NO_ENDPOINT,
        ),
    ],
)
def test_verify_target_rejects_another_target(
    workspace: str, lakehouse: Fixture | str, endpoint: str | None, error: str
) -> None:
    loader, _, _ = _replay_loader("workspace_get", lakehouse, lakehouse_name=None)
    with pytest.raises(LoadError, match=f"^{re.escape(error)}"):
        loader.verify_target(workspace, "example_lh", sql_endpoint=endpoint)


@pytest.mark.parametrize(
    ("workspace", "lakehouse", "error"),
    [
        (
            "Example-WS",
            "example_lh",
            "Get Fabric workspace for FABRIC_WORKSPACE_ID: "
            "expected displayName 'Example-WS', got 'example-ws'",
        ),
        (
            "example-ws",
            "Example_LH",
            "Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID: "
            "expected displayName 'Example_LH', got 'example_lh'",
        ),
    ],
)
def test_verify_target_compares_display_names_exactly(
    workspace: str, lakehouse: str, error: str
) -> None:
    loader, _, _ = _replay_loader("workspace_get", "lakehouse_get", lakehouse_name=None)
    with pytest.raises(LoadError, match=f"^{re.escape(error)}$"):
        loader.verify_target(workspace, lakehouse)


def _ids_in_upper_case(name: str, ws: str, lh: str) -> Fixture:
    """A fixture whose request has the lower-case ids and whose body has upper."""
    text = load_fixture("fabric", name).model_dump_json()
    text = text.replace(WS, ws).replace(LH, lh)
    data = Fixture.model_validate_json(text).model_dump(mode="json")
    body = data["response"]["body"]
    body["id"] = (lh if name == "lakehouse_get" else ws).upper()
    if name == "lakehouse_get":
        body["workspaceId"] = ws.upper()
    return Fixture.model_validate(data)


def test_verify_target_matches_ids_in_any_case() -> None:
    ws, lh = (
        "aaaaaaaa-1111-4111-8111-111111111111",
        "bbbbbbbb-3333-4333-8333-333333333333",
    )
    transport = ReplayTransport(
        [_ids_in_upper_case(n, ws, lh) for n in ("workspace_get", "lakehouse_get")]
    )
    auth = AzureAuth(StaticCredential(), transport)
    OneLakeApiLoader(auth, ws, lh).verify_target("example-ws", "example_lh")
    transport.assert_all_used()


@pytest.mark.parametrize("status", [403, 500])
@pytest.mark.parametrize(
    ("fixture", "call", "step"),
    [
        ("workspace_get", "verify", "Get Fabric workspace for FABRIC_WORKSPACE_ID"),
        ("lakehouse_get", "sql_endpoint_id", "Get Lakehouse"),
    ],
)
def test_a_failed_read_raises_and_is_not_not_found(
    status: int, fixture: str, call: str, step: str
) -> None:
    loader, _, _ = _replay_loader(error_fx(fixture, status, "Denied"))
    match = f"^{re.escape(step)} failed: .*returned {status}: Denied"
    with pytest.raises(LoadError, match=match) as raised:
        if call == "verify":
            loader.verify_target("example-ws", "example_lh")
        else:
            loader.sql_endpoint_id()
    assert not isinstance(raised.value, FabricNotFoundError)
    assert isinstance(raised.value, FabricApiError)
    assert raised.value.status == status
    assert raised.value.error_code == "Denied"


@pytest.mark.parametrize("status", [403, 500])
def test_a_failed_lakehouse_read_in_verify_raises(status: int) -> None:
    loader, _, _ = _replay_loader(
        "workspace_get", error_fx("lakehouse_get", status, "Denied")
    )
    with pytest.raises(
        LoadError,
        match=f"^Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID failed: .*{status}",
    ):
        loader.verify_target("example-ws", "example_lh")


def test_a_step_keeps_the_error_type_status_and_code() -> None:
    loader, _, _ = _replay_loader(
        "workspace_get", error_fx("lakehouse_get", 404, "ItemNotFound")
    )
    with pytest.raises(
        FabricNotFoundError,
        match=r"^Get Fabric Lakehouse for FABRIC_LAKEHOUSE_ID failed: .*returned 404",
    ) as raised:
        loader.verify_target("example-ws", "example_lh")
    assert raised.value.status == 404
    assert raised.value.error_code == "ItemNotFound"
    assert isinstance(raised.value.__cause__, FabricApiError)


def test_verify_target_passes_with_no_sql_endpoint_properties() -> None:
    loader, transport, _ = _replay_loader(
        "workspace_get", _lakehouse(properties={"defaultSchema": "dbo"})
    )
    loader.verify_target("example-ws", "example_lh")
    transport.assert_all_used()


def test_sql_endpoint_id_needs_endpoint_properties() -> None:
    loader, _, _ = _replay_loader(_lakehouse(properties={"defaultSchema": "dbo"}))
    with pytest.raises(LoadError, match=r"returned no sqlEndpointProperties\.id"):
        loader.sql_endpoint_id()


def test_sql_endpoint_id_needs_an_id() -> None:
    endpoint = {
        "connectionString": None,
        "id": None,
        "provisioningStatus": "InProgress",
    }
    loader, _, _ = _replay_loader(
        _lakehouse(properties={"sqlEndpointProperties": endpoint})
    )
    with pytest.raises(LoadError, match=r"returned no sqlEndpointProperties\.id"):
        loader.sql_endpoint_id()


REFRESH = ("lakehouse_get", "refresh_202", "operation_succeeded")


def test_refresh_returns_typed_statuses() -> None:
    loader, transport, time = _replay_loader(*REFRESH, "refresh_result")
    synced = loader.refresh_metadata()
    assert [(s.table_name, s.status) for s in synced] == [
        ("drug", "Success"),
        ("trial", "NotRun"),
    ]
    assert all(isinstance(s, TableSyncStatus) for s in synced)
    assert transport.received[1].url == loader.refresh_url(
        "44444444-4444-4444-8444-444444444444"
    )
    assert time.sleeps == [60.0]
    transport.assert_all_used()


def test_refresh_raises_on_a_failed_table() -> None:
    loader, _, _ = _replay_loader(*REFRESH, "refresh_result_failure")
    with pytest.raises(
        LoadError, match=r"^Refresh SQL endpoint metadata failed: .*\['trial'\]"
    ):
        loader.refresh_metadata()


@pytest.mark.parametrize("body", [{"status": "Succeeded"}, {"value": "drug"}])
def test_refresh_raises_on_a_missing_or_malformed_value(body: object) -> None:
    # Before the A2 client a malformed value became an empty list.
    loader, _, _ = _replay_loader(*REFRESH, fx("refresh_result", body=body))
    with pytest.raises(LoadError, match=r"^Refresh SQL endpoint metadata failed: "):
        loader.refresh_metadata()


def test_the_default_target_and_construction_send_nothing() -> None:
    loader, transport, _ = _replay_loader(lakehouse_name=None)
    loader.verify_target(None, DEFAULT_NAMES.lakehouse)
    loader.file_url("Files/a.parquet")
    loader.lakehouse_url()
    assert transport.received == []


class _NoLogin:
    def get_token(self, *scopes: str, **kwargs: Any) -> AccessToken:  # noqa: ANN401
        raise ClientAuthenticationError("az login needed")


def test_fabric_target_reports_an_auth_failure(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transport = ReplayTransport([])
    auth = AzureAuth(_NoLogin(), transport)
    monkeypatch.setattr(fabric_target, "azure_auth", lambda _env: auth)
    env = {
        "FABRIC_WORKSPACE_NAME": "example-ws",
        "FABRIC_WORKSPACE_ID": WS,
        "FABRIC_LAKEHOUSE_ID": LH,
    }
    with pytest.raises(
        LoadError, match=r"Could not verify FABRIC_SQL_ENDPOINT: .*az login needed"
    ):
        fabric_target.verify_fabric_sql_target(env, "example_lh", "x")
    assert transport.received == []


TARGET_ENV = {"FABRIC_WORKSPACE_ID": WS, "FABRIC_LAKEHOUSE_ID": LH}


def _replay_target(
    monkeypatch: pytest.MonkeyPatch, *fixtures: Fixture | str
) -> ReplayTransport:
    transport = ReplayTransport([fx(f) if isinstance(f, str) else f for f in fixtures])
    auth = AzureAuth(StaticCredential(), transport)
    monkeypatch.setattr(fabric_target, "azure_auth", lambda _env: auth)
    return transport


def test_fabric_target_wraps_a_fabric_error(monkeypatch: pytest.MonkeyPatch) -> None:
    _replay_target(monkeypatch, error_fx("workspace_get", 403, "Denied"))
    env = TARGET_ENV | {"FABRIC_WORKSPACE_NAME": "example-ws"}
    with pytest.raises(
        LoadError,
        match=r"^Could not verify FABRIC_SQL_ENDPOINT: Get Fabric workspace for "
        r"FABRIC_WORKSPACE_ID failed: .*returned 403: Denied",
    ) as raised:
        fabric_target.verify_fabric_sql_target(env, "example_lh", "x")
    assert isinstance(raised.value.__cause__, FabricApiError)


@pytest.mark.parametrize(
    ("workspace", "endpoint", "fixtures", "error"),
    [
        (
            "other-ws",
            "x",
            ("workspace_get",),
            "Get Fabric workspace for FABRIC_WORKSPACE_ID: "
            "expected displayName 'other-ws', got 'example-ws'",
        ),
        (
            "example-ws",
            "other.datawarehouse.fabric.microsoft.com",
            ("workspace_get", "lakehouse_get"),
            "FABRIC_SQL_ENDPOINT does not match the SQL endpoint of "
            "Lakehouse 'example_lh'.",
        ),
    ],
)
def test_fabric_target_passes_a_mismatch_through(
    monkeypatch: pytest.MonkeyPatch,
    workspace: str,
    endpoint: str,
    fixtures: tuple[str, ...],
    error: str,
) -> None:
    transport = _replay_target(monkeypatch, *fixtures)
    env = TARGET_ENV | {"FABRIC_WORKSPACE_NAME": workspace}
    with pytest.raises(LoadError, match=f"^{re.escape(error)}$") as raised:
        fabric_target.verify_fabric_sql_target(env, "example_lh", endpoint)
    assert type(raised.value) is LoadError
    assert raised.value.__cause__ is None
    transport.assert_all_used()


def test_subprocess_runner() -> None:
    runner = SubprocessRunner(timeout_s=30)
    result = runner.run([sys.executable, "-c", "import sys; sys.exit(3)"])
    assert result.returncode == 3
    with pytest.raises(LoadError, match="cannot run"):
        runner.run(["pharma-load-no-such-command"])
