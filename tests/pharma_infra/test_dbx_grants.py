"""``pharma-infra databricks grants`` with fake SDK clients."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import NotFound, PermissionDenied
from databricks.sdk.service.iam import PermissionLevel
from databricks.sdk.service.sql import StatementState, WarehousePermissionLevel

from pharma_infra import cli
from pharma_infra.core.context import InfraError
from pharma_infra.core.roles import role_names
from pharma_infra.databricks import grants
from pharma_semantic.databricks.common import (
    CONTEXT_STORE_FUNCTION,
    JOIN_PATHS_FUNCTION,
)
from pharma_semantic.databricks.tools import MIRRORED
from pharma_settings.resources import DEFAULT_NAMES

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
    space_acl: list[tuple[str, str, Any]] = field(default_factory=list)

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

    def _update_object_permissions(
        self, object_type: str, object_id: str, **kwargs: Any
    ) -> None:
        for entry in kwargs["access_control_list"]:
            self.space_acl.append((object_type, object_id, entry))

    def client(self) -> Any:
        return SimpleNamespace(
            config=SimpleNamespace(host="https://adb-1.azuredatabricks.net"),
            permissions=SimpleNamespace(update=self._update_object_permissions),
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


def test_grants_use_configured_resources_and_role_group(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files
) -> None:
    layer = "benchmark_layer.ref.dc_service_regions"
    group = "benchmark-sales"
    env = {
        **ENV,
        "PHARMA_DBX_DATA_CATALOG": "benchmark_data",
        "PHARMA_DBX_SEMANTIC_CATALOG": "benchmark_layer",
        "PHARMA_DBX_FOREIGN_CATALOG": "benchmark_foreign",
        "PHARMA_DBX_FIELD_SALES_GROUP": group,
        "PHARMA_GENIE_SPACE_ID": "benchmark-genie",
    }
    dbx.existing = {"benchmark_foreign", layer}
    assert grants.run(make_ctx(env, workspace=dbx.client())) == 0
    assert f"GRANT SELECT ON TABLE {layer} TO `{group}`" in dbx.statements
    assert f"GRANT USE CATALOG, BROWSE ON CATALOG benchmark_layer TO `{group}`" in (
        dbx.statements
    )
    assert dbx.acl[0].group_name == group
    assert dbx.space_acl[0][1] == "benchmark-genie"
    assert dbx.space_acl[0][2].group_name == group
    assert not any(
        "pharma_semantic." in s or "TO `FIELD_SALES`" in s for s in dbx.statements
    )


def test_renamed_grants_reject_a_compiled_space_from_another_target(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files
) -> None:
    compiled, _ = space_files
    compiled.parent.mkdir()
    compiled.write_text(_space(SPACE_TABLES))
    env = {**ENV, "PHARMA_DBX_SEMANTIC_CATALOG": "benchmark_layer"}
    with pytest.raises(InfraError, match="references unexpected catalogs"):
        grants.run(make_ctx(env, workspace=dbx.client()))
    assert not dbx.statements
    assert not dbx.acl


def test_default_grants_reject_a_compiled_space_from_a_renamed_target(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files
) -> None:
    compiled, _ = space_files
    compiled.parent.mkdir()
    compiled.write_text(_space(["benchmark_layer.ref.dc_service_regions"]))
    with pytest.raises(InfraError, match="references unexpected catalogs"):
        grants.run(make_ctx(ENV, workspace=dbx.client()))
    assert not dbx.statements
    assert not dbx.acl


def test_grants_skip_what_does_not_exist_yet(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files, capsys
) -> None:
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


def test_legacy_grants_are_listed_not_revoked(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files, capsys
) -> None:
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


def test_dry_run_lists_the_grants_it_cannot_check(  # type: ignore[no-untyped-def]
    make_ctx, space_files, capsys
) -> None:
    assert grants.run(make_ctx(ENV, dry_run=True)) == 0
    err = capsys.readouterr().err
    assert "not found yet" not in err
    assert "Catalog supply_demo: existence not checked in a dry run" in err
    assert f"Table {LAYER}: existence not checked in a dry run" in err
    for role in ROLES:
        assert f"GRANT SELECT ON TABLE {LAYER} TO `{role}`" in err
        assert (
            f"GRANT USE CATALOG, USE SCHEMA, SELECT ON CATALOG supply_demo TO `{role}`"
            in err
        )


def test_cli_options() -> None:
    parser = cli.build_parser()
    assert parser.parse_args(["databricks", "grants"]).revoke_legacy is False
    args = parser.parse_args(["databricks", "grants", "--revoke-legacy", "--dry-run"])
    assert (args.revoke_legacy, args.dry_run) == (True, True)
    with pytest.raises(SystemExit):
        parser.parse_args(["databricks", "grants", "extra"])


# ------------------------------------------------------------ Genie space

SPACE_ID = "space-1"


def _role_env() -> dict[str, str]:
    """ENV plus the space id and every role's client id and secret."""
    env = {**ENV, "PHARMA_GENIE_SPACE_ID": SPACE_ID}
    for names in role_names():
        env[names.dbx_client_id_key] = f"id-{names.role.value}"
        env[names.dbx_client_secret_key] = "secret"
    return env


