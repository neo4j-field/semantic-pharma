"""Behavior of scripts/record_azure_fixtures.py, the step L fixture recorder.

No test reaches a live service. The "live" side is a replay transport over
fixtures that hold real-looking values.
"""

from __future__ import annotations

import asyncio
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import httpx
import pytest
from azure.core.pipeline.transport import HttpRequest as LegacyRequest

from pharma_infra.core.context import Context
from pharma_infra.databricks.federation import DEFAULT_CONNECTOR
from pharma_load.azure_auth import AzureAuth
from pharma_load.fabric_api import FabricClient
from pharma_load.fabric_items import FabricItems

from ..azure_replay import (
    FIXTURES,
    Fixture,
    ReplayTransport,
    StaticCredential,
    load_fixture,
    unrecorded_graph_transport,
)

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "record_azure_fixtures.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("record_azure_fixtures", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


raf = _load_script()

REAL_SUB = "9b2c4e6f-1a3d-4c5e-8f70-2b4d6f8a0c1e"
REAL_WS = "5d7f9b1c-3e5a-4b7c-9d1e-3f5a7b9c1d3e"
REAL_USER = "7e9a1c3b-5d7f-4a1c-8e3b-5d7f9a1c3e5b"
REAL_TENANT = "2c4e6a8b-0d2f-4e6a-8c0e-2f4a6c8e0a2c"
REAL_LH = "4f6b8d0a-2c4e-4f6b-8d0a-2c4e6f8b0d2a"
API = "https://api.fabric.microsoft.com/v1"
ARM = "https://management.azure.com"
CAPACITIES = "Microsoft.Fabric/capacities"
GUEST_UPN = "dana.realname_realcorp.com#EXT#@realtenant.onmicrosoft.com"


def _fx(url: str, body: Any, headers: dict[str, str] | None = None) -> Fixture:  # noqa: ANN401
    return Fixture.model_validate(
        {
            "source": "docs",
            "request": {"method": "GET", "url": url},
            "response": {"status": 200, "headers": headers or {}, "body": body},
        }
    )


def _scrubber() -> Any:  # noqa: ANN401
    return raf.Scrubber(
        {
            REAL_SUB: raf.ARM_SUBSCRIPTION,
            REAL_WS: raf.FABRIC_WORKSPACE,
            "rg-real": "TestRG",
        }
    )


def _exchange(url: str, body: Any, headers: dict[str, str] | None = None) -> Any:  # noqa: ANN401
    return raf.Exchange("GET", url, 200, headers or {}, json.dumps(body).encode())


def _text(scrubbed: list[Any]) -> str:
    return "\n".join(json.dumps(f.model_dump(mode="json")) for f in scrubbed)


