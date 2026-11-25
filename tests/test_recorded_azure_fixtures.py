"""The fixtures recorded from the live tenant replay through the repo clients.

Rules:

- Each ``*_recorded.json`` under ``tests/fixtures/azure`` says
  ``"source": "recorded"``. Where a Microsoft Learn sample of the same call
  exists, the recorded file sits next to it and the sample stays a docs
  fixture, so the tests that read the sample keep their meaning.
- Each recorded response replays through the client that sends the call. Every
  response is used, and the parsed values are the scrubbed fakes the recorder
  wrote.
- No repo client reads a OneLake table yet, so that file is checked against
  its recorded URL and a typed model of its body.
- Two recorder runs made these files, and each started its numbered fakes at 1.
  The OneLake ids below come from the second run, so they do not name the same
  values as the Fabric ids from the first run.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator

import pytest
from pydantic import BaseModel

from pharma_infra.core.context import Context
from pharma_infra.databricks import access_connector
from pharma_infra.databricks.access_connector import Connector, ConnectorTarget
from pharma_infra.fabric import capacity
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_items import FabricItems
from pharma_load.onelake import OneLake

from .azure_replay import (
    FIXTURES,
    Fixture,
    ReplayTransport,
    StaticCredential,
    load_fixture,
)
from .pharma_load.fabric_replay import replay

SUB = "00000000-0000-0000-0000-000000000001"
GROUP = "TestRG"
CONNECTOR = "pharma-connector"
# Fabric fakes, from the first run.
WS = "11111111-1111-4111-8111-111111111111"
CAPACITY = "22222222-2222-4222-8222-222222222222"
LAKEHOUSE = "33333333-3333-4333-8333-333333333333"
SQL_ENDPOINT = "44444444-4444-4444-8444-444444444444"
# OneLake fakes, from the second run.
ONELAKE_WS = "11111111-1111-1111-1111-111111111111"
ONELAKE_LH = "22222222-2222-2222-2222-222222222222"
TABLE = "MATERIAL_NDC_XREF"
DBO_TABLES = (
    "BOM",
    "BOM_FLAT_LEGACY",
    "DC",
    "DC_INV",
    "MATERIAL",
    TABLE,
    "PLANT",
    "PLANT_MATERIAL",
    "PURCH_ORD",
    "PURCH_ORD_ARCHIVE",
    "SUPPLIER",
    "SUPPLIER_MATERIAL",
    "WHSLR",
    "WHSLR_SHIP",
)
RECORDED = {
    "arm": ("access_connector_get", "capacity_get"),
    "dfs": ("head_found", "list_tables", "list_tables_dbo"),
    "fabric": (
        "capacities_list",
        "lakehouses_list",
        "roles_list",
        "workspace_get",
        "workspaces_list",
    ),
    "onelake_table": ("get_table",),
}
# Areas with no Microsoft Learn sample of the recorded call.
NO_SAMPLE = {"onelake_table"}

Items = Callable[[str], FabricItems]


def recorded(area: str, name: str) -> Fixture:
    return load_fixture(area, f"{name}_recorded")


def arm_context(transport: ReplayTransport) -> Context:
    ctx = Context.create(
        dry_run=False,
        assume_yes=False,
        environ={
            "AZURE_SUBSCRIPTION_ID": SUB,
            "AZURE_RESOURCE_GROUP": GROUP,
            "FABRIC_CAPACITY_NAME": "pharmacap",
        },
    )
    ctx.make_azure = lambda _env: AzureAuth(
        credential=StaticCredential(), transport=transport
    )
    return ctx


@pytest.fixture
def items() -> Iterator[Items]:
    """``FabricItems`` over one recorded Fabric response, each one used."""
    with replay() as build:
        yield lambda name: FabricItems(build(f"{name}_recorded")[0])


def test_each_recorded_file_is_recorded_and_keeps_its_docs_sample() -> None:
    found = {
        (path.parent.name, path.stem.removesuffix("_recorded"))
        for path in FIXTURES.glob("*/*_recorded.json")
    }
    assert found == {(area, name) for area, names in RECORDED.items() for name in names}
    for area, name in sorted(found):
        assert recorded(area, name).source == "recorded"
        if area not in NO_SAMPLE:
            assert load_fixture(area, name).source == "docs"


def test_the_recorded_capacity_reads_as_paused() -> None:
    transport = ReplayTransport([recorded("arm", "capacity_get")])
    assert capacity.state(arm_context(transport)) == "Paused"
    transport.assert_all_used()


def test_the_recorded_connector_reads_its_id_identity_and_location() -> None:
    transport = ReplayTransport([recorded("arm", "access_connector_get")])
    target = ConnectorTarget(SUB, GROUP, CONNECTOR)
    found = access_connector.read(arm_context(transport), target, None)
    assert found == Connector(
        id=f"/subscriptions/{SUB}/resourceGroups/{GROUP}"
        f"/providers/Microsoft.Databricks/accessConnectors/{CONNECTOR}",
        principal_id="ffffffff-ffff-4fff-8fff-000000000001",
        location="eastus",
    )
    transport.assert_all_used()


def test_the_recorded_workspace_sits_on_our_capacity(items: Items) -> None:
    workspace = items("workspace_get").get_workspace(WS)
    assert (workspace.display_name, workspace.type, workspace.capacity_id) == (
        "semantic-pharma",
        "Workspace",
        CAPACITY,
    )


def test_the_recorded_workspace_list_names_only_ours(items: Items) -> None:
    workspaces = items("workspaces_list").list_workspaces()
    ours = [w for w in workspaces if w.id == WS]
    assert [w.display_name for w in ours] == ["semantic-pharma"]
    others = [w.display_name for w in workspaces if w.id != WS]
    assert others
    assert all(name.startswith("Other ") for name in others)


def test_the_recorded_capacity_list_names_only_ours(items: Items) -> None:
    capacities = items("capacities_list").list_capacities()
    ours = [
        (c.display_name, c.sku, c.region, c.state)
        for c in capacities
        if c.id == CAPACITY
    ]
    assert ours == [("pharmacap", "F2", "East US", "Inactive")]
    others = [c.display_name for c in capacities if c.id != CAPACITY]
    assert others
    assert all(name.startswith("Other ") for name in others)


def test_the_recorded_roles_are_an_admin_user_and_a_contributor_principal(
    items: Items,
) -> None:
    roles = items("roles_list").list_role_assignments(WS)
    assert [(r.role, r.principal.type) for r in roles] == [
        ("Admin", "User"),
        ("Contributor", "ServicePrincipal"),
    ]


def test_the_recorded_lakehouse_has_a_ready_sql_endpoint(items: Items) -> None:
    lakehouses = items("lakehouses_list").list_lakehouses(WS)
    assert [(lh.id, lh.display_name) for lh in lakehouses] == [
        (LAKEHOUSE, "SUPPLY_DEMO")
    ]
    properties = lakehouses[0].properties
    endpoint = properties.sql_endpoint_properties
    assert endpoint is not None
    assert (endpoint.id, endpoint.provisioning_status) == (SQL_ENDPOINT, "Success")
    assert properties.default_schema == "dbo"


def test_the_recorded_onelake_listing_and_head_replay() -> None:
    names = ("list_tables", "list_tables_dbo", "head_found")
    transport = ReplayTransport(recorded("dfs", name) for name in names)
    auth = AzureAuth(credential=StaticCredential(), transport=transport)
    lake = OneLake(auth, ONELAKE_WS, ONELAKE_LH)
    assert lake.list("Tables") == ("dbo",)
    assert lake.list("Tables/dbo") == DBO_TABLES
    assert lake.exists(f"Tables/dbo/{TABLE}")
    transport.assert_all_used()


class _Column(BaseModel):
    name: str
    type_name: str


class _Table(BaseModel):
    name: str
    schema_name: str
    columns: list[_Column]


def test_the_recorded_table_read_names_the_xref_columns() -> None:
    fixture = recorded("onelake_table", "get_table")
    assert (fixture.request.method, fixture.request.url) == (
        "GET",
        f"https://onelake.table.fabric.microsoft.com/delta/{ONELAKE_WS}/{ONELAKE_LH}"
        f"/api/2.1/unity-catalog/tables/{ONELAKE_LH}.dbo.{TABLE}",
    )
    assert fixture.response.status == 200
    table = _Table.model_validate(fixture.response.body)
    assert (table.name, table.schema_name) == (TABLE, "dbo")
    assert [(c.name, c.type_name) for c in table.columns] == [
        ("MATERIAL_ID", "string"),
        ("NDC", "string"),
    ]
