"""``pharma-dbx genie-export``: a read-only export of the live Genie space.

The SDK's own GenieAPI runs against a stub ApiClient that answers from
tests/fixtures/databricks/genie_get_space.json, so the request the SDK builds
and the GenieSpace it parses are both real. Nothing reaches the network.
"""

from __future__ import annotations

import json
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from databricks.sdk.core import ApiClient
from databricks.sdk.errors import NotFound, PermissionDenied
from databricks.sdk.service.dashboards import GenieAPI

from pharma_semantic.databricks import deploy, genie_export
from pharma_semantic.databricks.cli import main
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_FAILED, EXIT_OK

REPO = Path(__file__).resolve().parents[2]
COMMITTED = REPO / "semantic" / "databricks"
FIXTURE = REPO / "tests" / "fixtures" / "databricks" / "genie_get_space.json"
SPACE_ID = "01f0c9a7e3b54d2a8f6e1b0c4d7a9e35"
ID_SETTING = "PHARMA_GENIE_SPACE_ID"

# GenieAPI.__init__ has no annotations, so mypy needs a typed name to call it.
_genie_api = cast("Callable[[ApiClient], GenieAPI]", GenieAPI)


def _committed_serialized_space() -> str:
    space = json.loads((COMMITTED / "genie" / "space.json").read_text())
    return cast(str, space["serialized_space"])


def _response(**changes: object) -> dict[str, Any]:
    """The fixture response, with the test's space id and ``changes`` applied.
    A change to None drops the field."""
    response = json.loads(FIXTURE.read_text())["response"]
    response["space_id"] = SPACE_ID
    response.update(changes)
    return {key: value for key, value in response.items() if value is not None}


@dataclass
class StubApi:
    """Stands in for the SDK ApiClient. Records each call, then answers."""

    response: dict[str, Any] = field(default_factory=_response)
    error: Exception | None = None
    calls: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)
    _cfg: SimpleNamespace = field(
        default_factory=lambda: SimpleNamespace(workspace_id=None)
    )

    def do(
        self, method: str, path: str, query: dict[str, Any] | None = None, **_: object
    ) -> dict[str, Any]:
        self.calls.append((method, path, dict(query or {})))
        if self.error is not None:
            raise self.error
        return self.response


@dataclass
class Workspace:
    api: StubApi = field(default_factory=StubApi)
    profiles: list[str | None] = field(default_factory=list)

    @property
    def genie(self) -> GenieAPI:
        return _genie_api(cast(ApiClient, self.api))


@pytest.fixture
def workspace(monkeypatch: pytest.MonkeyPatch) -> Workspace:
    ws = Workspace()

    def factory(profile: str | None) -> Workspace:
        ws.profiles.append(profile)
        return ws

    monkeypatch.setattr(deploy, "workspace_client", factory)
    return ws


@pytest.fixture
def space_id(monkeypatch: pytest.MonkeyPatch) -> str:
    monkeypatch.setenv(ID_SETTING, SPACE_ID)
    return SPACE_ID


def _no_id_in(*texts: str) -> None:
    for text in texts:
        assert SPACE_ID not in text


def test_the_fixture_has_the_request_the_sdk_sends() -> None:
    request = json.loads(FIXTURE.read_text())["request"]
    api = StubApi()
    _genie_api(cast(ApiClient, api)).get_space(SPACE_ID, include_serialized_space=True)
    path = request["path"].replace("{space_id}", SPACE_ID)
    assert api.calls == [(request["method"], path, request["query"])]


