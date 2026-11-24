"""``pharma-infra databricks smoke-genie`` with fake SDK clients."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import OperationFailed
from databricks.sdk.service.dashboards import (
    GenieAttachment,
    GenieListSpacesResponse,
    GenieMessage,
    GenieQueryAttachment,
    GenieSpace,
    MessageStatus,
    TextAttachment,
)
from databricks.sdk.service.iam import Group, PermissionLevel
from databricks.sdk.service.sql import StatementState

from pharma_infra import cli
from pharma_infra.core.context import InfraConfigError, InfraError
from pharma_infra.databricks import smoke

SECRET = "s3cret-value"
GENIE_ENV = {
    "DATABRICKS_WAREHOUSE_ID": "wh-1",
    "DATABRICKS_HOST": "https://adb-1.azuredatabricks.net",
    "PHARMA_DBX_SUPPLY_PLANNER_CLIENT_ID": "app-sp",
    "PHARMA_DBX_SUPPLY_PLANNER_CLIENT_SECRET": SECRET,
}
BOTH_TABLES = (
    "SELECT x.MATERIAL_ID, p.brand_name FROM supply_demo.dbo.material_ndc_xref x "
    "JOIN pharma_demo.p1_smoke.product_smoke p "
    "ON p.prod_ndc11 = REPLACE(x.ndc, '-', '')"
)


def _done(rows: list[list[Any]] | None = None) -> Any:
    return SimpleNamespace(
        statement_id="st-1",
        status=SimpleNamespace(state=StatementState.SUCCEEDED, error=None),
        result=SimpleNamespace(data_array=rows),
        manifest=SimpleNamespace(total_chunk_count=1),
    )


@dataclass
class FakeStatements:
    statements: list[str] = field(default_factory=list)

    def execute_statement(self, **kwargs: Any) -> Any:
        self.statements.append(kwargs["statement"])
        return _done()


@dataclass
class FakeGenie:
    """The admin's Genie API, or the role's when ``answer`` is set.

    ``pages`` maps a page token to its page. Without it, one page holds ``spaces``.
    """

    spaces: list[GenieSpace] = field(default_factory=list)
    pages: dict[str | None, GenieListSpacesResponse] = field(default_factory=dict)
    answer: GenieMessage | Exception | None = None
    created: list[dict[str, Any]] = field(default_factory=list)
    asked: list[tuple[str, str, timedelta]] = field(default_factory=list)
    tokens: list[str | None] = field(default_factory=list)

    def list_spaces(self, *, page_token: str | None = None) -> GenieListSpacesResponse:
        self.tokens.append(page_token)
        if self.pages:
            return self.pages[page_token]
        return GenieListSpacesResponse(spaces=self.spaces)

    def create_space(
        self, warehouse_id: str, serialized_space: str, **kwargs: Any
    ) -> GenieSpace:
        self.created.append(
            {"warehouse_id": warehouse_id, "serialized": serialized_space, **kwargs}
        )
        return GenieSpace(space_id="new-space", title=kwargs["title"])

    def start_conversation_and_wait(
        self, space_id: str, content: str, *, timeout: timedelta
    ) -> GenieMessage:
        self.asked.append((space_id, content, timeout))
        if isinstance(self.answer, Exception):
            raise self.answer
        assert self.answer is not None
        return self.answer


@dataclass
class FakePermissions:
    updates: list[tuple[str, str, Any]] = field(default_factory=list)

    def update(
        self, request_object_type: str, request_object_id: str, **kwargs: Any
    ) -> None:
        self.updates.append(
            (request_object_type, request_object_id, kwargs["access_control_list"])
        )


@dataclass
class FakeGroups:
    """The workspace SCIM groups. Every role group is there unless ``missing``."""

    missing: set[str] = field(default_factory=set)
    filters: list[tuple[str, str]] = field(default_factory=list)

    def list(self, *, filter: str, attributes: str) -> Iterator[Group]:
        self.filters.append((filter, attributes))
        name = filter.removeprefix('displayName eq "').removesuffix('"')
        if name not in self.missing:
            yield Group(id="g-1", display_name=name)


@dataclass
class Workspace:
    genie: FakeGenie = field(default_factory=FakeGenie)
    statement_execution: FakeStatements = field(default_factory=FakeStatements)
    permissions: FakePermissions = field(default_factory=FakePermissions)
    groups: FakeGroups = field(default_factory=FakeGroups)
    config: Any = field(
        default_factory=lambda: SimpleNamespace(host="https://admin-host")
    )


@dataclass
class RoleClients:
    """A role client factory that records how it was called."""

    genie: FakeGenie
    calls: list[tuple[str, str, str]] = field(default_factory=list)

    def __call__(self, host: str, client_id: str, client_secret: str) -> Any:
        self.calls.append((host, client_id, client_secret))
        return SimpleNamespace(genie=self.genie)


def _message(sql: str, text: str = "") -> GenieMessage:
    attachments = [GenieAttachment(query=GenieQueryAttachment(query=sql))]
    if text:
        attachments.append(GenieAttachment(text=TextAttachment(content=text)))
    return GenieMessage(
        space_id="sp",
        conversation_id="c",
        content="q",
        message_id="m",
        status=MessageStatus.COMPLETED,
        attachments=attachments,
    )


def _role(answer: GenieMessage | Exception) -> RoleClients:
    return RoleClients(FakeGenie(answer=answer))


def test_smoke_genie_passes_and_creates_the_space(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ws = Workspace()
    role = _role(_message(BOTH_TABLES, "Here are the brands."))
    ctx = make_ctx(GENIE_ENV, workspace=ws)
    assert smoke.smoke_genie(ctx, role) == 0
    captured = capsys.readouterr()
    assert "RESULT INFO: Genie space id: new-space" in captured.out
    assert (
        "RESULT PASS: Genie answered as SUPPLY_PLANNER with SQL over both"
        in captured.out
    )
    assert BOTH_TABLES in captured.out
    assert "Genie text: Here are the brands." in captured.err
    assert "Status: COMPLETED" in captured.err
    assert SECRET not in captured.out + captured.err
    statements = ws.statement_execution.statements
    assert statements[0].startswith("CREATE SCHEMA IF NOT EXISTS pharma_demo.p1_smoke")
    assert statements[-1] == (
        "GRANT USE SCHEMA, SELECT ON SCHEMA pharma_demo.p1_smoke TO `SUPPLY_PLANNER`"
    )
    [created] = ws.genie.created
    assert created["warehouse_id"] == "wh-1"
    assert created["title"] == "semantic-pharma P1 smoke"
    assert created["description"] == "P1 smoke test. Safe to delete."
    assert created["parent_path"] is None
    tables = json.loads(created["serialized"])["data_sources"]["tables"]
    assert [t["identifier"] for t in tables] == [
        "pharma_demo.p1_smoke.product_smoke",
        "supply_demo.dbo.material_ndc_xref",
    ]
    [(kind, space_id, acl)] = ws.permissions.updates
    assert (kind, space_id) == ("genie", "new-space")
    assert (acl[0].group_name, acl[0].permission_level) == (
        "SUPPLY_PLANNER",
        PermissionLevel.CAN_RUN,
    )
    assert role.calls == [("https://adb-1.azuredatabricks.net", "app-sp", SECRET)]
    [(asked_space, question, timeout)] = role.genie.asked
    assert (asked_space, question) == ("new-space", smoke.GENIE_QUESTION)
    assert timeout == timedelta(minutes=10)
    assert len(list(ctx.log_dir.glob("databricks_smoke_genie_*.log"))) == 1


def test_smoke_genie_reuses_the_space_and_the_role(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ws = Workspace(
        genie=FakeGenie(
            spaces=[
                GenieSpace(space_id="other", title="another space"),
                GenieSpace(space_id="old-space", title="semantic-pharma P1 smoke"),
            ]
        )
    )
    env = {
        **GENIE_ENV,
        "GENIE_SMOKE_ROLE": "FIELD_SALES",
        "PHARMA_DBX_FIELD_SALES_CLIENT_ID": "app-fs",
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET": "fs-secret",
    }
    role = _role(_message(BOTH_TABLES))
    assert smoke.smoke_genie(make_ctx(env, workspace=ws), role) == 0
    captured = capsys.readouterr()
    assert "Genie space 'semantic-pharma P1 smoke' exists with id old-space." in (
        captured.err
    )
    assert "Asking as pharma-sp-field-sales" in captured.err
    assert ws.genie.created == []
    assert ws.permissions.updates[0][1] == "old-space"
    assert ws.statement_execution.statements[-1].endswith("TO `FIELD_SALES`")
    assert role.calls[0][1:] == ("app-fs", "fs-secret")


@pytest.mark.parametrize("existing_pilot", [False, True])
def test_smoke_genie_never_reuses_a_space_in_another_folder(  # type: ignore[no-untyped-def]
    make_ctx, existing_pilot
) -> None:
    title = "semantic-pharma P1 smoke"
    ws = Workspace()
    ws.genie.spaces = [
        GenieSpace(space_id="main", title=title, parent_path="/Shared/main")
    ]
    if existing_pilot:
        ws.genie.spaces.append(
            GenieSpace(
                space_id="pilot", title=title, parent_path="/Workspace/Shared/pilot"
            )
        )
    role = _role(_message(BOTH_TABLES))
    env = {**GENIE_ENV, "GENIE_PARENT_PATH": "/Shared/pilot"}

    assert smoke.smoke_genie(make_ctx(env, workspace=ws), role) == 0

    expected = "pilot" if existing_pilot else "new-space"
    assert ws.permissions.updates[0][1] == expected
    assert role.genie.asked[0][0] == expected
    assert [space["parent_path"] for space in ws.genie.created] == (
        [] if existing_pilot else ["/Shared/pilot"]
    )


def test_smoke_genie_rejects_ambiguous_matches_before_setup(make_ctx) -> None:  # type: ignore[no-untyped-def]
    ws = Workspace()
    ws.genie.spaces = [
        GenieSpace(
            space_id=space_id,
            title="semantic-pharma P1 smoke",
            parent_path="/Shared/pilot",
        )
        for space_id in ("first", "second")
    ]
    env = {**GENIE_ENV, "GENIE_PARENT_PATH": "/Shared/pilot"}
    with pytest.raises(InfraError, match=r"multiple.*Genie spaces"):
        smoke.smoke_genie(make_ctx(env, workspace=ws), _role(_message(BOTH_TABLES)))
    assert ws.statement_execution.statements == []
    assert ws.genie.created == []
    assert ws.permissions.updates == []


def test_smoke_genie_finds_the_space_on_a_later_page(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    pages = {
        None: GenieListSpacesResponse(
            spaces=[GenieSpace(space_id="other", title="another space")],
            next_page_token="p2",
        ),
        "p2": GenieListSpacesResponse(
            spaces=[GenieSpace(space_id="old-space", title="semantic-pharma P1 smoke")]
        ),
    }
    ws = Workspace(genie=FakeGenie(pages=pages))
    role = _role(_message(BOTH_TABLES))
    assert smoke.smoke_genie(make_ctx(GENIE_ENV, workspace=ws), role) == 0
    captured = capsys.readouterr()
    assert ws.genie.tokens == [None, "p2"]
    assert "+ genie list-spaces --page-token p2" in captured.err
    assert ws.genie.created == []
    assert ws.permissions.updates[0][1] == "old-space"


def test_smoke_genie_signs_in_on_the_admin_host(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {**GENIE_ENV, "DATABRICKS_HOST": "", "GENIE_PARENT_PATH": "/Shared/smoke"}
    ws = Workspace()
    role = _role(_message(BOTH_TABLES))
    assert smoke.smoke_genie(make_ctx(env, workspace=ws), role) == 0
    assert role.calls[0][0] == "https://admin-host"
    assert ws.genie.created[0]["parent_path"] == "/Shared/smoke"


def test_smoke_genie_fails_when_the_sql_misses_a_table(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    role = _role(_message("SELECT * FROM pharma_demo.p1_smoke.product_smoke"))
    assert smoke.smoke_genie(make_ctx(GENIE_ENV, workspace=Workspace()), role) == 1
    assert (
        "RESULT FAIL: Genie answered, but its SQL does not reference both tables"
        in capsys.readouterr().out
    )


def test_smoke_genie_reports_a_failed_conversation(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    role = _role(OperationFailed("failed to reach COMPLETED, got FAILED"))
    assert smoke.smoke_genie(make_ctx(GENIE_ENV, workspace=Workspace()), role) == 1
    captured = capsys.readouterr()
    assert "The Genie call failed: failed to reach COMPLETED" in captured.err
    assert "Genie did not complete with SQL. Status: ERROR." in captured.out
    assert '"status": "ERROR"' in captured.out


def _assert_nothing_created(ws: Workspace) -> None:
    assert ws.statement_execution.statements == []
    assert ws.genie.tokens == []
    assert ws.genie.created == []
    assert ws.permissions.updates == []


def test_smoke_genie_needs_the_role_credentials_first(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {**GENIE_ENV, "PHARMA_DBX_SUPPLY_PLANNER_CLIENT_SECRET": ""}
    ws = Workspace()
    role = _role(_message(BOTH_TABLES))
    with pytest.raises(InfraConfigError) as caught:
        smoke.smoke_genie(make_ctx(env, workspace=ws), role)
    assert "Set PHARMA_DBX_SUPPLY_PLANNER_CLIENT_SECRET in" in str(caught.value)
    assert "CLIENT_ID" not in str(caught.value)
    assert role.calls == []
    _assert_nothing_created(ws)


def test_smoke_genie_names_both_missing_credentials(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {
        **GENIE_ENV,
        "GENIE_SMOKE_ROLE": "FIELD_SALES",
        "PHARMA_DBX_FIELD_SALES_CLIENT_ID": "",
        "PHARMA_DBX_FIELD_SALES_CLIENT_SECRET": "",
    }
    ws = Workspace()
    both = "PHARMA_DBX_FIELD_SALES_CLIENT_ID and PHARMA_DBX_FIELD_SALES_CLIENT_SECRET"
    with pytest.raises(InfraConfigError, match=both):
        smoke.smoke_genie(make_ctx(env, workspace=ws), _role(_message("")))
    _assert_nothing_created(ws)


def test_smoke_genie_needs_the_role_group_first(make_ctx) -> None:  # type: ignore[no-untyped-def]
    ws = Workspace(groups=FakeGroups(missing={"SUPPLY_PLANNER"}))
    role = _role(_message(BOTH_TABLES))
    with pytest.raises(InfraConfigError) as caught:
        smoke.smoke_genie(make_ctx(GENIE_ENV, workspace=ws), role)
    assert str(caught.value) == (
        "Group SUPPLY_PLANNER is not in the workspace. "
        "Run pharma-infra databricks principals create."
    )
    assert role.calls == []
    _assert_nothing_created(ws)


def test_smoke_genie_checks_the_role_group(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    ws = Workspace()
    role = _role(_message(BOTH_TABLES))
    assert smoke.smoke_genie(make_ctx(GENIE_ENV, workspace=ws), role) == 0
    assert ws.groups.filters == [('displayName eq "SUPPLY_PLANNER"', "id")]
    assert "+ groups list --filter 'displayName eq \"SUPPLY_PLANNER\"'" in (
        capsys.readouterr().err
    )


def test_smoke_genie_rejects_an_unknown_role(make_ctx) -> None:  # type: ignore[no-untyped-def]
    env = {**GENIE_ENV, "GENIE_SMOKE_ROLE": "NOBODY"}
    ws = Workspace()
    with pytest.raises(InfraConfigError, match="NOBODY is not a role"):
        smoke.smoke_genie(make_ctx(env, workspace=ws), _role(_message("")))
    _assert_nothing_created(ws)


def test_smoke_genie_dry_run_calls_nothing(make_ctx, capsys) -> None:  # type: ignore[no-untyped-def]
    def no_client(*args: str) -> Any:
        raise AssertionError("a dry run must not sign in")

    ctx = make_ctx({"DATABRICKS_WAREHOUSE_ID": "wh-1"}, dry_run=True)
    assert smoke.smoke_genie(ctx, no_client) == 0
    captured = capsys.readouterr()
    assert "[dry-run] Would ask: Run the Genie smoke test?" in captured.err
    assert "TO `SUPPLY_PLANNER`" in captured.err
    assert "+ genie list-spaces" in captured.err
    assert "+ genie create-space wh-1" in captured.err
    assert "+ permissions update genie <space-id>" in captured.err
    assert "+ genie start-conversation <space-id>" in captured.err
    assert "<dry-run>" in captured.out
    assert not ctx.log_dir.exists()


def test_smoke_genie_needs_the_warehouse(make_ctx) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(InfraError, match="DATABRICKS_WAREHOUSE_ID"):
        smoke.smoke_genie(make_ctx())


def test_genie_walk_matches_the_jq_filters() -> None:
    answer: dict[str, Any] = {
        "query": {"query": "outer"},
        "attachments": [
            {"query": {"query": "SELECT 1", "statement_id": "x"}},
            {"text": {"content": "first"}},
            {"query": {"query": 7}},
            {"nested": [{"text": {"content": "second"}}, {"text": "plain"}]},
            {"text": {"content": False}},
        ],
    }
    assert smoke.genie_sql(answer) == "outer\n---\nSELECT 1"
    assert smoke.genie_text(answer) == "first second"
    assert smoke.genie_status(answer) == "unknown"
    assert smoke.genie_status({"message": {"status": "FAILED"}}) == "FAILED"
    assert smoke.genie_status({"status": False, "message": {"status": "X"}}) == "X"
    assert smoke.genie_status({"status": "COMPLETED"}) == "COMPLETED"


def test_cli_parses_smoke_genie() -> None:
    args = cli.build_parser().parse_args(["databricks", "smoke-genie", "--dry-run"])
    assert (args.platform, args.command, args.dry_run) == (
        "databricks",
        "smoke-genie",
        True,
    )