def test_the_scrubber_swaps_every_real_value_for_a_fixed_fake() -> None:
    scrubber = _scrubber()
    scrubber.alias(REAL_USER, raf.GRAPH_ME)
    me = {
        "id": REAL_USER,
        "displayName": "Dana Realname",
        "givenName": "Dana",
        "surname": "Realname",
        "mail": "dana.realname@realcorp.com",
        "userPrincipalName": "dana.realname@realcorp.com",
        "jobTitle": "Lead Scientist",
        "mobilePhone": "+1 555 0100",
    }
    org = {
        "value": [
            {
                "id": REAL_TENANT,
                "displayName": "Real Corp",
                "street": "1 Real Street",
                "verifiedDomains": [{"name": "realcorp.onmicrosoft.com"}],
            }
        ]
    }
    roles = {
        "value": [
            {
                "id": "0a1b2c3d-4e5f-4a6b-8c7d-9e0f1a2b3c4d",
                "principal": {
                    "displayName": "Dana Realname",
                    "type": "User",
                    "userDetails": {"userPrincipalName": "dana.realname@realcorp.com"},
                },
            }
        ]
    }
    secret = {"passwordCredentials": [{"hint": "Xy7", "secretText": "Xy7~real"}]}
    sub_url = (
        f"https://management.azure.com/subscriptions/{REAL_SUB}/resourceGroups/rg-real"
    )
    scrubbed = scrubber.scrub_all(
        [
            _exchange("https://graph.microsoft.com/v1.0/me", me),
            _exchange("https://graph.microsoft.com/v1.0/organization", org),
            _exchange(f"{API}/workspaces/{REAL_WS}/roleAssignments", roles),
            _exchange(
                sub_url, secret, {"WWW-Authenticate": "Bearer eyJhbGciOi.eyJzdWIi.sig"}
            ),
        ]
    )

    text = _text(scrubbed)
    for real in (REAL_SUB, REAL_WS, REAL_USER, REAL_TENANT, "rg-real", "Dana",
                 "Realname", "realcorp", "Real Corp", "Real Street", "Scientist",
                 "555", "Xy7", "eyJ"):  # fmt: skip
        assert real not in text
    assert scrubbed[0].response.body["id"] == raf.GRAPH_ME
    assert scrubbed[0].response.body["userPrincipalName"].endswith("@example.com")
    assert scrubbed[1].response.body["value"][0]["id"] == raf.GRAPH_TENANT
    assert scrubbed[2].request.url == (
        f"{API}/workspaces/{raf.FABRIC_WORKSPACE}/roleAssignments"
    )
    assert scrubbed[3].request.url.endswith(
        f"{raf.ARM_SUBSCRIPTION}/resourceGroups/TestRG"
    )
    assert scrubbed[3].response.headers == {}
    assert scrubbed[3].response.body["passwordCredentials"][0]["hint"] == "fak"
    assert all(f.source == "recorded" for f in scrubbed)


def test_the_same_real_value_gets_the_same_fake_in_every_file() -> None:
    other = "4f6a8c0e-2a4c-4e6a-8c0e-4a6c8e0a2c4e"
    scrubbed = _scrubber().scrub_all(
        [
            _exchange(f"{API}/x", {"id": other}),
            _exchange(f"{API}/y/{other}", {"ids": [other]}),
        ]
    )
    fake = scrubbed[0].response.body["id"]
    assert fake != other
    assert scrubbed[1].request.url == f"{API}/y/{fake}"
    assert scrubbed[1].response.body == {"ids": [fake]}


@pytest.mark.parametrize(
    "leak",
    [
        REAL_SUB,
        "rg-real",
        "someone@realcorp.com",
        "Bearer abc",
        "eyJhbGciOiJSUzI1NiJ9.eyJzdWIiOiIxIn0",
        "Dana%20Realname",
    ],
)
def test_the_final_check_refuses_a_real_value(leak: str) -> None:
    scrubber = _scrubber()
    scrubber.alias("Dana Realname", "Test User 1")
    with pytest.raises(raf.ScrubError) as caught:
        scrubber.check("name.json", json.dumps({"note": f"x {leak} y"}))
    assert leak not in str(caught.value)


def test_a_recording_that_keeps_a_real_value_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A scrub bug: the rewrite passes values through. The check still refuses.
    monkeypatch.setattr(raf.Scrubber, "_text", lambda self, text: text)
    exchanges = [_exchange(f"{API}/workspaces", {"value": []}),
                 _exchange(f"{API}/workspaces/{REAL_WS}", {"id": REAL_WS})]  # fmt: skip
    recorded = [raf.Recorded("fabric", "a", exchanges[:1]),
                raf.Recorded("fabric", "b", exchanges[1:])]  # fmt: skip
    with pytest.raises(raf.ScrubError):
        raf.write_all(tmp_path, recorded, _scrubber())
    assert list(tmp_path.rglob("*")) == []


def test_a_body_that_is_not_json_writes_nothing(tmp_path: Path) -> None:
    good = _exchange(f"{API}/workspaces", {"value": []})
    bad = raf.Exchange("GET", f"{API}/capacities", 200, {}, b"<html>sign in</html>")
    recorded = [raf.Recorded("fabric", "a", [good]), raf.Recorded("fabric", "b", [bad])]
    with pytest.raises(raf.ScrubError):
        raf.write_all(tmp_path, recorded, _scrubber())
    assert list(tmp_path.rglob("*")) == []


