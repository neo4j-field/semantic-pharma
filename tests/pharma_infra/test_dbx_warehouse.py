"""``pharma-infra databricks warehouse`` with a fake SDK warehouses API."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound
from databricks.sdk.service.sql import (
    CreateWarehouseRequestWarehouseType,
    EndpointInfo,
    EndpointTagPair,
    EndpointTags,
    GetWarehouseResponse,
    State,
)

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.databricks import warehouse
from pharma_settings import read_env_file, update_env

TAGGED = EndpointTags(
    custom_tags=[EndpointTagPair(key="project", value="semantic-pharma")]
)
OTHER_TAG = EndpointTags(custom_tags=[EndpointTagPair(key="project", value="other")])


@dataclass
class FakeWarehouses:
    items: dict[str, GetWarehouseResponse] = field(default_factory=dict)
    created: list[dict[str, Any]] = field(default_factory=list)
    stopped: list[str] = field(default_factory=list)
    deleted: list[str] = field(default_factory=list)

    def add(
        self,
        wh_id: str,
        name: str,
        tags: EndpointTags | None = TAGGED,
        state: State | None = State.RUNNING,
    ) -> None:
        self.items[wh_id] = GetWarehouseResponse(
            id=wh_id, name=name, tags=tags, state=state
        )

    def list(self) -> list[EndpointInfo]:
        return [EndpointInfo(id=w.id, name=w.name) for w in self.items.values()]

    def get(self, wh_id: str) -> GetWarehouseResponse:
        if wh_id not in self.items:
            raise NotFound(f"warehouse {wh_id} not found")
        return self.items[wh_id]

    def create(self, **kwargs: Any) -> Any:
        self.created.append(kwargs)
        self.add("wh-new", kwargs["name"], kwargs["tags"])
        return SimpleNamespace(response=SimpleNamespace(id="wh-new"))

    def stop(self, wh_id: str) -> None:
        self.stopped.append(wh_id)

    def delete(self, wh_id: str) -> None:
        self.deleted.append(wh_id)


@pytest.fixture
def api() -> FakeWarehouses:
    return FakeWarehouses()


@pytest.fixture
def ws(api: FakeWarehouses) -> Any:
    config = SimpleNamespace(host="https://adb-1.azuredatabricks.net")
    return SimpleNamespace(warehouses=api, config=config)


def test_create_makes_a_tagged_serverless_warehouse(
    make_ctx, api, ws, tmp_path
) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx(workspace=ws)
    assert warehouse.run(ctx, "create") == 0
    [kwargs] = api.created
    assert kwargs["name"] == "pharma-serverless"
    assert kwargs["cluster_size"] == "2X-Small"
    assert kwargs["auto_stop_mins"] == 5
    assert kwargs["enable_serverless_compute"] is True
    assert kwargs["warehouse_type"] == CreateWarehouseRequestWarehouseType.PRO
    assert (kwargs["min_num_clusters"], kwargs["max_num_clusters"]) == (1, 1)
    assert kwargs["tags"] == TAGGED
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-new"


def test_create_uses_the_settings(make_ctx, api, ws) -> None:  # type: ignore[no-untyped-def]
    env = {
        "DATABRICKS_WAREHOUSE_NAME": "wh-x",
        "DATABRICKS_WAREHOUSE_SIZE": "Small",
        "DATABRICKS_WAREHOUSE_AUTO_STOP_MINS": "10",
    }
    warehouse.run(make_ctx(env, workspace=ws), "create")
    kwargs = api.created[0]
    assert (kwargs["name"], kwargs["cluster_size"], kwargs["auto_stop_mins"]) == (
        "wh-x",
        "Small",
        10,
    )


def test_create_checks_the_auto_stop_minutes(make_ctx, ws) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_AUTO_STOP_MINS": "five"}, workspace=ws)
    with pytest.raises(InfraError, match="whole number"):
        warehouse.run(ctx, "create")


def test_create_reuses_the_tagged_warehouse_with_the_same_name(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path, capsys
) -> None:
    api.add("wh-old", "pharma-serverless")
    warehouse.run(make_ctx(workspace=ws), "create")
    assert api.created == []
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-old"
    assert "already exists with id wh-old" in capsys.readouterr().err


@pytest.mark.parametrize("state", [State.DELETED, State.DELETING])
def test_create_replaces_a_deleted_warehouse_with_the_same_name(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path, capsys, state
) -> None:
    api.add("wh-old", "pharma-serverless", state=state)
    warehouse.run(make_ctx(workspace=ws), "create")
    assert len(api.created) == 1
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-new"
    err = capsys.readouterr().err
    assert f"Warehouse pharma-serverless (wh-old) is {state.value}." in err
    assert "Reusing it" not in err


@pytest.mark.parametrize("tags", [None, OTHER_TAG])
def test_create_refuses_a_same_name_warehouse_without_the_tag(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path, tags
) -> None:
    api.add("wh-old", "pharma-serverless", tags=tags)
    with pytest.raises(InfraError, match="set DATABRICKS_WAREHOUSE_ID=wh-old"):
        warehouse.run(make_ctx(workspace=ws), "create")
    assert api.created == []
    assert not (tmp_path / ".env").exists()


def test_create_with_an_id_reports_that_warehouse(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path, capsys
) -> None:
    api.add("wh-1", "my-warehouse", tags=None)
    api.add("wh-2", "pharma-serverless")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, workspace=ws)
    assert warehouse.run(ctx, "create") == 0
    assert api.created == []
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    assert "warehouse my-warehouse (wh-1) exists. Creating nothing." in err
    assert "no tag project=semantic-pharma" in err


def test_create_with_an_unknown_id_in_env_file_stops(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path
) -> None:
    api.add("wh-2", "pharma-serverless")
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-gone"}, tmp_path / ".env")
    with pytest.raises(
        InfraError, match=r"Empty DATABRICKS_WAREHOUSE_ID in .* or fix it"
    ):
        warehouse.run(make_ctx(workspace=ws), "create")
    assert api.created == []


def test_create_with_an_unknown_id_in_the_shell_stops(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path
) -> None:
    # The shell value wins over the file value, so emptying .env would not help.
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-2"}, tmp_path / ".env")
    api.add("wh-2", "pharma-serverless")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-gone"}, workspace=ws)
    with pytest.raises(InfraError) as raised:
        warehouse.run(ctx, "create")
    message = str(raised.value)
    assert "DATABRICKS_WAREHOUSE_ID=wh-gone is set in your shell." in message
    assert "Unset it or fix it." in message
    assert "Empty DATABRICKS_WAREHOUSE_ID" not in message
    assert api.created == []


@pytest.mark.parametrize("state", [State.DELETED, State.DELETING])
def test_create_with_the_id_of_a_deleted_warehouse_stops(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path, capsys, state
) -> None:
    api.add("wh-1", "pharma-serverless", state=state)
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, tmp_path / ".env")
    with pytest.raises(InfraError, match=f"that warehouse is {state.value}"):
        warehouse.run(make_ctx(workspace=ws), "create")
    assert api.created == []
    assert "Creating nothing" not in capsys.readouterr().err


def test_create_stops_when_the_user_says_no(make_ctx, api, ws, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        warehouse.run(make_ctx(workspace=ws, assume_yes=False), "create")
    assert api.created == []
    assert "about $3 per hour" in asker.prompts[0]


def test_show_prints_the_warehouse(make_ctx, api, ws, capsys) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "pharma-serverless")
    warehouse.run(make_ctx(workspace=ws), "show")
    assert json.loads(capsys.readouterr().out)["id"] == "wh-1"


def test_show_and_stop_need_the_warehouse(make_ctx, ws) -> None:  # type: ignore[no-untyped-def]
    for action in ("show", "stop"):
        with pytest.raises(InfraError, match="No warehouse called pharma-serverless"):
            warehouse.run(make_ctx(workspace=ws), action)


def test_stop(make_ctx, api, ws) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "pharma-serverless")
    warehouse.run(make_ctx(workspace=ws), "stop")
    assert api.stopped == ["wh-1"]


def test_show_and_stop_use_the_id_over_the_name(make_ctx, api, ws, capsys) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "pharma-serverless")
    api.add("wh-2", "my-warehouse")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-2"}, workspace=ws)
    warehouse.run(ctx, "show")
    assert json.loads(capsys.readouterr().out)["id"] == "wh-2"
    warehouse.run(ctx, "stop")
    assert api.stopped == ["wh-2"]


@pytest.mark.parametrize("action", ["create", "stop", "delete"])
def test_explicit_warehouse_name_rejects_a_stale_id(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, action
) -> None:
    api.add("wh-main", "pharma-serverless")
    ctx = make_ctx(
        {"DATABRICKS_WAREHOUSE_ID": "wh-main", "DATABRICKS_WAREHOUSE_NAME": "pilot"},
        workspace=ws,
    )

    with pytest.raises(InfraError, match=r"DATABRICKS_WAREHOUSE_NAME.*pilot"):
        warehouse.run(ctx, action)

    assert api.created == api.stopped == api.deleted == []


@pytest.mark.parametrize("state", [State.RUNNING, State.DELETED, State.DELETING])
def test_show_and_stop_print_the_state(make_ctx, api, ws, capsys, state) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "pharma-serverless", state=state)
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, workspace=ws)
    warehouse.run(ctx, "show")
    captured = capsys.readouterr()
    assert json.loads(captured.out)["state"] == state.value
    assert f"Warehouse wh-1 state: {state.value}" in captured.err
    warehouse.run(ctx, "stop")
    assert f"Warehouse wh-1 state: {state.value}" in capsys.readouterr().err


def test_delete_removes_the_tagged_warehouse(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, asker, tmp_path
) -> None:
    api.add("wh-1", "any-name")
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, tmp_path / ".env")
    ctx = make_ctx(workspace=ws, assume_yes=False)
    warehouse.run(ctx, "delete")
    assert api.deleted == ["wh-1"]
    assert asker.prompts == [
        "Delete SQL warehouse any-name (wh-1)? Type yes to continue: "
    ]
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == ""


@pytest.mark.parametrize("tags", [None, OTHER_TAG])
def test_delete_refuses_a_warehouse_without_the_tag(make_ctx, api, ws, tags) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "pharma-serverless", tags=tags)
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, workspace=ws)
    with pytest.raises(InfraError, match="has no tag project=semantic-pharma"):
        warehouse.run(ctx, "delete")
    assert api.deleted == []


@pytest.mark.parametrize("dry_run", [False, True])
def test_delete_never_touches_the_shared_warehouse(make_ctx, dry_run) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "1ad956697a680c71"}, dry_run=dry_run)
    with pytest.raises(InfraError, match=r"shared warehouse\. It is never deleted"):
        warehouse.run(ctx, "delete")


@pytest.mark.parametrize("dry_run", [False, True])
def test_stop_never_touches_the_shared_warehouse(make_ctx, api, ws, dry_run) -> None:  # type: ignore[no-untyped-def]
    api.add("1ad956697a680c71", "shared", tags=None)
    ctx = make_ctx(
        {"DATABRICKS_WAREHOUSE_ID": "1ad956697a680c71"}, dry_run=dry_run, workspace=ws
    )
    with pytest.raises(InfraError, match=r"shared warehouse\. It is never stopped"):
        warehouse.run(ctx, "stop")
    assert api.stopped == []


def test_stop_refuses_the_shared_warehouse_found_by_name(make_ctx, api, ws) -> None:  # type: ignore[no-untyped-def]
    api.add("1ad956697a680c71", "pharma-serverless")
    with pytest.raises(InfraError, match="never stopped"):
        warehouse.run(make_ctx(workspace=ws), "stop")
    assert api.stopped == []


def test_show_works_on_the_shared_warehouse(make_ctx, api, ws, capsys) -> None:  # type: ignore[no-untyped-def]
    api.add("1ad956697a680c71", "shared", tags=None)
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "1ad956697a680c71"}, workspace=ws)
    assert warehouse.run(ctx, "show") == 0
    assert json.loads(capsys.readouterr().out)["id"] == "1ad956697a680c71"


@pytest.mark.parametrize(
    ("env", "host"),
    [
        ({}, "https://adb-1.azuredatabricks.net"),
        ({"DATABRICKS_HOST": "https://adb-2.example"}, "https://adb-2.example"),
    ],
)
def test_delete_keeps_the_id_of_a_warehouse_not_found(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, capsys, tmp_path, env, host
) -> None:
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-gone"}, tmp_path / ".env")
    assert warehouse.run(make_ctx(env, workspace=ws), "delete") == 0
    assert api.deleted == []
    [warn] = [line for line in capsys.readouterr().err.splitlines() if "WARN" in line]
    assert warn == (
        f"WARN: Warehouse wh-gone was not found on {host}. Keeping "
        "DATABRICKS_WAREHOUSE_ID. Empty it by hand once you confirm it is gone."
    )
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-gone"


@pytest.mark.parametrize("state", [State.DELETED, State.DELETING])
def test_delete_treats_a_deleted_warehouse_as_gone(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, capsys, tmp_path, state
) -> None:
    api.add("wh-1", "pharma-serverless", state=state)
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, tmp_path / ".env")
    assert warehouse.run(make_ctx(workspace=ws), "delete") == 0
    assert api.deleted == []
    assert f"Warehouse wh-1 is {state.value}." in capsys.readouterr().err
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == ""


@pytest.mark.parametrize("gone", [False, True])
def test_delete_keeps_a_different_id_in_env_file(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, capsys, tmp_path, gone
) -> None:
    # The shell names wh-shell. .env still tracks wh-file, which was not deleted.
    api.add("wh-shell", "pharma-serverless", state=State.DELETED if gone else None)
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-file"}, tmp_path / ".env")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-shell"}, workspace=ws)
    assert warehouse.run(ctx, "delete") == 0
    assert api.deleted == ([] if gone else ["wh-shell"])
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-file"
    err = capsys.readouterr().err
    warns = [line for line in err.splitlines() if "WARN" in line]
    assert warns == [
        f"WARN: DATABRICKS_WAREHOUSE_ID in {tmp_path / '.env'} holds a different "
        "warehouse id. Keeping it.",
        "WARN: DATABRICKS_WAREHOUSE_ID is still set in your shell. Unset it there too.",
    ]
    assert "wh-file" not in err
    assert "Wrote" not in err


@pytest.mark.parametrize("gone", [False, True])
def test_delete_empties_the_matching_id_in_env_file(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, capsys, tmp_path, gone
) -> None:
    api.add("wh-1", "pharma-serverless", state=State.DELETED if gone else None)
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, tmp_path / ".env")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, workspace=ws)
    assert warehouse.run(ctx, "delete") == 0
    assert api.deleted == ([] if gone else ["wh-1"])
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == ""
    assert "WARN" not in capsys.readouterr().err


def test_delete_warns_when_only_the_shell_sets_the_id(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, capsys, tmp_path
) -> None:
    api.add("wh-shell", "pharma-serverless")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-shell"}, workspace=ws)
    assert warehouse.run(ctx, "delete") == 0
    assert api.deleted == ["wh-shell"]
    assert not (tmp_path / ".env").exists()
    [warn] = [line for line in capsys.readouterr().err.splitlines() if "WARN" in line]
    assert warn == (
        "WARN: DATABRICKS_WAREHOUSE_ID is still set in your shell. Unset it there too."
    )


def test_dry_run_delete_writes_nothing(make_ctx, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, tmp_path / ".env")
    before = (tmp_path / ".env").read_text()
    assert warehouse.run(make_ctx(dry_run=True), "delete") == 0
    assert (tmp_path / ".env").read_text() == before
    assert "Would write DATABRICKS_WAREHOUSE_ID" in capsys.readouterr().err


def test_delete_refused_keeps_the_id(make_ctx, api, ws, tmp_path) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "pharma-serverless", tags=None)
    update_env({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, tmp_path / ".env")
    with pytest.raises(InfraError, match="has no tag"):
        warehouse.run(make_ctx(workspace=ws), "delete")
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-1"


def test_delete_needs_the_warehouse_id(make_ctx, ws) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="DATABRICKS_WAREHOUSE_ID"):
        warehouse.run(make_ctx(workspace=ws), "delete")


@pytest.mark.parametrize("action", ["create", "show", "stop", "delete"])
def test_dry_run_calls_nothing(make_ctx, tmp_path, capsys, action) -> None:  # type: ignore[no-untyped-def]
    # No workspace client: any API call would fail on None.
    env = {} if action == "create" else {"DATABRICKS_WAREHOUSE_ID": "wh-1"}
    ctx = make_ctx(env, dry_run=True)
    assert warehouse.run(ctx, action) == 0
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    if action == "delete":
        assert "+ delete SQL warehouse wh-1" in err
    if action == "create":
        assert "tag project=semantic-pharma" in err
        assert "Would write DATABRICKS_WAREHOUSE_ID" in err
    if action in ("show", "stop"):
        assert "list SQL warehouses" not in err


def test_dry_run_create_with_an_id_creates_nothing(make_ctx, tmp_path, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, dry_run=True)
    assert warehouse.run(ctx, "create") == 0
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    assert "Creating nothing." in err
    assert "+ create SQL warehouse" not in err


def test_cli_rejects_extra_arguments(capsys) -> None:  # type: ignore[no-untyped-def]
    args = cli.build_parser().parse_args(["databricks", "warehouse", "stop"])
    assert (args.command, args.action) == ("warehouse", "stop")
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["databricks", "warehouse", "show", "extra"])
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["databricks", "warehouse", "start"])
