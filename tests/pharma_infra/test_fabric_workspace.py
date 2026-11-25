"""``pharma-infra fabric workspace`` commands with a fake shell."""

from __future__ import annotations

from pharma_infra.core.context import Completed
from pharma_infra.fabric import workspace
from pharma_settings import read_env_file

FABRIC_ENV = {
    "FABRIC_WORKSPACE_NAME": "pharma-ws",
    "FABRIC_WORKSPACE_ID": "ws-id",
    "FABRIC_LAKEHOUSE_ID": "lh-id",
    "FABRIC_SQL_ENDPOINT": "abc.datawarehouse.fabric.microsoft.com",
}
LH = "pharma-ws.Workspace/SUPPLY_DEMO.Lakehouse"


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
    assert ["fab", "mkdir", LH, "-P", "enableSchemas=true"] in shell.calls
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
    shell.responses[("fab", "exists")] = _exists("pharma-ws.Workspace", LH)
    env = {**FABRIC_ENV, "FABRIC_CAPACITY_NAME": "pharmacap"}
    workspace.run(make_ctx(env), "create")
    assert not shell.ran("fab", "mkdir")


def test_workspace_delete(make_ctx, shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("fab", "exists")] = _exists("pharma-ws.Workspace")
    assert workspace.run(make_ctx(FABRIC_ENV), "delete") == 0
    assert shell.calls[-1] == ["fab", "rm", "pharma-ws.Workspace", "-f"]