def test_the_azure_transport_refuses_a_write_before_sending() -> None:
    inner = ReplayTransport([])
    recorder = raf.RecordingTransport(inner, lambda line: None)
    with pytest.raises(raf.WriteRefusedError):
        recorder.send(LegacyRequest("POST", f"{API}/workspaces"))
    assert inner.received == []
    assert recorder.exchanges == []


def test_the_graph_transport_records_reads_and_refuses_writes() -> None:
    def served(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"id": REAL_USER}, headers={"x-other": "1"})

    lines: list[str] = []
    recorder = raf.RecordingGraphTransport(
        lambda: httpx.MockTransport(served), lines.append
    )

    async def calls() -> httpx.Response:
        async with httpx.AsyncClient(transport=recorder) as client:
            response = await client.get("https://graph.microsoft.com/v1.0/me")
            with pytest.raises(raf.WriteRefusedError):
                await client.post("https://graph.microsoft.com/v1.0/groups", json={})
        return response

    response = asyncio.run(calls())
    assert response.json() == {"id": REAL_USER}
    [exchange] = recorder.exchanges
    assert (exchange.method, exchange.status) == ("GET", 200)
    assert exchange.headers == {"content-type": "application/json"}
    assert lines == ["1 GET graph.microsoft.com 200"]


def test_a_recorded_group_replays_through_the_replay_transport(tmp_path: Path) -> None:
    live_ws = {"id": REAL_WS, "displayName": "real-ws", "type": "Workspace",
               "capacityId": "6b8d0f2a-4c6e-4a8b-9d0f-6c8e0a2c4e6a"}  # fmt: skip
    page2 = f"{API}/workspaces?continuationToken=tok"
    live = ReplayTransport(
        [
            _fx(
                f"{API}/workspaces",
                {"value": [], "continuationUri": page2, "continuationToken": "tok"},
            ),
            _fx(page2, {"value": [live_ws]}),
            _fx(f"{API}/workspaces/{REAL_WS}", live_ws),
        ]
    )
    lines: list[str] = []
    recorder = raf.RecordingTransport(live, lines.append)
    items = FabricItems(FabricClient(AzureAuth(StaticCredential(), recorder)))
    reads = raf.Reads("fabric", recorder)
    reads("workspaces_list", items.list_workspaces)
    reads("workspace_get", lambda: items.get_workspace(REAL_WS))
    raf.write_all(tmp_path, reads.recorded, _scrubber())
    live.assert_all_used()
    assert len(lines) == 3

    names = sorted(p.name for p in (tmp_path / "fabric").iterdir())
    assert names == [
        "workspace_get.json",
        "workspaces_list.json",
        "workspaces_list_page2.json",
    ]
    replayed = [
        load_fixture("fabric", name.removesuffix(".json"), root=tmp_path)
        for name in names
    ]
    replay = ReplayTransport(replayed)
    again = FabricItems(FabricClient(AzureAuth(StaticCredential(), replay)))
    [listed] = again.list_workspaces()
    got = again.get_workspace(raf.FABRIC_WORKSPACE)
    replay.assert_all_used()
    assert listed == got
    assert listed.id == raf.FABRIC_WORKSPACE
    assert listed.capacity_id not in (None, live_ws["capacityId"])