@pytest.mark.usefixtures("space_id")
def test_an_export_of_the_committed_space_round_trips_to_its_snapshot_part(
    workspace: Workspace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    committed = _committed_serialized_space()
    workspace.api.response = _response(serialized_space=committed)
    monkeypatch.setenv("DATABRICKS_CONFIG_PROFILE", "pharma-admin")
    out = tmp_path / "live_space.json"

    assert main(["genie-export", "--out", str(out)]) == EXIT_OK
    exported = capsys.readouterr()

    assert workspace.profiles == ["pharma-admin"]
    assert workspace.api.calls == [
        ("GET", f"/api/2.0/genie/spaces/{SPACE_ID}", {"include_serialized_space": True})
    ]
    assert json.loads(out.read_text()) == {"serialized_space": committed}
    assert [path.name for path in tmp_path.iterdir()] == [out.name]
    _no_id_in(exported.out, exported.err, out.read_text())

    argv = ["snapshot", "--dir", str(COMMITTED), "--serialized-space", str(out)]
    assert main(argv) == EXIT_OK
    parts = json.loads(capsys.readouterr().out)["parts"]
    expected = json.loads((COMMITTED / "snapshot.json").read_text())["parts"]
    assert parts["genie_space"] == expected["genie_space"]
    assert parts == expected


def test_a_missing_space_id_exits_before_any_client_is_made(
    workspace: Workspace, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    out = tmp_path / "live_space.json"

    assert main(["genie-export", "--out", str(out)]) == EXIT_CONFIG

    err = capsys.readouterr().err
    assert deploy.GENIE_SPACE_VAR in err
    assert ID_SETTING in err
    assert workspace.profiles == []
    assert not out.exists()


@pytest.mark.usefixtures("space_id")
@pytest.mark.parametrize(
    "error",
    [
        pytest.param(
            NotFound(
                f"Genie space {SPACE_ID} does not exist.",
                error_code="RESOURCE_DOES_NOT_EXIST",
            ),
            id="not-found",
        ),
        pytest.param(
            PermissionDenied(
                f"User has no CAN EDIT on {SPACE_ID}.", error_code="PERMISSION_DENIED"
            ),
            id="permission-denied",
        ),
        pytest.param(
            ValueError(f"default auth: cannot configure for {SPACE_ID}"),
            id="sign-in",
        ),
    ],
)
def test_an_sdk_error_exits_failed_and_writes_nothing(
    error: Exception,
    workspace: Workspace,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    workspace.api.error = error
    out = tmp_path / "live_space.json"
    out.write_text("earlier export")

    assert main(["genie-export", "--out", str(out)]) == EXIT_FAILED

    captured = capsys.readouterr()
    assert type(error).__name__ in captured.err
    assert deploy.GENIE_SPACE_VAR in captured.err
    assert out.read_text() == "earlier export"
    _no_id_in(captured.out, captured.err)


NOT_AN_OBJECT = "returned a serialized_space that is not a JSON object"


@pytest.mark.parametrize(
    ("serialized_space", "message"),
    [
        pytest.param(None, "returned no serialized_space", id="absent"),
        pytest.param("", NOT_AN_OBJECT, id="empty"),
        pytest.param("  \n", NOT_AN_OBJECT, id="blank"),
        pytest.param("not json", NOT_AN_OBJECT, id="not-json"),
        pytest.param("[]", NOT_AN_OBJECT, id="not-an-object"),
    ],
)
@pytest.mark.usefixtures("space_id")
def test_a_response_without_a_serialized_space_exits_failed_and_writes_nothing(
    serialized_space: str | None,
    message: str,
    workspace: Workspace,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    workspace.api.response = _response(serialized_space=serialized_space)
    out = tmp_path / "live_space.json"
    out.write_text("earlier export")

    assert main(["genie-export", "--out", str(out)]) == EXIT_FAILED

    captured = capsys.readouterr()
    assert message in captured.err
    assert out.read_text() == "earlier export"
    _no_id_in(captured.out, captured.err)


REAL_WRITE_TEXT = Path.write_text


def _full_disk(self: Path, data: str, encoding: str | None = None) -> int:
    """Put part of the text down, then fail as a full disk does."""
    REAL_WRITE_TEXT(self, data[:10], encoding=encoding)
    raise OSError(28, "No space left on device")


def _no_replace(self: Path, target: Path) -> Path:
    raise OSError(18, "Cross-device link")


@pytest.mark.parametrize(
    ("name", "broken"),
    [
        pytest.param("write_text", _full_disk, id="write-fails"),
        pytest.param("replace", _no_replace, id="replace-fails"),
    ],
)
@pytest.mark.usefixtures("space_id", "workspace")
def test_a_failed_write_leaves_the_old_file_and_no_temp_file(
    name: str,
    broken: object,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    out = tmp_path / "live_space.json"
    out.write_text("earlier export")
    monkeypatch.setattr(Path, name, broken)

    assert main(["genie-export", "--out", str(out)]) == EXIT_FAILED

    assert out.read_text() == "earlier export"
    assert [path.name for path in tmp_path.iterdir()] == [out.name]
    _no_id_in(*capsys.readouterr())


def test_a_failed_first_write_leaves_no_file(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    out = tmp_path / "live_space.json"
    monkeypatch.setattr(Path, "write_text", _full_disk)

    with pytest.raises(OSError, match="No space left"):
        genie_export.write_export(out, '{"version":2}')

    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    ("error", "response"),
    [
        pytest.param(NotFound(f"Genie space {SPACE_ID} not found."), None, id="sdk"),
        pytest.param(None, _response(serialized_space=None), id="no-space"),
    ],
)
def test_the_error_and_its_traceback_never_name_the_space_id(
    error: Exception | None, response: dict[str, Any] | None
) -> None:
    api = StubApi(error=error)
    if response is not None:
        api.response = response
    genie = _genie_api(cast(ApiClient, api))

    with pytest.raises(deploy.DeployError) as excinfo:
        genie_export.export_space(genie, SPACE_ID)

    _no_id_in(str(excinfo.value), "".join(traceback.format_exception(excinfo.value)))
    assert deploy.GENIE_SPACE_VAR in str(excinfo.value)