@dataclass
class RoleClients:
    """Fake role clients. ``denied`` holds the client ids that get a 403."""

    denied: set[str] = field(default_factory=set)
    reads: list[tuple[str, str]] = field(default_factory=list)

    def make(self, host: str, client_id: str, client_secret: str) -> Any:
        def get_space(space_id: str) -> object:
            self.reads.append((client_id, space_id))
            if client_id in self.denied:
                raise PermissionDenied(
                    f"Unable to get space [{space_id}]. Caused by User {client_id} "
                    "does not have read permission"
                )
            return object()

        return SimpleNamespace(genie=SimpleNamespace(get_space=get_space))


@pytest.mark.parametrize(
    ("title", "parent", "mismatch"),
    [("Main", "/Shared/pilot", "title"), ("Pilot", "/Shared/main", "parent path")],
)
def test_grants_reject_a_stale_genie_id(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files, title, parent, mismatch
) -> None:
    client = dbx.client()
    client.genie = SimpleNamespace(
        get_space=lambda _: SimpleNamespace(title=title, parent_path=parent)
    )
    env = {
        **_role_env(),
        "PHARMA_GENIE_SPACE_TITLE": "Pilot",
        "GENIE_PARENT_PATH": "/Shared/pilot",
    }
    with pytest.raises(InfraError, match=mismatch):
        grants.run(make_ctx(env, workspace=client), make_role_client=RoleClients().make)
    assert dbx.statements == dbx.acl == dbx.space_acl == []


def test_grants_reject_a_stale_named_warehouse_id(make_ctx, dbx, space_files) -> None:  # type: ignore[no-untyped-def]
    client = dbx.client()
    client.warehouses.get = lambda _: SimpleNamespace(name="main", state=None)
    env = {**ENV, "DATABRICKS_WAREHOUSE_NAME": "pilot"}
    with pytest.raises(InfraError, match=r"DATABRICKS_WAREHOUSE_NAME.*pilot"):
        grants.run(make_ctx(env, workspace=client))
    assert dbx.statements == dbx.acl == dbx.space_acl == []


def test_grants_can_run_on_the_genie_space(make_ctx, dbx, space_files, capsys) -> None:  # type: ignore[no-untyped-def]
    roles = RoleClients()
    client = dbx.client()
    client.genie = SimpleNamespace(
        get_space=lambda _: SimpleNamespace(
            title="Pilot", parent_path="/Workspace/Shared/pilot"
        )
    )
    client.warehouses.get = lambda _: SimpleNamespace(name="pilot", state=None)
    env = {
        **_role_env(),
        "GENIE_PARENT_PATH": "/Shared/pilot",
        "PHARMA_GENIE_SPACE_TITLE": "Pilot",
        "DATABRICKS_WAREHOUSE_NAME": "pilot",
    }
    ctx = make_ctx(env, workspace=client)
    assert grants.run(ctx, make_role_client=roles.make) == 0
    assert [(t, i, a.group_name, a.permission_level) for t, i, a in dbx.space_acl] == [
        ("genie", SPACE_ID, role, PermissionLevel.CAN_RUN) for role in ROLES
    ]
    assert sorted(roles.reads) == sorted((f"id-{r}", SPACE_ID) for r in ROLES)
    out = capsys.readouterr().out
    for role in ROLES:
        assert f"RESULT PASS: {role} can open Genie space {SPACE_ID}" in out