def test_a_guest_upn_keeps_no_real_domain() -> None:
    # fab1's probe: a guest's UPN carries the home domain before #EXT#.
    me = {
        "@odata.type": "#microsoft.graph.user",
        "id": REAL_USER,
        "displayName": "Dana Realname",
        "mail": "dana.realname@realcorp.com",
        "userPrincipalName": GUEST_UPN,
    }
    org = {
        "value": [
            {
                "id": REAL_TENANT,
                "displayName": "Real Tenant",
                "verifiedDomains": [{"name": "realtenant.onmicrosoft.com"}],
            }
        ]
    }
    scrubber = raf.Scrubber({})
    scrubbed = scrubber.scrub_all(
        [
            _exchange("https://graph.microsoft.com/v1.0/me", me),
            _exchange("https://graph.microsoft.com/v1.0/organization", org),
        ]
    )
    text = _text(scrubbed)
    for real in ("realcorp", "realtenant", "#EXT#", "Dana", "Real Tenant"):
        assert real not in text
    body = scrubbed[0].response.body
    assert body["mail"] == body["userPrincipalName"]
    assert body["mail"].endswith("@example.com")
    scrubber.check("me.json", text)


def test_a_guest_upn_outside_a_person_is_swapped() -> None:
    admins = {"members": ["dana_realcorp.com#EXT#@realtenant.onmicrosoft.com"]}
    [scrubbed] = _scrubber().scrub_all([_exchange(f"{API}/x", admins)])
    [member] = scrubbed.response.body["members"]
    assert member.endswith("@example.com")
    assert "realcorp" not in member


def test_the_final_check_refuses_a_guest_marker() -> None:
    with pytest.raises(raf.ScrubError):
        _scrubber().check("me.json", json.dumps({"upn": "x#EXT#y"}))


def test_a_read_with_a_failed_exchange_raises() -> None:
    recorder = raf.RecordingTransport(ReplayTransport([]), lambda line: None)
    reads = raf.Reads("onelake_table", recorder)

    def missing() -> None:
        recorder.exchanges.append(raf.Exchange("GET", f"{API}/t", 404, {}, b"{}"))

    with pytest.raises(raf.RecorderError) as caught:
        reads("get_table", missing)
    assert "onelake_table/get_table" in str(caught.value)
    assert "404" in str(caught.value)
    assert reads.recorded == []


def test_objects_the_repo_does_not_own_lose_their_names() -> None:
    other_ws = "6c8e0a2c-4e6a-4c8e-8a2c-6e8a0c2e4a6c"
    other_group = "8a0c2e4a-6c8e-4a0c-8e4a-8c0e2a4c6e8a"
    workspaces = {
        "value": [
            {"id": REAL_WS, "displayName": "our-ws", "description": "ours"},
            {"id": other_ws, "displayName": "Their WS", "type": "Workspace",
             "description": "secret project"},
        ]
    }  # fmt: skip
    roles = {
        "value": [
            {"principal": {"id": other_group, "displayName": "Their Group",
                           "type": "Group"}}
        ]
    }  # fmt: skip
    scrubbed = _scrubber().scrub_all(
        [_exchange(f"{API}/workspaces", workspaces), _exchange(f"{API}/r", roles)]
    )
    text = _text(scrubbed)
    for real in ("Their WS", "secret project", "Their Group"):
        assert real not in text
    ours, theirs = scrubbed[0].response.body["value"]
    assert (ours["displayName"], ours["description"]) == ("our-ws", "ours")
    assert theirs["displayName"].startswith("Other Workspace ")
    principal = scrubbed[1].response.body["value"][0]["principal"]
    assert principal["displayName"].startswith("Other Group ")


def test_numbered_fakes_never_repeat_across_groups() -> None:
    counters = raf.Counters()
    first = raf.Scrubber({}, counters).scrub_all(
        [_exchange(f"{API}/a", {"id": REAL_USER})]
    )
    second = raf.Scrubber({}, counters).scrub_all(
        [_exchange(f"{API}/b", {"id": REAL_TENANT})]
    )
    assert first[0].response.body["id"] != second[0].response.body["id"]


