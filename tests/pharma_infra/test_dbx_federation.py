"""``pharma-infra databricks federation`` with a fake az, fab and workspace client."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied
from databricks.sdk.service.sql import StatementState

from pharma_infra import cli
from pharma_infra.core.context import Completed, InfraError
from pharma_infra.databricks import federation

ENV = {
    "AZURE_SUBSCRIPTION_ID": "sub",
    "AZURE_RESOURCE_GROUP": "rg",
    "AZURE_LOCATION": "eastus2",
    "FABRIC_WORKSPACE_NAME": "pharma-ws",
    "FABRIC_WORKSPACE_ID": "ws-guid",
    "FABRIC_LAKEHOUSE_ID": "lh-guid",
    "DATABRICKS_WAREHOUSE_ID": "wh-1",
}
CONNECTOR = [
    "--name", "pharma-onelake-connector",
    "--resource-group", "rg",
    "--subscription", "sub",
]  # fmt: skip
CONNECTOR_JSON = json.dumps(
    {"id": "/subscriptions/sub/connector", "identity": {"principalId": "mi-1"}}
)


class Info(SimpleNamespace):
    def as_dict(self) -> dict[str, Any]:
        return dict(vars(self))


@dataclass
class FakeObjects:
    """A UC object API: ``get`` raises NotFound for a name it does not hold."""

    kind: str
    names: set[str] = field(default_factory=set)
    calls: list[tuple[str, ...]] = field(default_factory=list)
    error: Exception | None = None
    metadata: dict[str, dict[str, Any]] = field(default_factory=dict)

    def get(self, name: str) -> Any:
        if self.error:
            raise self.error
        if name not in self.names:
            raise NotFound(f"{self.kind} {name} does not exist")
        return Info(name=name, kind=self.kind, **self.metadata.get(name, {}))

    def create(self, *, name: str, **kwargs: Any) -> Any:
        self.calls.append(("create", name))
        self.kwargs = kwargs
        self.names.add(name)
        return Info(name=name)

    def delete(self, name: str, **kwargs: Any) -> None:
        self.calls.append(("delete", name, *(f"{k}={v}" for k, v in kwargs.items())))
        self.names.discard(name)


@dataclass
class FakeStatements:
    executed: list[str] = field(default_factory=list)

    def execute_statement(self, *, statement: str, **kwargs: Any) -> Any:
        self.executed.append(statement)
        return SimpleNamespace(
            statement_id="st",
            status=SimpleNamespace(state=StatementState.SUCCEEDED),
            result=SimpleNamespace(data_array=[]),
            manifest=SimpleNamespace(total_chunk_count=1),
        )


@dataclass
class FakeWorkspace:
    storage_credentials: FakeObjects = field(
        default_factory=lambda: FakeObjects("credential")
    )
    connections: FakeObjects = field(default_factory=lambda: FakeObjects("connection"))
    catalogs: FakeObjects = field(default_factory=lambda: FakeObjects("catalog"))
    statement_execution: FakeStatements = field(default_factory=FakeStatements)


@pytest.fixture
def workspace() -> FakeWorkspace:
    return FakeWorkspace()


@pytest.fixture
def azure(shell):  # type: ignore[no-untyped-def]
    """A fake az and fab where the connector and the workspace exist."""
    shell.responses.update(
        {
            ("az", "databricks", "access-connector", "show"): Completed(
                0, CONNECTOR_JSON
            ),
            ("fab", "exists"): Completed(0, "* true\n"),
        }
    )
    return shell


@pytest.fixture(autouse=True)
def named_fabric_ids(shell) -> None:  # type: ignore[no-untyped-def]
    shell.responses.update(
        {
            ("fab", "get", "pharma-ws.Workspace"): Completed(0, '"ws-guid"'),
            ("fab", "get", "pharma-ws.Workspace/SUPPLY_DEMO.Lakehouse"): Completed(
                0, '"lh-guid"'
            ),
        }
    )


def _calls(shell, *prefix: str) -> list[list[str]]:  # type: ignore[no-untyped-def]
    return [c for c in shell.calls if tuple(c[: len(prefix)]) == prefix]


def test_create_builds_every_object(make_ctx, shell, workspace, capsys) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "databricks", "access-connector", "show")] = lambda c: (
        Completed(3, "", "not found")
        if not _calls(shell, "az", "databricks", "access-connector", "create")
        else Completed(0, CONNECTOR_JSON)
    )
    assert federation.run(make_ctx(ENV, workspace=workspace), "create") == 0
    created = _calls(shell, "az", "databricks", "access-connector", "create")
    assert created == [
        ["az", "databricks", "access-connector", "create", *CONNECTOR,
         "--location", "eastus2", "--identity-type", "SystemAssigned",
         "--tags", "project=semantic-pharma"]
    ]  # fmt: skip
    assert _calls(shell, "fab", "acl", "set") == [
        ["fab", "acl", "set", "pharma-ws.Workspace", "-I", "mi-1",
         "-R", "Contributor", "-f"]
    ]  # fmt: skip
    creds = workspace.storage_credentials
    assert creds.calls == [("create", "onelake_supply_cred")]
    assert creds.kwargs["azure_managed_identity"].access_connector_id == (
        "/subscriptions/sub/connector"
    )
    assert creds.kwargs["comment"] == (
        "Access connector for OneLake federation to SUPPLY_DEMO"
    )
    assert workspace.statement_execution.executed == [
        "CREATE CONNECTION onelake_supply_demo TYPE onelake\n"
        "OPTIONS (workspace 'ws-guid', credential 'onelake_supply_cred')",
        "CREATE FOREIGN CATALOG IF NOT EXISTS supply_demo USING CONNECTION "
        "onelake_supply_demo\nOPTIONS (data_item 'lh-guid', item_type 'Lakehouse', "
        "create_volume_for_lakehouse_files 'false')",
    ]
    err = capsys.readouterr().err
    assert "Connector identity principal id: mi-1" in err
    assert "Running SQL file infra/databricks/sql/federation_connection.sql" in err


@pytest.mark.parametrize(
    ("setting", "stale_id"),
    [
        ("FABRIC_WORKSPACE_ID", "main-workspace"),
        ("FABRIC_LAKEHOUSE_ID", "main-lakehouse"),
    ],
)
def test_create_rejects_stale_fabric_ids_before_writes(  # type: ignore[no-untyped-def]
    make_ctx, azure, workspace, setting, stale_id
) -> None:
    with pytest.raises(InfraError, match=rf"{setting}.*{stale_id}"):
        federation.run(
            make_ctx({**ENV, setting: stale_id}, workspace=workspace), "create"
        )

    assert not _calls(azure, "az", "databricks", "access-connector", "create")
    assert not _calls(azure, "fab", "acl", "set")
    assert workspace.storage_credentials.calls == []
    assert workspace.statement_execution.executed == []


@pytest.mark.parametrize("action", ["create", "delete"])
@pytest.mark.parametrize("stale", ["connection", "catalog"])
def test_existing_federation_with_a_different_target_is_untouched(  # type: ignore[no-untyped-def]
    make_ctx, azure, workspace, stale, action
) -> None:
    if stale == "connection":
        workspace.connections.names.add("onelake_supply_demo")
        workspace.connections.metadata["onelake_supply_demo"] = {
            "options": {
                "workspace": "main-workspace",
                "credential": "onelake_supply_cred",
            }
        }
    else:
        workspace.catalogs.names.add("supply_demo")
        workspace.catalogs.metadata["supply_demo"] = {
            "connection_name": "onelake_supply_demo",
            "options": {"data_item": "main-lakehouse"},
        }
    with pytest.raises(InfraError, match=rf"Existing OneLake {stale}"):
        federation.run(make_ctx(ENV, workspace=workspace), action)

    assert not _calls(azure, "fab", "acl")
    assert not _calls(azure, "az", "databricks", "access-connector", "delete")
    assert workspace.catalogs.calls == []
    assert workspace.connections.calls == []
    assert workspace.storage_credentials.calls == []
    assert workspace.statement_execution.executed == []


def test_create_again_skips_existing_objects(
    make_ctx, azure, workspace, capsys
) -> None:  # type: ignore[no-untyped-def]
    workspace.storage_credentials.names.add("onelake_supply_cred")
    workspace.connections.names.add("onelake_supply_demo")
    workspace.connections.metadata["onelake_supply_demo"] = {
        "options": {"workspace": "ws-guid", "credential": "onelake_supply_cred"}
    }
    federation.run(make_ctx(ENV, workspace=workspace), "create")
    assert not _calls(azure, "az", "databricks", "access-connector", "create")
    assert workspace.storage_credentials.calls == []
    executed = workspace.statement_execution.executed
    assert len(executed) == 1 and executed[0].startswith("CREATE FOREIGN CATALOG")
    # Setting the same Fabric role twice is harmless, so create always sets it.
    assert len(_calls(azure, "fab", "acl", "set")) == 1
    err = capsys.readouterr().err
    assert "Access connector pharma-onelake-connector already exists." in err
    assert "Storage credential onelake_supply_cred already exists." in err
    assert "Connection onelake_supply_demo already exists." in err


def test_create_uses_the_names_from_the_settings(make_ctx, azure, workspace) -> None:  # type: ignore[no-untyped-def]
    env = {
        **ENV,
        "AZURE_ACCESS_CONNECTOR_NAME": "conn",
        "DATABRICKS_ONELAKE_CREDENTIAL": "cred",
        "DATABRICKS_ONELAKE_CONNECTION": "link",
    }
    federation.run(make_ctx(env, workspace=workspace), "create")
    assert workspace.storage_credentials.calls == [("create", "cred")]
    assert (
        "CREATE CONNECTION link TYPE onelake"
        in (workspace.statement_execution.executed[0])
    )
    assert _calls(azure, "az", "databricks", "access-connector", "show")[0][5] == "conn"


def test_create_does_not_treat_a_refused_check_as_missing(
    make_ctx, azure, workspace
) -> None:  # type: ignore[no-untyped-def]
    workspace.storage_credentials.error = PermissionDenied("no access")
    with pytest.raises(PermissionDenied):
        federation.run(make_ctx(ENV, workspace=workspace), "create")
    assert workspace.storage_credentials.calls == []


def test_create_fails_on_bad_connector_json(make_ctx, shell, workspace) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "databricks", "access-connector", "show")] = Completed(
        0, "{}"
    )
    with pytest.raises(InfraError, match="access connector JSON"):
        federation.run(make_ctx(ENV, workspace=workspace), "create")


def test_show_prints_each_object(make_ctx, azure, workspace, capsys) -> None:  # type: ignore[no-untyped-def]
    workspace.storage_credentials.names.add("onelake_supply_cred")
    workspace.connections.names.add("onelake_supply_demo")
    workspace.catalogs.names.add("supply_demo")
    federation.run(make_ctx(ENV, workspace=workspace), "show")
    assert _calls(azure, "fab", "acl", "ls") == [
        ["fab", "acl", "ls", "pharma-ws.Workspace"]
    ]
    assert not _calls(azure, "fab", "acl", "get")
    show = _calls(azure, "az", "databricks", "access-connector", "show")[0]
    assert "--query" in show
    out = capsys.readouterr().out
    assert '"name": "onelake_supply_cred"' in out
    assert '"kind": "catalog"' in out


def test_show_reports_each_object_present(make_ctx, azure, workspace, capsys) -> None:  # type: ignore[no-untyped-def]
    workspace.storage_credentials.names.add("onelake_supply_cred")
    workspace.connections.names.add("onelake_supply_demo")
    workspace.catalogs.names.add("supply_demo")
    assert federation.run(make_ctx(ENV, workspace=workspace), "show") == 0
    out = capsys.readouterr().out
    assert "access connector pharma-onelake-connector: present" in out
    assert "storage credential onelake_supply_cred: present" in out
    assert "connection onelake_supply_demo: present" in out
    assert "foreign catalog supply_demo: present" in out


def test_show_reports_every_missing_object_then_fails(
    make_ctx, shell, workspace, capsys
) -> None:  # type: ignore[no-untyped-def]
    """A missing connector does not hide the state of the UC objects."""
    shell.responses[("az", "databricks", "access-connector", "show")] = Completed(3)
    workspace.connections.names.add("onelake_supply_demo")
    with pytest.raises(InfraError) as caught:
        federation.run(make_ctx(ENV, workspace=workspace), "show")
    assert str(caught.value) == (
        "Missing: access connector pharma-onelake-connector, storage credential "
        "onelake_supply_cred, foreign catalog supply_demo. "
        "Run pharma-infra databricks federation create."
    )
    out = capsys.readouterr().out
    assert "access connector pharma-onelake-connector: missing" in out
    assert "storage credential onelake_supply_cred: missing" in out
    assert "connection onelake_supply_demo: present" in out
    assert '"kind": "connection"' in out
    assert "foreign catalog supply_demo: missing" in out


def test_show_fails_when_az_fails_for_another_reason(
    make_ctx, shell, workspace, capsys
) -> None:  # type: ignore[no-untyped-def]
    """Only exit 3 means the connector is missing. An expired login is an error."""
    shell.responses[("az", "databricks", "access-connector", "show")] = Completed(
        1, "", "ERROR: AADSTS700082: The refresh token has expired.\n"
    )
    with pytest.raises(InfraError) as caught:
        federation.run(make_ctx(ENV, workspace=workspace), "show")
    assert str(caught.value) == (
        "az databricks access-connector show failed with exit code 1: "
        "ERROR: AADSTS700082: The refresh token has expired."
    )
    assert "missing" not in capsys.readouterr().out


def test_show_does_not_treat_a_refused_check_as_missing(
    make_ctx, azure, workspace
) -> None:  # type: ignore[no-untyped-def]
    workspace.catalogs.error = PermissionDenied("no access")
    with pytest.raises(PermissionDenied):
        federation.run(make_ctx(ENV, workspace=workspace), "show")


def test_delete_rejects_a_mismatched_fabric_acl_target(
    make_ctx, azure, workspace
) -> None:  # type: ignore[no-untyped-def]
    workspace.storage_credentials.names.add("onelake_supply_cred")
    env = {**ENV, "FABRIC_WORKSPACE_ID": "different-workspace"}
    with pytest.raises(InfraError, match="FABRIC_WORKSPACE_ID"):
        federation.run(make_ctx(env, workspace=workspace), "delete")
    assert not _calls(azure, "fab", "acl", "rm")
    assert not _calls(azure, "az", "databricks", "access-connector", "delete")
    assert workspace.storage_credentials.calls == []


@pytest.mark.parametrize("with_ids", [True, False])
def test_delete_removes_everything_in_order(
    make_ctx, azure, workspace, with_ids
) -> None:  # type: ignore[no-untyped-def]
    workspace.storage_credentials.names.add("onelake_supply_cred")
    workspace.connections.names.add("onelake_supply_demo")
    workspace.catalogs.names.add("supply_demo")
    env = ENV.copy()
    if with_ids:
        workspace.connections.metadata["onelake_supply_demo"] = {
            "options": {"workspace": "ws-guid", "credential": "onelake_supply_cred"}
        }
        workspace.catalogs.metadata["supply_demo"] = {
            "connection_name": "onelake_supply_demo",
            "options": {"data_item": "lh-guid"},
        }
    else:
        env.pop("FABRIC_WORKSPACE_ID")
        env.pop("FABRIC_LAKEHOUSE_ID")
    federation.run(make_ctx(env, workspace=workspace), "delete")
    assert workspace.catalogs.calls == [("delete", "supply_demo", "force=True")]
    assert workspace.connections.calls == [("delete", "onelake_supply_demo")]
    assert workspace.storage_credentials.calls == [
        ("delete", "onelake_supply_cred", "force=True")
    ]
    assert _calls(azure, "fab", "acl", "rm") == [
        ["fab", "acl", "rm", "pharma-ws.Workspace", "-I", "mi-1", "-f"]
    ]
    assert _calls(azure, "az", "databricks", "access-connector", "delete") == [
        ["az", "databricks", "access-connector", "delete", *CONNECTOR]
    ]


def test_delete_skips_missing_objects(make_ctx, shell, workspace) -> None:  # type: ignore[no-untyped-def]
    shell.responses[("az", "databricks", "access-connector", "show")] = Completed(3)
    federation.run(make_ctx(ENV, workspace=workspace), "delete")
    assert workspace.catalogs.calls == []
    assert workspace.connections.calls == []
    assert workspace.storage_credentials.calls == []
    assert not _calls(shell, "fab", "acl", "rm")
    assert not _calls(shell, "az", "databricks", "access-connector", "delete")


def test_delete_keeps_the_acl_when_the_workspace_is_gone(
    make_ctx, azure, workspace
) -> None:  # type: ignore[no-untyped-def]
    azure.responses[("fab", "exists")] = Completed(0, "* false\n")
    federation.run(make_ctx(ENV, workspace=workspace), "delete")
    assert not _calls(azure, "fab", "acl", "rm")
    assert _calls(azure, "az", "databricks", "access-connector", "delete")


def test_delete_asks_first(make_ctx, azure, workspace, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        federation.run(make_ctx(ENV, workspace=workspace, assume_yes=False), "delete")
    assert "Delete foreign catalog supply_demo" in asker.prompts[0]
    assert workspace.catalogs.calls == []


def test_dry_run_builds_no_client_and_runs_nothing(make_ctx, shell, capsys) -> None:  # type: ignore[no-untyped-def]
    for action in ("create", "show", "delete"):
        ctx = make_ctx({}, dry_run=True)

        def no_client(env: object) -> object:
            raise AssertionError("a dry run built a client")

        ctx.make_account = no_client
        ctx.make_workspace = no_client
        assert federation.run(ctx, action) == 0
    assert shell.calls == []
    err = capsys.readouterr().err
    assert (
        "+ az databricks access-connector create --name pharma-onelake-connector"
        in (err)
    )
    assert "-I '<connector-principal-id>' -R Contributor -f" in err
    assert "+ workspace storage-credentials create onelake_supply_cred" in err
    assert "CREATE CONNECTION onelake_supply_demo TYPE onelake" in err
    assert "+ fab acl ls '<FABRIC_WORKSPACE_NAME>.Workspace'" in err
    assert "+ workspace catalogs delete supply_demo --force" in err
    assert "+ az databricks access-connector delete" in err


def test_cli_parses_federation() -> None:
    args = cli.build_parser().parse_args(["databricks", "federation", "show"])
    assert (args.command, args.action) == ("federation", "show")
