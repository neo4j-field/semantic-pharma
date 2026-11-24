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
)

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.databricks import warehouse
from pharma_settings import read_env_file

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

    def add(self, wh_id: str, name: str, tags: EndpointTags | None = TAGGED) -> None:
        self.items[wh_id] = GetWarehouseResponse(id=wh_id, name=name, tags=tags)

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
    return SimpleNamespace(warehouses=api)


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


def test_create_reuses_the_warehouse_with_the_same_name(  # type: ignore[no-untyped-def]
    make_ctx, api, ws, tmp_path, capsys
) -> None:
    api.add("wh-old", "pharma-serverless", tags=None)
    warehouse.run(make_ctx(workspace=ws), "create")
    assert api.created == []
    assert read_env_file(tmp_path / ".env")["DATABRICKS_WAREHOUSE_ID"] == "wh-old"
    err = capsys.readouterr().err
    assert "already exists with id wh-old" in err
    assert "no tag project=semantic-pharma" in err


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


def test_delete_removes_the_tagged_warehouse(make_ctx, api, ws, asker) -> None:  # type: ignore[no-untyped-def]
    api.add("wh-1", "any-name")
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, workspace=ws, assume_yes=False)
    warehouse.run(ctx, "delete")
    assert api.deleted == ["wh-1"]
    assert asker.prompts == [
        "Delete SQL warehouse any-name (wh-1)? Type yes to continue: "
    ]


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
    with pytest.raises(InfraError, match="shared warehouse"):
        warehouse.run(ctx, "delete")


def test_delete_skips_a_missing_warehouse(make_ctx, api, ws, capsys) -> None:  # type: ignore[no-untyped-def]
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-gone"}, workspace=ws)
    assert warehouse.run(ctx, "delete") == 0
    assert api.deleted == []
    assert "Warehouse wh-gone does not exist." in capsys.readouterr().err


def test_delete_needs_the_warehouse_id(make_ctx, ws) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="DATABRICKS_WAREHOUSE_ID"):
        warehouse.run(make_ctx(workspace=ws), "delete")


@pytest.mark.parametrize("action", ["create", "show", "stop", "delete"])
def test_dry_run_calls_nothing(make_ctx, tmp_path, capsys, action) -> None:  # type: ignore[no-untyped-def]
    # No workspace client: any API call would fail on None.
    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, dry_run=True)
    assert warehouse.run(ctx, action) == 0
    assert not (tmp_path / ".env").exists()
    err = capsys.readouterr().err
    if action == "delete":
        assert "+ delete SQL warehouse wh-1" in err
    if action == "create":
        assert "tag project=semantic-pharma" in err
        assert "Would write DATABRICKS_WAREHOUSE_ID" in err


def test_cli_rejects_extra_arguments(capsys) -> None:  # type: ignore[no-untyped-def]
    args = cli.build_parser().parse_args(["databricks", "warehouse", "stop"])
    assert (args.command, args.action) == ("warehouse", "stop")
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["databricks", "warehouse", "show", "extra"])
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["databricks", "warehouse", "start"])