def test_an_other_name_that_equals_a_field_value_leaves_the_field_alone() -> None:
    # A group named "Admin" must not rewrite the assignment's role, "Admin".
    group = "9c1e3a5c-7e9a-4c1e-8a5c-9e1a3c5e7a9c"
    roles = {
        "value": [
            {"role": "Admin", "principal": {"id": group, "displayName": "Admin",
                                            "type": "Group"}}
        ]
    }  # fmt: skip
    [scrubbed] = _scrubber().scrub_all([_exchange(f"{API}/r", roles)])
    [assignment] = scrubbed.response.body["value"]
    assert assignment["role"] == "Admin"
    assert assignment["principal"]["displayName"].startswith("Other Group ")


def test_a_one_word_name_gets_a_plain_fake() -> None:
    me = {
        "@odata.type": "#microsoft.graph.user",
        "id": REAL_USER,
        "displayName": "Dana",
    }
    org = {
        "value": [{"id": REAL_TENANT, "displayName": "Contoso", "verifiedDomains": []}]
    }
    other = {"id": "3e5a7c9e-1c3e-4a5c-8e1c-3a5c7e9a1c3e", "displayName": "Sales",
             "type": "Workspace"}  # fmt: skip
    scrubbed = _scrubber().scrub_all(
        [
            _exchange("https://graph.microsoft.com/v1.0/me", me),
            _exchange("https://graph.microsoft.com/v1.0/organization", org),
            _exchange(f"{API}/workspaces/x", other),
        ]
    )
    assert scrubbed[0].response.body["displayName"] == "Test User 1"
    assert scrubbed[1].response.body["value"][0]["displayName"] == "Example Org"
    assert scrubbed[2].response.body["displayName"].startswith("Other Workspace ")
    assert "%20" not in _text(scrubbed)


_SP_OWNER = {
    "value": [
        {
            "@odata.type": "#microsoft.graph.servicePrincipal",
            "id": "5a7c9e1a-3c5e-4a7c-8e1a-5c7e9a1c3e5a",
            "displayName": "Realcorp Deploy Bot",
            "appDisplayName": "realcorp deploy bot",
            "alternativeNames": ["Realcorp Deploy Bot", "isExplicit=False"],
        }
    ]
}


def test_an_other_object_loses_every_copy_of_its_name() -> None:
    # fab1's probe: an SP owner repeats its name in appDisplayName.
    [scrubbed] = _scrubber().scrub_all([_exchange(f"{API}/owners", _SP_OWNER)])
    [owner] = scrubbed.response.body["value"]
    fake = owner["displayName"]
    assert fake.startswith("Other ServicePrincipal ")
    assert owner["appDisplayName"] == fake
    assert owner["alternativeNames"] == [fake, "isExplicit=False"]
    assert "realcorp" not in _text([scrubbed]).lower()


def test_an_other_object_that_keeps_its_name_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # A rename bug: the swap passes values through. The self-check refuses.
    monkeypatch.setattr(raf, "_swap_name", lambda value, real, fake: value)
    with pytest.raises(raf.ScrubError) as caught:
        _scrubber().scrub_all([_exchange(f"{API}/owners", _SP_OWNER)])
    assert "realcorp" not in str(caught.value).lower()


def _arm_id(sub: str, group: str, kind: str, name: str) -> str:
    return f"/subscriptions/{sub}/resourceGroups/{group}/providers/{kind}/{name}"


