"""``pharma-infra databricks grants`` with fake SDK clients."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound
from databricks.sdk.service.sql import StatementState, WarehousePermissionLevel

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.databricks import grants

ROLES = ["FIELD_SALES", "COMP_ANALYST", "MARKET_ACCESS", "SUPPLY_PLANNER"]
ENV = {"DATABRICKS_WAREHOUSE_ID": "wh-1"}
LAYER = "pharma_semantic.ref.dc_service_regions"
SPACE_TABLES = [
    "pharma_demo.core.account",
    "pharma_semantic.metrics.sales",
    LAYER,
    "supply_demo.dbo.bom",
]


def _space(tables: list[str]) -> str:
    return json.dumps({"data_sources": {"tables": [{"identifier": t} for t in tables]}})


@dataclass
class FakeDatabricks:
    """UC objects that exist, SHOW GRANTS rows, and every statement and change."""

    existing: set[str] = field(default_factory=set)
    grant_rows: list[list[str]] = field(default_factory=list)
    statements: list[str] = field(default_factory=list)
    acl: list[Any] = field(default_factory=list)

    def _get(self, name: str) -> object:
        if name not in self.existing:
            raise NotFound(f"{name} does not exist")
        return object()

    def _execute(self, **kwargs: Any) -> Any:
        statement = kwargs["statement"]
        self.statements.append(statement)
        rows = self.grant_rows if statement.startswith("SHOW GRANTS") else []
        return SimpleNamespace(
            statement_id="st-1",
            status=SimpleNamespace(state=StatementState.SUCCEEDED, error=None),
            result=SimpleNamespace(data_array=rows),
            manifest=SimpleNamespace(total_chunk_count=1),
        )

    def _update_permissions(self, warehouse_id: str, **kwargs: Any) -> None:
        assert warehouse_id == "wh-1"
        self.acl.extend(kwargs["access_control_list"])

    def client(self) -> Any:
        return SimpleNamespace(
            catalogs=SimpleNamespace(get=self._get),
            tables=SimpleNamespace(get=self._get),
            statement_execution=SimpleNamespace(execute_statement=self._execute),
            warehouses=SimpleNamespace(update_permissions=self._update_permissions),
        )

    def grants_to(self, role: str) -> list[str]:
        return [s for s in self.statements if s.endswith(f"`{role}`")]


@pytest.fixture
def dbx() -> FakeDatabricks:
    return FakeDatabricks()


@pytest.fixture
def space_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """Stand-ins for the compiled and the committed serialized_space.json."""
    compiled = tmp_path / "data" / "serialized_space.json"
    committed = tmp_path / "semantic" / "serialized_space.json"
    committed.parent.mkdir()
    committed.write_text(_space(SPACE_TABLES))
    monkeypatch.setattr(grants, "GENIE_SPACE_FILES", (compiled, committed))
    return compiled, committed


def test_grants_every_role(make_ctx, dbx, space_files) -> None:  # type: ignore[no-untyped-def]
    dbx.existing = {"supply_demo", LAYER}
    assert grants.run(make_ctx(ENV, workspace=dbx.client())) == 0
    for role in ROLES:
        assert dbx.grants_to(role) == [
            f"GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG pharma_demo TO `{role}`",
            f"GRANT USE CATALOG, BROWSE ON CATALOG pharma_semantic TO `{role}`",
            f"GRANT USE SCHEMA, SELECT ON SCHEMA pharma_semantic.metrics TO `{role}`",
            f"GRANT USE SCHEMA, EXECUTE ON SCHEMA pharma_semantic.tools TO `{role}`",
            f"GRANT USE SCHEMA ON SCHEMA pharma_semantic.ref TO `{role}`",
            f"GRANT SELECT ON TABLE {LAYER} TO `{role}`",
            f"GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG supply_demo TO `{role}`",
        ]
    assert [(a.group_name, a.permission_level) for a in dbx.acl] == [
        (role, WarehousePermissionLevel.CAN_USE) for role in ROLES
    ]


def test_grants_skip_what_does_not_exist_yet(
    make_ctx, dbx, space_files, capsys
) -> None:  # type: ignore[no-untyped-def]
    grants.run(make_ctx(ENV, workspace=dbx.client()))
    assert not any("supply_demo" in s or LAYER in s for s in dbx.statements)
    err = capsys.readouterr().err
    assert "Catalog supply_demo not found yet" in err
    assert f"Table {LAYER} not found yet" in err


def test_grants_prefer_the_compiled_space(make_ctx, dbx, space_files, capsys) -> None:  # type: ignore[no-untyped-def]
    compiled, _ = space_files
    compiled.parent.mkdir()
    compiled.write_text(_space(["pharma_semantic.ref.compiled_only"]))
    dbx.existing = {"pharma_semantic.ref.compiled_only", LAYER}
    grants.run(make_ctx(ENV, workspace=dbx.client()))
    tables = {s.split()[4] for s in dbx.statements if " ON TABLE " in s}
    assert tables == {"pharma_semantic.ref.compiled_only"}
    assert f"Genie table list: {compiled}" in capsys.readouterr().err


def test_grants_fail_without_a_space_file(make_ctx, dbx, space_files) -> None:  # type: ignore[no-untyped-def]
    space_files[1].unlink()
    with pytest.raises(InfraError, match="Cannot read the Genie table list"):
        grants.run(make_ctx(ENV, workspace=dbx.client()))
    assert dbx.statements == []


@pytest.mark.parametrize("text", ["{not json", '{"data_sources": {}}', "[]"])
def test_grants_fail_on_a_bad_space_file(make_ctx, dbx, space_files, text) -> None:  # type: ignore[no-untyped-def]
    compiled, _ = space_files
    compiled.parent.mkdir()
    compiled.write_text(text)
    with pytest.raises(
        InfraError, match=f"Cannot read the Genie table list from {compiled}"
    ):
        grants.run(make_ctx(ENV, workspace=dbx.client()))
    assert dbx.statements == []


LEGACY_ROWS = [
    ["FIELD_SALES", "USE CATALOG", "CATALOG", "pharma_semantic"],
    ["FIELD_SALES", "SELECT", "CATALOG", "pharma_semantic"],
    ["FIELD_SALES", "EXECUTE", "CATALOG", "pharma_semantic"],
    ["FIELD_SALES", "USE SCHEMA", "CATALOG", "pharma_semantic"],
    ["`COMP_ANALYST`", "SELECT", "CATALOG", "pharma_semantic"],
    ["MARKET_ACCESS", "SELECT", "SCHEMA", "pharma_semantic.metrics"],
    ["someone@example.com", "SELECT", "CATALOG", "pharma_semantic"],
]


def test_legacy_grants_are_listed_not_revoked(
    make_ctx, dbx, space_files, capsys
) -> None:  # type: ignore[no-untyped-def]
    dbx.grant_rows = LEGACY_ROWS
    grants.run(make_ctx(ENV, workspace=dbx.client()))
    assert not any(s.startswith("REVOKE") for s in dbx.statements)
    assert "SHOW GRANTS ON CATALOG pharma_semantic" in dbx.statements
    err = capsys.readouterr().err
    assert (
        "WARN: Legacy grant: USE SCHEMA, SELECT, EXECUTE ON CATALOG pharma_semantic "
        "TO `FIELD_SALES`" in err
    )
    assert "SELECT ON CATALOG pharma_semantic TO `COMP_ANALYST`" in err
    assert "--revoke-legacy" in err


def test_revoke_legacy_revokes_exactly_those(make_ctx, dbx, space_files) -> None:  # type: ignore[no-untyped-def]
    dbx.grant_rows = LEGACY_ROWS
    grants.run(make_ctx(ENV, workspace=dbx.client()), revoke_legacy=True)
    assert [s for s in dbx.statements if s.startswith("REVOKE")] == [
        "REVOKE USE SCHEMA, SELECT, EXECUTE ON CATALOG pharma_semantic "
        "FROM `FIELD_SALES`",
        "REVOKE SELECT ON CATALOG pharma_semantic FROM `COMP_ANALYST`",
    ]


def test_no_legacy_grants(make_ctx, dbx, space_files, capsys) -> None:  # type: ignore[no-untyped-def]
    dbx.grant_rows = [["FIELD_SALES", "BROWSE", "CATALOG", "pharma_semantic"]]
    grants.run(make_ctx(ENV, workspace=dbx.client()), revoke_legacy=True)
    assert not any(s.startswith("REVOKE") for s in dbx.statements)
    assert "No legacy grants on catalog pharma_semantic." in capsys.readouterr().err


def test_legacy_grants_read_either_spelling() -> None:
    rows = [["SUPPLY_PLANNER", "use_schema", "catalog", "pharma_semantic"]]
    assert grants.legacy_grants(rows) == {"SUPPLY_PLANNER": ["USE SCHEMA"]}


def test_grants_need_the_warehouse_id(make_ctx, dbx, space_files) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="DATABRICKS_WAREHOUSE_ID"):
        grants.run(make_ctx(workspace=dbx.client()))


def test_grants_stop_when_the_user_says_no(make_ctx, dbx, space_files, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    with pytest.raises(InfraError, match="Stopped by user"):
        grants.run(make_ctx(ENV, workspace=dbx.client(), assume_yes=False))
    assert dbx.statements == []
    assert "starts the warehouse" in asker.prompts[0]


@pytest.mark.parametrize("revoke", [False, True])
def test_dry_run_calls_nothing(make_ctx, space_files, capsys, revoke) -> None:  # type: ignore[no-untyped-def]
    # No workspace client: any API call would fail on None.
    assert grants.run(make_ctx(ENV, dry_run=True), revoke_legacy=revoke) == 0
    err = capsys.readouterr().err
    assert (
        "GRANT USE CATALOG, BROWSE ON CATALOG pharma_semantic TO `FIELD_SALES`" in err
    )
    assert "SHOW GRANTS ON CATALOG pharma_semantic" in err
    assert f"Would {'revoke' if revoke else 'list'} the legacy grants" in err
    assert "+ update permissions on warehouse wh-1: CAN_USE for FIELD_SALES" in err


def test_cli_options() -> None:
    parser = cli.build_parser()
    assert parser.parse_args(["databricks", "grants"]).revoke_legacy is False
    args = parser.parse_args(["databricks", "grants", "--revoke-legacy", "--dry-run"])
    assert (args.revoke_legacy, args.dry_run) == (True, True)
    with pytest.raises(SystemExit):
        parser.parse_args(["databricks", "grants", "extra"])