def test_a_role_that_cannot_open_the_space_fails(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files, capsys
) -> None:
    roles = RoleClients(denied={"id-SUPPLY_PLANNER"})
    ctx = make_ctx(_role_env(), workspace=dbx.client())
    assert grants.run(ctx, make_role_client=roles.make) == 1
    out = capsys.readouterr().out
    assert f"RESULT FAIL: SUPPLY_PLANNER cannot open Genie space {SPACE_ID}" in out
    assert "does not have read permission" in out
    # The other roles are still checked.
    assert len(roles.reads) == len(ROLES)
    assert f"RESULT PASS: FIELD_SALES can open Genie space {SPACE_ID}" in out


def test_a_role_that_cannot_sign_in_fails(make_ctx, dbx, space_files, capsys) -> None:  # type: ignore[no-untyped-def]
    def no_sign_in(host: str, client_id: str, client_secret: str) -> Any:
        raise ValueError(
            "default auth: oauth-m2m: invalid client. "
            "Config: host=https://h, client_id=abc. Env: DATABRICKS_HOST"
        )

    ctx = make_ctx(_role_env(), workspace=dbx.client())
    assert grants.run(ctx, make_role_client=no_sign_in) == 1
    out = capsys.readouterr().out
    assert "invalid client\n" in out
    assert "Config:" not in out
    assert "client_id=abc" not in out


def test_a_network_error_fails_that_role_and_checks_the_rest(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files, capsys
) -> None:
    first = role_names()[0]
    reads: list[str] = []

    def make(host: str, client_id: str, client_secret: str) -> Any:
        def get_space(space_id: str) -> object:
            reads.append(client_id)
            if len(reads) == 1:
                raise ConnectionError("Connection reset by peer")
            return object()

        return SimpleNamespace(genie=SimpleNamespace(get_space=get_space))

    ctx = make_ctx(_role_env(), workspace=dbx.client())
    assert grants.run(ctx, make_role_client=make) == 1
    out = capsys.readouterr().out
    assert f"RESULT FAIL: {first.role.value} cannot open Genie space" in out
    assert "Connection reset by peer" in out
    assert len(reads) == len(ROLES)
    assert out.count("RESULT PASS") == len(ROLES) - 1


def test_the_prompt_names_the_genie_space(make_ctx, dbx, space_files, asker) -> None:  # type: ignore[no-untyped-def]
    asker.answer = "no"
    env = {**ENV, "PHARMA_GENIE_SPACE_ID": SPACE_ID}
    with pytest.raises(InfraError, match="Stopped by user"):
        grants.run(make_ctx(env, workspace=dbx.client(), assume_yes=False))
    assert f"CAN_RUN on Genie space {SPACE_ID}" in asker.prompts[0]


def test_a_role_without_credentials_is_skipped(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files, capsys
) -> None:
    env = _role_env()
    names = role_names()[0]
    del env[names.dbx_client_secret_key]
    roles = RoleClients()
    ctx = make_ctx(env, workspace=dbx.client())
    assert grants.run(ctx, make_role_client=roles.make) == 0
    out = capsys.readouterr().out
    assert f"RESULT WARN: {names.role.value}: " in out
    assert "Skipping its Genie space check" in out
    assert len(roles.reads) == len(ROLES) - 1


def test_no_space_id_skips_the_genie_steps(make_ctx, dbx, space_files, capsys) -> None:  # type: ignore[no-untyped-def]
    roles = RoleClients()
    assert (
        grants.run(make_ctx(ENV, workspace=dbx.client()), make_role_client=roles.make)
        == 0
    )
    assert dbx.space_acl == []
    assert roles.reads == []
    assert "PHARMA_GENIE_SPACE_ID is not set" in capsys.readouterr().err