def test_another_capacitys_arm_id_keeps_no_real_segment() -> None:
    # sem1's live run: a capacity not ours kept its group and name in its ARM id.
    ours, theirs = REAL_WS.replace("5d", "6d"), REAL_USER.replace("7e", "8e")
    their_sub = REAL_TENANT.replace("2c", "3c")
    capacities = {
        "value": [
            {"id": ours, "displayName": "realcap", "azureResourceId": _arm_id(
                REAL_SUB, "rg-real", CAPACITIES, "realcap")},
            {"id": theirs, "displayName": "theircap", "azureResourceId": _arm_id(
                their_sub, "rg-theirs", CAPACITIES, "theircap")},
        ]
    }  # fmt: skip
    their_group = f"{ARM}/subscriptions/{their_sub}/resourcegroups/rg-theirs"
    scrubber = _scrubber()
    scrubber.alias("realcap", "pharmacap")
    scrubber.alias(ours, raf.FABRIC_CAPACITY)
    scrubbed = scrubber.scrub_all(
        [
            _exchange(f"{API}/capacities", capacities),
            _exchange(their_group, {"location": "westus"}),
        ]
    )
    text = _text(scrubbed)
    for real in ("rg-theirs", "theircap", "realcap", "rg-real", their_sub):
        assert real not in text
    mine, other = scrubbed[0].response.body["value"]
    assert mine["azureResourceId"] == _arm_id(
        raf.ARM_SUBSCRIPTION, "TestRG", CAPACITIES, "pharmacap"
    )
    *_, sub, _, group, _, _, _, name = other["azureResourceId"].split("/")
    assert sub.startswith(raf._NUMBERED_PREFIX)
    assert group.startswith("OtherRG")
    assert name.startswith("othercap")
    assert scrubbed[1].request.url.endswith(f"/resourcegroups/{group}")
    for path, scrubbed_text in zip(
        ("a.json", "b.json"), text.splitlines(), strict=True
    ):
        scrubber.check(path, scrubbed_text)


def test_a_learned_arm_name_is_swapped_in_arm_ids_and_in_equal_values() -> None:
    theirs = _arm_id(raf.ARM_SUBSCRIPTION, "rg-theirs", CAPACITIES, "theircap")
    body = {"id": theirs, "name": "theircap", "resourceGroup": "RG-THEIRS",
            "tags": {"team": "ops"}}  # fmt: skip
    scrubber = _scrubber()
    [scrubbed] = scrubber.scrub_all([_exchange(f"{ARM}{theirs}", body)])
    got = scrubbed.response.body
    *_, group, _, _, _, name = got["id"].split("/")
    assert group.startswith("OtherRG")
    assert name.startswith("othercap")
    assert (got["name"], got["resourceGroup"]) == (name, group)
    assert scrubbed.request.url == f"{ARM}{got['id']}"
    assert got["tags"] == {"team": "ops"}
    text = _text([scrubbed])
    assert "theirs" not in text.lower()
    assert "theircap" not in text
    scrubber.check("arm.json", text)


def test_a_learned_arm_name_elsewhere_is_left_for_the_check_to_refuse() -> None:
    # fab1's narrow substitution: a group named like a word must not rewrite
    # that word in free text, where a silent swap would break the fixture.
    theirs = _arm_id(raf.ARM_SUBSCRIPTION, "shared", CAPACITIES, "theircap")
    note = "Moved to the shared pool."
    scrubber = _scrubber()
    [scrubbed] = scrubber.scrub_all(
        [_exchange(f"{ARM}/capacities", {"id": theirs, "note": note})]
    )
    assert scrubbed.response.body["note"] == note
    assert "/resourceGroups/OtherRG" in scrubbed.response.body["id"]
    with pytest.raises(raf.ScrubError, match="a known real value is left") as caught:
        scrubber.check("arm.json", _text([scrubbed]))
    assert "shared" not in str(caught.value)


def test_an_arm_name_learned_after_a_check_is_still_checked() -> None:
    scrubber = _scrubber()
    scrubber.check("first.json", json.dumps({"note": "Moved to the shared pool."}))
    theirs = _arm_id(raf.ARM_SUBSCRIPTION, "shared", CAPACITIES, "theircap")
    scrubber.scrub_all([_exchange(f"{ARM}/capacities", {"id": theirs})])
    with pytest.raises(raf.ScrubError, match="a known real value is left"):
        scrubber.check("second.json", json.dumps({"note": "Moved to the shared pool."}))


