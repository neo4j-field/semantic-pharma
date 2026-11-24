"""The live deploy client against a fake WorkspaceClient. No test uses the network."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from databricks.sdk.errors import (
    AlreadyExists,
    DatabricksError,
    NotFound,
    PermissionDenied,
)
from databricks.sdk.service.dashboards import GenieListSpacesResponse, GenieSpace
from databricks.sdk.service.domains import Domain
from databricks.sdk.service.sql import (
    ExecuteStatementRequestOnWaitTimeout,
    ServiceError,
    StatementResponse,
    StatementState,
    StatementStatus,
)
from databricks.sdk.service.tags import TagPolicy, Value

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.cli import main
from pharma_semantic.databricks.common import CompileError
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

WH = "wh-123"
PAGES = "/api/2.0/knowledge/pages"


@dataclass
class FakeStatements:
    """Each statement runs ``polls`` times before it ends. A statement that
    contains ``fail_on`` ends FAILED."""

    polls: int = 0
    fail_on: str | None = None
    executed: list[dict[str, Any]] = field(default_factory=list)
    gets: list[str] = field(default_factory=list)
    canceled: list[str] = field(default_factory=list)
    _left: dict[str, int] = field(default_factory=dict)
    _sql: dict[str, str] = field(default_factory=dict)

    def execute_statement(self, **kwargs: Any) -> StatementResponse:
        self.executed.append(kwargs)
        sid = f"st{len(self.executed)}"
        self._left[sid] = self.polls
        self._sql[sid] = kwargs["statement"]
        return self._response(sid)

    def get_statement(self, statement_id: str) -> StatementResponse:
        self.gets.append(statement_id)
        return self._response(statement_id)

    def cancel_execution(self, statement_id: str) -> None:
        self.canceled.append(statement_id)

    def _response(self, sid: str) -> StatementResponse:
        if self._left[sid] > 0:
            self._left[sid] -= 1
            status = StatementStatus(state=StatementState.RUNNING)
        elif self.fail_on and self.fail_on in self._sql[sid]:
            status = StatementStatus(
                state=StatementState.FAILED,
                error=ServiceError(message="[TABLE_OR_VIEW_NOT_FOUND] no such table"),
                sql_state="42P01",
            )
        else:
            status = StatementStatus(state=StatementState.SUCCEEDED)
        return StatementResponse(statement_id=sid, status=status)


@dataclass
class FakeGenie:
    """``pages`` is the list_spaces result, one inner list per page."""

    pages: list[list[GenieSpace]] = field(default_factory=lambda: [[]])
    created: list[dict[str, Any]] = field(default_factory=list)
    updated: list[dict[str, Any]] = field(default_factory=list)
    listed: list[str | None] = field(default_factory=list)
    details: dict[str, GenieSpace] = field(default_factory=dict)
    fetched: list[str] = field(default_factory=list)

    def get_space(self, space_id: str) -> GenieSpace:
        self.fetched.append(space_id)
        if space_id not in self.details:
            raise NotFound(f"Genie space {space_id} not found")
        return self.details[space_id]

    def list_spaces(
        self, *, page_size: int | None = None, page_token: str | None = None
    ) -> GenieListSpacesResponse:
        self.listed.append(page_token)
        i = int(page_token or 0)
        token = str(i + 1) if i + 1 < len(self.pages) else None
        return GenieListSpacesResponse(spaces=self.pages[i], next_page_token=token)

    def create_space(
        self, warehouse_id: str, serialized_space: str, **kwargs: Any
    ) -> GenieSpace:
        self.created.append(
            {"warehouse_id": warehouse_id, "serialized_space": serialized_space}
            | kwargs
        )
        return GenieSpace(space_id="new-space", title=kwargs["title"])

    def update_space(self, space_id: str, **kwargs: Any) -> GenieSpace:
        self.updated.append({"space_id": space_id} | kwargs)
        return GenieSpace(space_id=space_id, title=kwargs["title"])


@dataclass
class FakeDomains:
    existing: dict[str, Domain] = field(default_factory=dict)
    created: list[tuple[str | None, Domain]] = field(default_factory=list)
    updated: list[tuple[str, Domain, list[str]]] = field(default_factory=list)

    def get_domain(self, name: str) -> Domain:
        if name not in self.existing:
            raise NotFound(f"{name} not found", error_code="NOT_FOUND")
        return self.existing[name]

    def create_domain(self, domain: Domain, *, domain_id: str | None = None) -> Domain:
        self.created.append((domain_id, domain))
        return domain

    def update_domain(self, name: str, domain: Domain, update_mask: Any) -> Domain:
        self.updated.append((name, domain, list(update_mask.paths)))
        return domain


@dataclass
class FakeTagPolicies:
    existing: dict[str, TagPolicy] = field(default_factory=dict)
    created: list[TagPolicy] = field(default_factory=list)
    updated: list[tuple[str, TagPolicy, str]] = field(default_factory=list)

    def get_tag_policy(self, tag_key: str) -> TagPolicy:
        if tag_key not in self.existing:
            raise NotFound(f"{tag_key} not found", error_code="NOT_FOUND")
        return self.existing[tag_key]

    def create_tag_policy(self, tag_policy: TagPolicy) -> TagPolicy:
        self.created.append(tag_policy)
        return tag_policy

    def update_tag_policy(
        self, tag_key: str, tag_policy: TagPolicy, update_mask: str
    ) -> TagPolicy:
        self.updated.append((tag_key, tag_policy, update_mask))
        return tag_policy


@dataclass
class FakeApiClient:
    """Pages: a POST of a name that exists raises AlreadyExists. ``fail`` is
    raised by every call."""

    existing: set[str] = field(default_factory=set)
    fail: DatabricksError | None = None
    calls: list[tuple[str, str, dict[str, Any] | None]] = field(default_factory=list)

    def do(
        self, method: str, path: str, body: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        self.calls.append((method, path, body))
        if self.fail is not None:
            raise self.fail
        if method == "POST" and path == PAGES and body is not None:
            if body["name"] in self.existing:
                raise AlreadyExists("page already exists", error_code="ALREADY_EXISTS")
            self.existing.add(body["name"])
        return {}


@dataclass
class FakeWorkspace:
    statement_execution: FakeStatements = field(default_factory=FakeStatements)
    genie: FakeGenie = field(default_factory=FakeGenie)
    domains: FakeDomains = field(default_factory=FakeDomains)
    tag_policies: FakeTagPolicies = field(default_factory=FakeTagPolicies)
    api_client: FakeApiClient = field(default_factory=FakeApiClient)
    config: Any = field(
        default_factory=lambda: SimpleNamespace(host="https://fake.databricks")
    )

    def call_count(self) -> int:
        return (
            len(self.statement_execution.executed)
            + len(self.genie.listed)
            + len(self.genie.fetched)
            + len(self.genie.created)
            + len(self.genie.updated)
            + len(self.domains.created)
            + len(self.domains.updated)
            + len(self.tag_policies.created)
            + len(self.tag_policies.updated)
            + len(self.api_client.calls)
        )


@dataclass
class FakeTime:
    now: float = 0.0
    sleeps: list[float] = field(default_factory=list)

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds

    def clock(self) -> float:
        return self.now


def _client(
    workspace: FakeWorkspace, time: FakeTime | None = None, **variables: str
) -> deploy.LiveClient:
    time = time or FakeTime()
    return deploy.LiveClient(
        workspace,  # type: ignore[arg-type]
        {"WAREHOUSE_ID": WH} | variables,
        sleep=time.sleep,
        clock=time.clock,
    )


def _sql_plan(*statements: str) -> dict[str, Any]:
    return {
        "steps": [
            {"kind": "sql", "section": "schemas", "phase": "build", "sql": s}
            for s in statements
        ]
    }


def _index(plan: dict[str, Any], section: str) -> int:
    return next(i for i, s in enumerate(plan["steps"]) if s["section"] == section)


def _genie_body(parent: str = "/Users/me") -> dict[str, Any]:
    return {
        "title": "Pharma semantic layer",
        "description": "d",
        "warehouse_id": WH,
        "parent_path": parent,
        "serialized_space": '{"version": 2}',
    }


def _call_genie(client: deploy.LiveClient, body: dict[str, Any]) -> None:
    client.call_api(
        "genie",
        "POST",
        "/api/2.0/genie/spaces",
        body,
        "PATCH",
        "/api/2.0/genie/spaces/{{GENIE_SPACE_ID}}",
    )


def _call_domain(client: deploy.LiveClient, body: dict[str, Any]) -> None:
    client.call_api(
        "domains",
        "POST",
        "/api/2.0/domains",
        body,
        "PATCH",
        f"/api/2.0/domains/{body['domain_id']}",
    )


def _call_tag_policy(client: deploy.LiveClient, body: dict[str, Any]) -> None:
    client.call_api(
        "tag_policies",
        "POST",
        "/api/2.1/tag-policies",
        body,
        "PATCH",
        f"/api/2.1/tag-policies/{body['tag_key']}",
    )


def _call_page(client: deploy.LiveClient, name: str) -> None:
    client.call_api(
        "pages",
        "POST",
        PAGES,
        {"name": name, "state": "DRAFT"},
        "PATCH",
        f"/api/2.0/knowledge/{name}",
    )


# SQL


def test_sql_succeeds_after_polling_with_bounded_backoff() -> None:
    ws = FakeWorkspace(statement_execution=FakeStatements(polls=6))
    time = FakeTime()
    _client(ws, time).execute_sql("schemas", "CREATE SCHEMA IF NOT EXISTS x")
    call = ws.statement_execution.executed[0]
    assert call["warehouse_id"] == WH
    assert call["wait_timeout"] == "50s"
    assert call["on_wait_timeout"] is ExecuteStatementRequestOnWaitTimeout.CONTINUE
    assert ws.statement_execution.gets == ["st1"] * 6
    assert time.sleeps == [1.0, 2.0, 4.0, 8.0, 10.0, 10.0]


def test_sql_that_never_ends_is_canceled() -> None:
    ws = FakeWorkspace(statement_execution=FakeStatements(polls=10_000))
    client = _client(ws)
    client.statement_timeout = 60.0
    with pytest.raises(deploy.DeployError, match="did not finish in 60s"):
        client.execute_sql("schemas", "SELECT 1")
    assert ws.statement_execution.canceled == ["st1"]


def test_sql_failure_names_the_step_and_the_server_message() -> None:
    ws = FakeWorkspace(statement_execution=FakeStatements(polls=1, fail_on="bad"))
    plan = _sql_plan("SELECT 1", "COMMENT ON TABLE bad IS 'x'\n-- second line")
    with pytest.raises(deploy.DeployError) as err:
        deploy.run(plan, _client(ws))
    message = str(err.value)
    assert message.startswith("step 1 [schemas] COMMENT ON TABLE bad IS 'x':")
    assert "second line" not in message
    assert "FAILED" in message
    assert "TABLE_OR_VIEW_NOT_FOUND" in message
    assert "42P01" in message


def test_sdk_error_is_chained_into_a_deploy_error() -> None:
    ws = FakeWorkspace()

    def boom(**kwargs: Any) -> StatementResponse:
        raise PermissionDenied("no USE on warehouse", error_code="PERMISSION_DENIED")

    ws.statement_execution.execute_statement = boom  # type: ignore[method-assign]
    with pytest.raises(deploy.DeployError) as err:
        deploy.run(_sql_plan("SELECT 1"), _client(ws))
    assert "step 0 [schemas] SELECT 1" in str(err.value)
    assert "PermissionDenied" in str(err.value)
    assert isinstance(err.value.__cause__, deploy.DeployError)
    assert isinstance(err.value.__cause__.__cause__, PermissionDenied)


def test_deploy_stops_at_the_first_failed_step() -> None:
    ws = FakeWorkspace(statement_execution=FakeStatements(fail_on="bad"))
    plan = _sql_plan("SELECT 1", "SELECT bad", "SELECT 3")
    with pytest.raises(deploy.DeployError, match="step 1"):
        deploy.run(plan, _client(ws))
    assert [c["statement"] for c in ws.statement_execution.executed] == [
        "SELECT 1",
        "SELECT bad",
    ]


def test_missing_warehouse_fails_before_any_call() -> None:
    ws = FakeWorkspace()
    with pytest.raises(deploy.DeployError, match="WAREHOUSE_ID"):
        deploy.LiveClient(ws, {})  # type: ignore[arg-type]
    with pytest.raises(deploy.DeployError, match="WAREHOUSE_ID"):
        deploy.LiveClient(ws, {"WAREHOUSE_ID": ""})  # type: ignore[arg-type]
    assert ws.call_count() == 0


# Genie


def test_genie_is_created_when_no_space_matches() -> None:
    other = GenieSpace(space_id="x", title="Another space")
    ws = FakeWorkspace(genie=FakeGenie(pages=[[other]]))
    client = _client(ws)
    _call_genie(client, _genie_body())
    assert ws.genie.updated == []
    assert ws.genie.created == [
        {
            "warehouse_id": WH,
            "serialized_space": '{"version": 2}',
            "title": "Pharma semantic layer",
            "description": "d",
            "parent_path": "/Users/me",
        }
    ]
    assert (client.genie_space_id, client.genie_action) == ("new-space", "created")


def test_genie_space_id_variable_updates_that_space() -> None:
    ws = FakeWorkspace()
    client = _client(ws, GENIE_SPACE_ID="given")
    _call_genie(client, _genie_body())
    assert ws.genie.listed == []
    assert ws.genie.created == []
    [update] = ws.genie.updated
    assert update["space_id"] == "given"
    assert update["serialized_space"] == '{"version": 2}'
    assert update["warehouse_id"] == WH
    assert (client.genie_space_id, client.genie_action) == ("given", "updated")


def test_genie_space_found_by_title_and_path_is_updated() -> None:
    title = "Pharma semantic layer"
    pages = [
        [
            GenieSpace(space_id="a", title="Other"),
            GenieSpace(space_id="b", title=title, parent_path="/Users/someone"),
        ],
        [GenieSpace(space_id="c", title=title, parent_path="/Workspace/Users/me/")],
    ]
    ws = FakeWorkspace(genie=FakeGenie(pages=pages))
    client = _client(ws)
    _call_genie(client, _genie_body())
    assert ws.genie.listed == [None, "1"]
    assert [u["space_id"] for u in ws.genie.updated] == ["c"]
    assert ws.genie.created == []
    assert client.genie_space_id == "c"


def test_default_genie_deploy_accepts_a_single_title_without_listed_parent() -> None:
    existing = GenieSpace(space_id="default-space", title=DEFAULT_NAMES.genie_title)
    ws = FakeWorkspace(genie=FakeGenie(pages=[[existing]]))
    _call_genie(_client(ws), _genie_body())
    assert [call["space_id"] for call in ws.genie.updated] == ["default-space"]
    assert ws.genie.created == []


def test_two_spaces_with_the_title_need_an_explicit_id() -> None:
    title = "Pharma semantic layer"
    spaces = [GenieSpace(space_id=i, title=title) for i in ("a", "b")]
    ws = FakeWorkspace(genie=FakeGenie(pages=[spaces]))
    with pytest.raises(deploy.DeployError, match="GENIE_SPACE_ID"):
        _call_genie(_client(ws), _genie_body())
    assert ws.genie.created == ws.genie.updated == []


# Domains


def _domain_body(description: str = "Weekly demand.") -> dict[str, Any]:
    return {
        "domain_id": "commercial-demand",
        "tag_key": "pharma_domain_commercial_demand",
        "description": description,
    }


def test_domain_is_created_when_missing() -> None:
    ws = FakeWorkspace()
    _call_domain(_client(ws), _domain_body())
    [(domain_id, domain)] = ws.domains.created
    assert domain_id == "commercial-demand"
    assert domain == Domain(
        tag_key="pharma_domain_commercial_demand", description="Weekly demand."
    )
    assert ws.domains.updated == []


def test_domain_is_updated_with_a_mask_of_changed_fields() -> None:
    existing = Domain(
        tag_key="pharma_domain_commercial_demand",
        description="Old text.",
        name="domains/commercial-demand",
        domain_id="commercial-demand",
    )
    ws = FakeWorkspace(
        domains=FakeDomains(existing={"domains/commercial-demand": existing})
    )
    _call_domain(_client(ws), _domain_body())
    assert ws.domains.created == []
    [(name, domain, mask)] = ws.domains.updated
    assert name == "domains/commercial-demand"
    assert domain.description == "Weekly demand."
    assert mask == ["description"]


def test_domain_that_matches_is_left_alone() -> None:
    existing = Domain(
        tag_key="pharma_domain_commercial_demand", description="Weekly demand."
    )
    ws = FakeWorkspace(
        domains=FakeDomains(existing={"domains/commercial-demand": existing})
    )
    _call_domain(_client(ws), _domain_body())
    assert ws.domains.created == ws.domains.updated == []


def test_domain_body_must_fit_the_sdk_type() -> None:
    with pytest.raises(deploy.DeployError, match="not in the SDK Domain"):
        deploy.domain_request(_domain_body() | {"display_name": "x"})
    with pytest.raises(deploy.DeployError, match="set by the server"):
        deploy.domain_request(_domain_body() | {"name": "commercial-demand"})
    body = _domain_body()
    del body["tag_key"]
    with pytest.raises(deploy.DeployError, match="tag_key"):
        deploy.domain_request(body)


def test_compiled_domain_bodies_fit_the_sdk_type(plan: dict[str, Any]) -> None:
    bodies = [s["body"] for s in plan["steps"] if s["section"] == "domains"]
    assert bodies
    for body in bodies:
        domain_id, domain = deploy.domain_request(body)
        assert domain.tag_key == f"pharma_domain_{domain_id.replace('-', '_')}"


# Governed tags (tag policies)

TAG = "pharma_domain_commercial_demand"


def _tag_body(description: str = "Membership in the domain.") -> dict[str, Any]:
    return {"tag_key": TAG, "description": description}


def test_tag_policy_is_created_when_missing() -> None:
    ws = FakeWorkspace()
    _call_tag_policy(_client(ws), _tag_body())
    assert ws.tag_policies.created == [
        TagPolicy(tag_key=TAG, description="Membership in the domain.")
    ]
    assert ws.tag_policies.created[0].values is None
    assert ws.tag_policies.updated == []


def test_tag_policy_that_exists_gets_its_description_updated() -> None:
    existing = TagPolicy(tag_key=TAG, description="Old text.", id="tp-1")
    ws = FakeWorkspace(tag_policies=FakeTagPolicies(existing={TAG: existing}))
    _call_tag_policy(_client(ws), _tag_body())
    assert ws.tag_policies.created == []
    [(tag_key, policy, mask)] = ws.tag_policies.updated
    assert tag_key == TAG
    assert policy.description == "Membership in the domain."
    assert mask == "description"


def test_tag_policy_that_matches_is_left_alone() -> None:
    existing = TagPolicy(
        tag_key=TAG, description="Membership in the domain.", id="tp-1"
    )
    ws = FakeWorkspace(tag_policies=FakeTagPolicies(existing={TAG: existing}))
    _call_tag_policy(_client(ws), _tag_body())
    assert ws.tag_policies.created == ws.tag_policies.updated == []


def test_tag_policy_get_error_other_than_not_found_stops() -> None:
    class Denied(FakeTagPolicies):
        def get_tag_policy(self, tag_key: str) -> TagPolicy:
            raise PermissionDenied("no account admin", error_code="PERMISSION_DENIED")

    ws = FakeWorkspace(tag_policies=Denied())
    with pytest.raises(deploy.DeployError, match=f"get tag policy {TAG}"):
        _call_tag_policy(_client(ws), _tag_body())
    assert ws.tag_policies.created == []


class RacedTags(FakeTagPolicies):
    """Another workspace creates the tag between the lookup and the create."""

    def __init__(self, other: TagPolicy | None) -> None:
        super().__init__()
        self.other = other

    def create_tag_policy(self, tag_policy: TagPolicy) -> TagPolicy:
        if self.other is not None:
            self.existing[tag_policy.tag_key] = self.other
        raise AlreadyExists("tag policy exists", error_code="ALREADY_EXISTS")


def test_tag_policy_created_by_another_deploy_is_looked_up_and_updated() -> None:
    other = TagPolicy(tag_key=TAG, description="Other text.", id="tp-1")
    ws = FakeWorkspace(tag_policies=RacedTags(other))
    _call_tag_policy(_client(ws), _tag_body())
    [(tag_key, policy, mask)] = ws.tag_policies.updated
    assert tag_key == TAG
    assert policy.description == "Membership in the domain."
    assert mask == "description"


def test_tag_policy_that_exists_but_cannot_be_found_stops() -> None:
    ws = FakeWorkspace(tag_policies=RacedTags(None))
    with pytest.raises(deploy.DeployError, match="cannot be found"):
        _call_tag_policy(_client(ws), _tag_body())
    assert ws.tag_policies.updated == []


def test_tag_policy_create_error_other_than_exists_stops() -> None:
    class Denied(FakeTagPolicies):
        def create_tag_policy(self, tag_policy: TagPolicy) -> TagPolicy:
            raise PermissionDenied("no account admin", error_code="PERMISSION_DENIED")

    ws = FakeWorkspace(tag_policies=Denied())
    with pytest.raises(deploy.DeployError, match=f"create tag policy {TAG}"):
        _call_tag_policy(_client(ws), _tag_body())
    assert ws.tag_policies.updated == []


class DeniedUpdate(FakeTagPolicies):
    def update_tag_policy(
        self, tag_key: str, tag_policy: TagPolicy, update_mask: str
    ) -> TagPolicy:
        super().update_tag_policy(tag_key, tag_policy, update_mask)
        raise PermissionDenied("not the tag owner", error_code="PERMISSION_DENIED")


def test_refused_description_only_update_warns_and_goes_on(
    caplog: pytest.LogCaptureFixture,
) -> None:
    existing = TagPolicy(tag_key=TAG, description="Old text.", id="tp-1")
    ws = FakeWorkspace(tag_policies=DeniedUpdate(existing={TAG: existing}))
    with caplog.at_level("WARNING", logger=deploy.__name__):
        _call_tag_policy(_client(ws), _tag_body())
    [(_, _, mask)] = ws.tag_policies.updated
    assert mask == "description"
    [record] = caplog.records
    assert record.levelname == "WARNING"
    assert f"update tag policy {TAG}" in record.getMessage()
    assert "Only the description differs" in record.getMessage()


@pytest.mark.parametrize("description", ["Membership in the domain.", "Old text."])
def test_refused_update_of_the_allowed_values_stops(description: str) -> None:
    existing = TagPolicy(
        tag_key=TAG, description=description, values=[Value(name="a")], id="tp-1"
    )
    ws = FakeWorkspace(tag_policies=DeniedUpdate(existing={TAG: existing}))
    body = _tag_body() | {"values": [{"name": "a"}, {"name": "b"}]}
    with pytest.raises(deploy.DeployError, match=f"update tag policy {TAG}"):
        _call_tag_policy(_client(ws), body)
    [(_, _, mask)] = ws.tag_policies.updated
    assert "values" in mask.split(",")


def test_tag_policy_body_must_fit_the_sdk_type() -> None:
    with pytest.raises(deploy.DeployError, match="not in the SDK TagPolicy"):
        deploy.tag_policy_request(_tag_body() | {"domain_id": "x"})
    with pytest.raises(deploy.DeployError, match="set by the server"):
        deploy.tag_policy_request(_tag_body() | {"id": "tp-1"})
    with pytest.raises(deploy.DeployError, match="no tag_key"):
        deploy.tag_policy_request({"description": "d"})


def test_compiled_tag_policies_come_before_their_domains(
    plan: dict[str, Any],
) -> None:
    steps = plan["steps"]
    tags = [i for i, s in enumerate(steps) if s["section"] == "tag_policies"]
    domains = [i for i, s in enumerate(steps) if s["section"] == "domains"]
    assert tags
    assert max(tags) < min(domains)
    assert {steps[i]["phase"] for i in tags} == {"metadata"}
    domain_keys = [steps[i]["body"]["tag_key"] for i in domains]
    tag_keys = [deploy.tag_policy_request(steps[i]["body"]).tag_key for i in tags]
    assert tag_keys == domain_keys
    assert len(set(tag_keys)) == len(tag_keys)
    for i in tags:
        body = steps[i]["body"]
        assert set(body) == {"tag_key", "description"}
        assert body["description"]


def test_live_plan_creates_each_tag_before_its_domain(plan: dict[str, Any]) -> None:
    order: list[str] = []

    class Tags(FakeTagPolicies):
        def create_tag_policy(self, tag_policy: TagPolicy) -> TagPolicy:
            order.append(f"tag {tag_policy.tag_key}")
            return super().create_tag_policy(tag_policy)

    class Domains(FakeDomains):
        def create_domain(
            self, domain: Domain, *, domain_id: str | None = None
        ) -> Domain:
            assert f"tag {domain.tag_key}" in order, domain.tag_key
            order.append(f"domain {domain.tag_key}")
            return super().create_domain(domain, domain_id=domain_id)

    ws = FakeWorkspace(tag_policies=Tags(), domains=Domains())
    knowledge = {
        "steps": [
            s for s in plan["steps"] if s["section"] in {"tag_policies", "domains"}
        ]
    }
    assert deploy.run(knowledge, _client(ws)) == 14
    assert len(ws.tag_policies.created) == len(ws.domains.created) == 7


def test_abac_governed_tag_upsert_is_idempotent(plan: dict[str, Any]) -> None:
    index = _index(plan, "governance_abac")
    ws = FakeWorkspace()
    client = _client(ws)
    assert deploy.run(plan, client, governance="abac", step=index) == 1
    [created] = ws.tag_policies.created
    names = [v["name"] for v in plan["steps"][index]["body"]["values"]]
    assert created.tag_key == "pharma_governance"
    assert created.values == [Value(name=n) for n in names]
    assert ws.api_client.calls == []

    ws.tag_policies.existing[created.tag_key] = replace(created, id="tp-1")
    deploy.run(plan, client, governance="abac", step=index)
    assert len(ws.tag_policies.created) == 1
    assert ws.tag_policies.updated == []

    assert created.values is not None
    stale = replace(created, id="tp-1", values=created.values[:-1])
    ws.tag_policies.existing[created.tag_key] = stale
    deploy.run(plan, client, governance="abac", step=index)
    [(tag_key, policy, mask)] = ws.tag_policies.updated
    assert tag_key == "pharma_governance"
    assert mask == "values"
    assert policy.values == created.values


# Pages


def test_page_is_created_then_updated_on_the_next_run() -> None:
    ws = FakeWorkspace()
    client = _client(ws)
    _call_page(client, "account")
    _call_page(client, "account")
    body = {"name": "account", "state": "DRAFT"}
    assert ws.api_client.calls == [
        ("POST", PAGES, body),
        ("POST", PAGES, body),
        ("PATCH", "/api/2.0/knowledge/account", body),
    ]


def test_page_error_other_than_exists_is_not_retried_as_update() -> None:
    ws = FakeWorkspace(
        api_client=FakeApiClient(fail=PermissionDenied("nope", error_code="DENIED"))
    )
    with pytest.raises(deploy.DeployError, match=r"POST /api/2\.0/knowledge/pages"):
        _call_page(_client(ws), "account")
    assert len(ws.api_client.calls) == 1


def test_publish_step_without_update_path_is_one_call() -> None:
    ws = FakeWorkspace()
    path = "/api/2.0/knowledge/account"
    _client(ws).call_api("pages", "PATCH", path, {"state": "PUBLISHED"}, None, None)
    assert ws.api_client.calls == [("PATCH", path, {"state": "PUBLISHED"})]


# Filters and preflight


def test_section_and_step_filters(plan: dict[str, Any]) -> None:
    domains = deploy.select_steps(plan, section="domains")
    assert len(domains) == 7
    assert {s["section"] for _, s in domains} == {"domains"}
    index = _index(plan, "pages")
    assert deploy.select_steps(plan, step=index) == [(index, plan["steps"][index])]
    abac = _index(plan, "governance_abac")
    with pytest.raises(CompileError, match="no plan steps"):
        deploy.select_steps(plan, step=abac)
    with pytest.raises(CompileError, match=r"--section"):
        deploy.select_steps(plan, section="nothing")
    with pytest.raises(CompileError, match=r"--step"):
        deploy.select_steps(plan, step=len(plan["steps"]))


def test_live_preflight_lists_missing_variables(plan: dict[str, Any]) -> None:
    pages = deploy.select_steps(plan, section="pages")
    with pytest.raises(deploy.DeployError) as err:
        deploy.check_live(pages, {})
    assert "--var PAGE_OWNER_ID=" in str(err.value)
    assert "--var WAREHOUSE_ID=" in str(err.value)
    genie = deploy.select_steps(plan, section="genie")
    deploy.check_live(genie, {"WAREHOUSE_ID": WH, "PARENT_PATH": "/Users/me"})


# CLI


@pytest.fixture
def fake_workspace(monkeypatch: pytest.MonkeyPatch) -> FakeWorkspace:
    ws = FakeWorkspace()
    profiles: list[str | None] = []

    def factory(profile: str | None) -> FakeWorkspace:
        profiles.append(profile)
        return ws

    monkeypatch.setattr(deploy, "workspace_client", factory)
    ws.profiles = profiles  # type: ignore[attr-defined]
    return ws


def test_cli_missing_warehouse_fails_before_the_client_is_built(
    compiled: Path, fake_workspace: FakeWorkspace, capsys: pytest.CaptureFixture[str]
) -> None:
    code = main(["deploy", "--plan", str(compiled / "deploy_plan.json")])
    assert code == 2
    assert "WAREHOUSE_ID" in capsys.readouterr().err
    assert fake_workspace.profiles == []  # type: ignore[attr-defined]
    assert fake_workspace.call_count() == 0


def test_cli_bad_input_exits_config(
    compiled: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = str(compiled / "deploy_plan.json")
    assert main(["deploy", "--plan", plan, "--dry-run", "--var", "NOEQUALS"]) == 2
    assert "--var needs KEY=VALUE" in capsys.readouterr().err
    assert main(["deploy", "--plan", plan + ".missing", "--dry-run"]) == 2


def test_cli_exits_non_zero_on_a_failed_step(
    compiled: Path, fake_workspace: FakeWorkspace, capsys: pytest.CaptureFixture[str]
) -> None:
    fake_workspace.statement_execution.fail_on = "CREATE SCHEMA"
    plan = str(compiled / "deploy_plan.json")
    argv = ["deploy", "--plan", plan, "--var", f"WAREHOUSE_ID={WH}"]
    code = main([*argv, "--step", "0", "--profile", "dev"])
    assert code == 1
    captured = capsys.readouterr()
    assert "host=https://fake.databricks" in captured.out
    assert f"warehouse={WH}" in captured.out
    assert "steps=1" in captured.out
    assert "pharma-dbx: step 0 [schemas] CREATE SCHEMA" in captured.err
    assert fake_workspace.profiles == ["dev"]  # type: ignore[attr-defined]
    assert len(fake_workspace.statement_execution.executed) == 1


def test_cli_prints_the_genie_space_id(
    compiled: Path, fake_workspace: FakeWorkspace, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = str(compiled / "deploy_plan.json")
    code = main(
        [
            "deploy",
            "--plan",
            plan,
            "--section",
            "genie",
            "--var",
            f"WAREHOUSE_ID={WH}",
            "--var",
            "PARENT_PATH=/Users/me",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "phase=all section=genie steps=1" in out
    assert "Genie space created: new-space" in out
    assert "--var GENIE_SPACE_ID=new-space" in out
    [created] = fake_workspace.genie.created
    assert json.loads(created["serialized_space"])["version"] == 2


@pytest.mark.parametrize("override", [None, "cli-space"])
def test_cli_genie_uses_configured_space_id(
    compiled: Path,
    fake_workspace: FakeWorkspace,
    monkeypatch: pytest.MonkeyPatch,
    override: str | None,
) -> None:
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", WH)
    monkeypatch.delenv("GENIE_PARENT_PATH", raising=False)
    monkeypatch.setenv("PHARMA_GENIE_SPACE_ID", "configured-space")
    plan_path = str(compiled / "deploy_plan.json")
    args = ["deploy", "--plan", plan_path, "--section", "genie"]
    if override:
        args.extend(["--var", f"GENIE_SPACE_ID={override}"])
    assert main(args) == 0
    assert fake_workspace.genie.listed == []
    assert fake_workspace.genie.fetched == []
    assert fake_workspace.genie.created == []
    assert [call["space_id"] for call in fake_workspace.genie.updated] == [
        override or "configured-space"
    ]


def _renamed_genie_plan(
    plan: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, title: str
) -> Path:
    settings = {
        "PHARMA_DBX_SEMANTIC_CATALOG": "pilot_layer",
        "PHARMA_GENIE_SPACE_TITLE": title,
    }
    for key, value in settings.items():
        monkeypatch.setenv(key, value)
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", WH)
    genie = plan["steps"][_index(plan, "genie")]
    renamed_plan = {
        **plan,
        "resource_names": ResourceNames.from_env(settings).compiled_settings(),
        "steps": [{**genie, "body": {**genie["body"], "title": title}}],
    }
    path = tmp_path / "renamed_plan.json"
    path.write_text(json.dumps(renamed_plan))
    return path


@pytest.mark.parametrize(
    ("title", "listed_parent", "expected_action"),
    [
        (DEFAULT_NAMES.genie_title, None, "refused"),
        (DEFAULT_NAMES.genie_title, "/Users/me", "refused"),
        ("Pilot Genie", None, "refused"),
        ("Pilot Genie", "/Workspace/Users/me/", "updated"),
        (DEFAULT_NAMES.genie_title, "/Users/someone", "created"),
    ],
)
def test_cli_renamed_deploy_checks_implicit_genie_target(
    plan: dict[str, Any],
    tmp_path: Path,
    fake_workspace: FakeWorkspace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    title: str,
    listed_parent: str | None,
    expected_action: str,
) -> None:
    path = _renamed_genie_plan(plan, tmp_path, monkeypatch, title)
    monkeypatch.setenv("GENIE_PARENT_PATH", "/Users/me")
    monkeypatch.delenv("PHARMA_GENIE_SPACE_ID", raising=False)
    listed = GenieSpace(space_id="listed", title=title, parent_path=listed_parent)
    fake_workspace.genie.pages = [[listed]]
    fake_workspace.genie.details["listed"] = listed

    code = main(["deploy", "--plan", str(path), "--section", "genie"])

    if expected_action == "refused":
        assert code != 0
        assert "GENIE_SPACE_ID" in capsys.readouterr().err
        assert fake_workspace.genie.created == fake_workspace.genie.updated == []
    else:
        assert code == 0
        assert f"Genie space {expected_action}" in capsys.readouterr().out
        assert len(fake_workspace.genie.created) == int(expected_action == "created")
        if expected_action == "updated":
            assert fake_workspace.genie.fetched == ["listed"]
            assert [call["space_id"] for call in fake_workspace.genie.updated] == [
                "listed"
            ]
        else:
            assert fake_workspace.genie.updated == []


@pytest.mark.parametrize(
    ("title", "parent", "actual_title", "actual_parent", "error"),
    [
        ("Pilot Genie", "/pilot", DEFAULT_NAMES.genie_title, "/main", "title"),
        ("Pilot Genie", "/pilot", "Pilot Genie", "/main", "parent"),
        ("Pilot Genie", "/pilot", "Pilot Genie", None, "parent"),
        (
            DEFAULT_NAMES.genie_title,
            None,
            DEFAULT_NAMES.genie_title,
            "/main",
            "default title",
        ),
        (
            DEFAULT_NAMES.genie_title,
            "/pilot",
            DEFAULT_NAMES.genie_title,
            "/Workspace/pilot/",
            None,
        ),
        ("Pilot Genie", None, "Pilot Genie", None, None),
        ("Pilot Genie", "/pilot", None, None, "not found"),
    ],
)
def test_cli_renamed_deploy_verifies_configured_genie_id(
    plan: dict[str, Any],
    tmp_path: Path,
    fake_workspace: FakeWorkspace,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    title: str,
    parent: str | None,
    actual_title: str | None,
    actual_parent: str | None,
    error: str | None,
) -> None:
    path = _renamed_genie_plan(plan, tmp_path, monkeypatch, title)
    monkeypatch.setenv("PHARMA_GENIE_SPACE_ID", "configured-space")
    if parent:
        monkeypatch.setenv("GENIE_PARENT_PATH", parent)
    else:
        monkeypatch.delenv("GENIE_PARENT_PATH", raising=False)
    if actual_title:
        fake_workspace.genie.details["configured-space"] = GenieSpace(
            space_id="configured-space", title=actual_title, parent_path=actual_parent
        )

    code = main(["deploy", "--plan", str(path), "--section", "genie"])

    assert fake_workspace.genie.fetched == ["configured-space"]
    assert fake_workspace.genie.listed == fake_workspace.genie.created == []
    if error:
        assert code == 1
        assert error in capsys.readouterr().err
        assert fake_workspace.genie.updated == []
    else:
        assert code == 0
        assert [call["space_id"] for call in fake_workspace.genie.updated] == [
            "configured-space"
        ]


def test_cli_dry_run_honours_the_step_filter(
    plan: dict[str, Any], compiled: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    index = _index(plan, "domains")
    path = str(compiled / "deploy_plan.json")
    assert main(["deploy", "--dry-run", "--plan", path, "--step", str(index)]) == 0
    captured = capsys.readouterr()
    assert captured.out.strip() == "# [domains] POST /api/2.0/domains " + (
        f"(PATCH {plan['steps'][index]['update_path']} when it exists)"
    )
    assert "# 1 steps" in captured.err