def test_dry_run_names_the_genie_steps(make_ctx, space_files, capsys) -> None:  # type: ignore[no-untyped-def]
    def never(host: str, client_id: str, client_secret: str) -> Any:
        raise AssertionError("a dry run signs in as no role")

    env = {**ENV, "PHARMA_GENIE_SPACE_ID": SPACE_ID}
    assert grants.run(make_ctx(env, dry_run=True), make_role_client=never) == 0
    err = capsys.readouterr().err
    assert (
        f"+ update permissions on genie space {SPACE_ID}: CAN_RUN for FIELD_SALES"
        in err
    )
    assert f"+ genie get-space {SPACE_ID} as " in err


BENCH = {
    **ENV,
    "PHARMA_DBX_DATA_CATALOG": "bench_data",
    "PHARMA_DBX_SEMANTIC_CATALOG": "bench_layer",
    "PHARMA_DBX_FOREIGN_CATALOG": "bench_foreign",
    "PHARMA_GENIE_SPACE_ID": "space-1",
}
PLAN = Path(__file__).resolve().parents[2] / "semantic/databricks/deploy_plan.json"


def test_semantic_grants_name_the_semantic_catalog_only(  # type: ignore[no-untyped-def]
    make_ctx, dbx, space_files
) -> None:
    """r4-dbx-only rules 3 and 8 [seq M3]: per role, the semantic statements of
    grants_pharma.sql and run()'s Genie layer-table grant, with no prompt, no
    warehouse or Genie permission and nothing on the data or foreign catalog."""
    layer = "bench_layer.ref.dc_service_regions"
    dbx.existing = {"bench_foreign", layer}
    ctx = make_ctx(BENCH, workspace=dbx.client(), assume_yes=False, interactive=False)
    grants.grant_semantic(ctx)
    for role in ROLES:
        assert dbx.grants_to(role) == [
            f"GRANT USE CATALOG, BROWSE ON CATALOG bench_layer TO `{role}`",
            f"GRANT USE SCHEMA, SELECT ON SCHEMA bench_layer.metrics TO `{role}`",
            f"GRANT USE SCHEMA, EXECUTE ON SCHEMA bench_layer.tools TO `{role}`",
            f"GRANT USE SCHEMA ON SCHEMA bench_layer.ref TO `{role}`",
            f"GRANT SELECT ON TABLE {layer} TO `{role}`",
        ]
    assert len(dbx.statements) == 5 * len(ROLES)
    assert {grants.parse_grant(s).catalog for s in dbx.statements} == {"bench_layer"}
    assert dbx.acl == dbx.space_acl == []


def test_semantic_grants_refuse_an_object_outside_the_semantic_catalog() -> None:
    """Rule 8: a layer table in the data catalog fails before any statement."""
    with pytest.raises(InfraError, match="outside pharma_semantic"):
        grants.semantic_statements(DEFAULT_NAMES, "R", ["pharma_demo.core.account"])


def _created(sql: str) -> tuple[str, str] | None:
    """The kind and name of a CREATE ... FUNCTION or VIEW statement."""
    words = sql.split()
    kinds = [w for w in words[1:4] if w in {"FUNCTION", "VIEW"}]
    if words[:1] != ["CREATE"] or not kinds:
        return None
    return kinds[0], words[words.index(kinds[0]) + 1].split("(")[0]


def test_every_object_d_reads_through_is_covered_by_a_schema_grant() -> None:
    """Rule 3: every object of D's compiled layer that reads a table is a tools
    function under the EXECUTE grant or a metric view under the SELECT grant,
    so each table it reads is reached with owner rights. Every tools function
    D's handlers call is one of them."""
    steps = json.loads(PLAN.read_text(encoding="utf-8"))["steps"]
    readers = {r for s in steps if s["kind"] == "sql" and (r := _created(s["sql"]))}
    statements = grants.semantic_statements(DEFAULT_NAMES, "R", [])
    on_schema = {
        g.name: g.privileges
        for g in map(grants.parse_grant, statements)
        if g.kind == "SCHEMA"
    }
    need = {"FUNCTION": "EXECUTE", "VIEW": "SELECT"}
    assert len(readers) > 10
    for kind, name in sorted(readers):
        assert need[kind] in on_schema.get(name.rpartition(".")[0], set()), name
    called = {tool.fq_function for tool in MIRRORED}
    called |= {CONTEXT_STORE_FUNCTION, JOIN_PATHS_FUNCTION}
    assert called <= {name for kind, name in readers if kind == "FUNCTION"}