@pytest.mark.parametrize(
    "arm_id",
    [
        _arm_id(raf.ARM_SUBSCRIPTION, "rg-left", CAPACITIES, "pharmacap"),
        _arm_id(raf.ARM_SUBSCRIPTION, "TestRG", CAPACITIES, "capleft"),
    ],
)
def test_the_final_check_refuses_an_unlearned_arm_name(arm_id: str) -> None:
    scrubber = raf.Scrubber({"rg-real": "TestRG", "realcap": "pharmacap"})
    with pytest.raises(raf.ScrubError) as caught:
        scrubber.check("arm.json", json.dumps({"azureResourceId": arm_id}))
    message = str(caught.value)
    assert "rg-left" not in message
    assert "capleft" not in message


def test_a_blank_connector_name_reads_the_pharma_infra_default() -> None:
    sub = raf.ARM_SUBSCRIPTION
    connector = DEFAULT_CONNECTOR
    ctx = Context.create(
        dry_run=False,
        assume_yes=False,
        environ={"AZURE_SUBSCRIPTION_ID": sub, "AZURE_RESOURCE_GROUP": "TestRG",
                 "FABRIC_CAPACITY_NAME": "pharmacap",
                 "AZURE_ACCESS_CONNECTOR_NAME": ""},
    )  # fmt: skip
    path = _arm_id(sub, "TestRG", "Microsoft.Databricks/accessConnectors", connector)
    live_side = ReplayTransport(
        [
            load_fixture("arm", "capacity_get"),
            _fx(f"{ARM}{path}",
                {"id": path, "name": connector, "location": "westus",
                 "type": "Microsoft.Databricks/accessConnectors", "properties": {}}),
        ]
    )  # fmt: skip
    recorder = raf.RecordingTransport(live_side, lambda line: None)
    graph = raf.RecordingGraphTransport(unrecorded_graph_transport, lambda line: None)
    auth = AzureAuth(StaticCredential(), recorder)
    raf.apply_defaults(ctx)
    recorded = raf._arm(raf.Live(ctx, auth, recorder, graph), _scrubber())
    live_side.assert_all_used()
    assert [r.name for r in recorded] == ["capacity_get", "access_connector_get"]
    assert raf._settings_aliases(ctx, "arm")[connector] == "pharma-connector"


def test_main_fills_the_connector_default_before_any_group(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = Context.create(
        dry_run=False,
        assume_yes=False,
        environ={"AZURE_SUBSCRIPTION_ID": REAL_SUB, "AZURE_RESOURCE_GROUP": "rg-real",
                 "FABRIC_WORKSPACE_ID": REAL_WS, "FABRIC_LAKEHOUSE_ID": REAL_USER,
                 "AZURE_ACCESS_CONNECTOR_NAME": ""},
    )  # fmt: skip
    seen: list[tuple[str, str]] = []

    def group(live: Any, scrubber: Any) -> list[Any]:  # noqa: ANN401
        connector = live.ctx.get("AZURE_ACCESS_CONNECTOR_NAME")
        seen.append((connector, scrubber._text(f"/accessConnectors/{connector}")))
        return []

    monkeypatch.setattr(raf, "Context", SimpleNamespace(create=lambda **_: ctx))
    monkeypatch.setitem(raf.GROUPS, "arm", group)
    assert raf.main(["--only", "arm", "--out", str(tmp_path)]) == 0
    assert seen == [(DEFAULT_CONNECTOR, "/accessConnectors/pharma-connector")]


def test_a_lakehouse_with_no_sql_endpoint_records_and_passes_the_check(
    tmp_path: Path,
) -> None:
    ctx = Context.create(
        dry_run=False,
        assume_yes=False,
        environ={"FABRIC_WORKSPACE_ID": REAL_WS, "FABRIC_LAKEHOUSE_ID": REAL_LH},
    )
    tables = f"https://onelake.dfs.fabric.microsoft.com/{REAL_WS}/{REAL_LH}/Tables"
    properties = {"oneLakeTablesPath": tables, "defaultSchema": "dbo"}
    ours = {
        "id": REAL_LH,
        "type": "Lakehouse",
        "displayName": "SUPPLY_DEMO",
        "description": "",
        "workspaceId": REAL_WS,
        "properties": properties,
    }
    live_side = ReplayTransport(
        [_fx(f"{API}/workspaces/{REAL_WS}/lakehouses", {"value": [ours]})]
    )
    recorder = raf.RecordingTransport(live_side, lambda line: None)
    graph = raf.RecordingGraphTransport(unrecorded_graph_transport, lambda line: None)
    live = raf.Live(ctx, AzureAuth(StaticCredential(), recorder), recorder, graph)
    scrubber = raf.Scrubber(raf._settings_aliases(ctx, "lakehouses"))
    raf.write_all(tmp_path, raf._lakehouses(live, scrubber), scrubber)
    live_side.assert_all_used()

    text = (tmp_path / "fabric" / "lakehouses_list.json").read_text()
    assert REAL_WS not in text
    assert REAL_LH not in text
    replay = ReplayTransport([load_fixture("fabric", "lakehouses_list", root=tmp_path)])
    items = FabricItems(FabricClient(AzureAuth(StaticCredential(), replay)))
    [lakehouse] = items.list_lakehouses(raf.FABRIC_WORKSPACE)
    replay.assert_all_used()
    assert (lakehouse.id, lakehouse.display_name) == (
        raf.FABRIC_LAKEHOUSE,
        "SUPPLY_DEMO",
    )
    assert lakehouse.properties.sql_endpoint_properties is None


# Fakes a recorder run numbers as it goes, which a fresh Scrubber never learned.
_RUN_FAKES = re.compile(
    rf"{raf._NUMBERED_PREFIX}\d{{12}}|\b(?:OtherRG|othercap|otherres)\d+\b"
)
_RECORDED_COUNT = 11


def _check_recorded(root: Path) -> int:
    """Run the final check over every *_recorded.json under ``root``."""
    texts = {p: p.read_text() for p in sorted(root.glob("*/*_recorded.json"))}
    # The recorder's fixed fakes, such as TestRG, and the run's numbered ones.
    # Each setting reads as its own name, so no two settings share a key. The
    # Scrubber already knows every fixed fake GUID, so one group is enough.
    names = SimpleNamespace(get=lambda name: name)
    fakes = set(raf._settings_aliases(names, "arm").values())
    fakes |= {f for text in texts.values() for f in _RUN_FAKES.findall(text)}
    scrubber = raf.Scrubber({})
    for fake in fakes:
        scrubber.alias(fake, fake)  # registers the fake and swaps nothing
    for path, text in texts.items():
        scrubber.check(f"{path.parent.name}/{path.name}", text)
    return len(texts)


def test_every_committed_recorded_fixture_passes_the_final_check() -> None:
    # fab1's guard: a hand edit cannot bring a real value back in unnoticed.
    assert _check_recorded(FIXTURES) == _RECORDED_COUNT


@pytest.mark.parametrize(
    ("planted", "reason"),
    [
        (REAL_SUB, "a real GUID is left"),
        ("dana@realcorp.com", "a real email is left"),
        (_arm_id(raf.ARM_SUBSCRIPTION, "rg-prod", CAPACITIES, "pharmacap"),
         "an ARM group or resource name is left"),
        (f"Bearer {'eyJ'}abc.def.ghi", "a bearer token is left"),
    ],
)  # fmt: skip
def test_the_recorded_fixture_check_catches_a_planted_value(
    tmp_path: Path, planted: str, reason: str
) -> None:
    for path in FIXTURES.glob("*/*_recorded.json"):
        (tmp_path / path.parent.name).mkdir(exist_ok=True)
        shutil.copy(path, tmp_path / path.parent.name / path.name)
    target = tmp_path / "fabric" / "workspace_get_recorded.json"
    data = json.loads(target.read_text())
    data["response"]["body"]["description"] = planted
    target.write_text(json.dumps(data, indent=2))
    with pytest.raises(raf.ScrubError, match=reason) as caught:
        _check_recorded(tmp_path)
    assert str(caught.value).startswith("fabric/workspace_get_recorded.json: ")
