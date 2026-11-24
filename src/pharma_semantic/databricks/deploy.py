"""Apply a compiled deploy plan through a client.

Every step is safe to run again. SQL steps use CREATE OR REPLACE, IF NOT EXISTS,
COMMENT ON, SET TAG, or a DROP IF EXISTS before each ADD or SET. API steps
create the object, or update it when it already exists.

A data reload overwrites table and column comments and tags. Deploy therefore
runs the metadata phase on every run, after the build phase. ``--only metadata``
re-applies just that phase after a reload.

``DryRunClient`` prints each step and makes no calls. ``LiveClient`` applies the
steps through a ``databricks.sdk.WorkspaceClient``:

- SQL steps run on the ``WAREHOUSE_ID`` warehouse through the Statement
  Execution API. Deploy polls each statement until it ends.
- The Genie space, the Domains and their governed tags go through the typed
  SDK APIs. Each one is looked up first, then created or updated. A domain is
  built on an account-level governed tag (a tag policy). Every governed tag
  must exist before a ``SET TAG`` uses its key, so the metadata phase creates
  or updates the domain tag policies just before the ``domain_tags``
  statements. The knowledge phase then builds the Domains on them. The ABAC
  variant's governed tag takes the same path, at the
  start of its section.
- Pages have no SDK API. Deploy sends the plan's create call and, when the
  server says the page already exists, sends the same body to the update path.

Deploy stops at the first failed step and raises ``DeployError``.

Deploy never deletes. To tear the Domains down, delete each domain first with
``w.domains.delete_domain("domains/<domain_id>")``, then its governed tag with
``w.tag_policies.delete_tag_policy(<tag_key>)``. The deploy plan's
``tag_policies`` and ``domains`` steps list the ids and tag keys. After an
``--governance abac`` deploy, drop the ABAC policies, then delete the governed
tag listed in the first ``governance_abac`` step the same way.
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import logging
import re
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, TextIO

from databricks.sdk import WorkspaceClient
from databricks.sdk.common.types.fieldmask import FieldMask
from databricks.sdk.errors import (
    Aborted,
    DatabricksError,
    NotFound,
    PermissionDenied,
    ResourceConflict,
)
from databricks.sdk.service.domains import Domain
from databricks.sdk.service.sql import (
    ExecuteStatementRequestOnWaitTimeout,
    StatementResponse,
    StatementState,
)
from databricks.sdk.service.tags import TagPolicy, Value

from pharma_semantic.databricks.common import LAYER_CATALOG, CompileError
from pharma_semantic.databricks.compile import METADATA_SECTIONS
from pharma_semantic.databricks.pages import TAG_POLICY_PATH
from pharma_semantic.shared.errors import ConfigError
from pharma_settings.resources import DEFAULT_NAMES, same_workspace_path

log = logging.getLogger(__name__)

PHASES = ("build", "metadata", "knowledge")
GOVERNANCE_CHOICES = ("direct", "abac")
WAREHOUSE_VAR = "WAREHOUSE_ID"
GENIE_SPACE_VAR = "GENIE_SPACE_ID"
OPTIONAL_VARS = frozenset({GENIE_SPACE_VAR})
"""Placeholders that may stay unfilled in a live run. Deploy finds the space."""

_VAR = re.compile(r"\{\{([A-Z_]+)\}\}")
_WAITING = frozenset({StatementState.PENDING, StatementState.RUNNING})
_DOMAIN_FIELDS = frozenset(f.name for f in dataclasses.fields(Domain))
_DOMAIN_REQUIRED = frozenset(
    f.name
    for f in dataclasses.fields(Domain)
    if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING
)
_DOMAIN_SERVER_FIELDS = frozenset(
    {"create_time", "update_time", "effective_draft", "name", "domain_id"}
)
"""Domain fields a request body must not carry. ``domain_id`` goes in the query."""
_TAG_POLICY_FIELDS = frozenset(f.name for f in dataclasses.fields(TagPolicy))
_TAG_POLICY_SERVER_FIELDS = frozenset({"create_time", "update_time", "id"})
"""TagPolicy fields a request body must not carry."""


class DeployError(Exception):
    """A deploy step failed, or the deploy cannot start."""


class DeployConfigError(DeployError, ConfigError):
    """The deploy cannot start: a variable or the client config is missing."""


class DeployClient(Protocol):
    def execute_sql(self, section: str, sql: str) -> None: ...

    def call_api(
        self,
        section: str,
        method: str,
        path: str,
        body: dict[str, Any],
        update_method: str | None,
        update_path: str | None,
    ) -> None: ...


@dataclass
class DryRunClient:
    """Prints each step and records it. It makes no calls."""

    out: TextIO = field(default_factory=lambda: sys.stdout)
    steps: list[dict[str, Any]] = field(default_factory=list)

    def execute_sql(self, section: str, sql: str) -> None:
        self.steps.append({"kind": "sql", "section": section, "sql": sql})
        print(f"-- [{section}]\n{sql};\n", file=self.out)

    def call_api(
        self,
        section: str,
        method: str,
        path: str,
        body: dict[str, Any],
        update_method: str | None,
        update_path: str | None,
    ) -> None:
        self.steps.append(
            {
                "kind": "api",
                "section": section,
                "method": method,
                "path": path,
                "body": body,
                "update_method": update_method,
                "update_path": update_path,
            }
        )
        upsert = (
            f" ({update_method} {update_path} when it exists)" if update_method else ""
        )
        print(f"# [{section}] {method} {path}{upsert}", file=self.out)


def _sdk_message(action: str, exc: DatabricksError) -> str:
    code = f" [{exc.error_code}]" if exc.error_code else ""
    return f"{action} failed: {type(exc).__name__}{code}: {exc}"


@contextlib.contextmanager
def _sdk_errors(action: str) -> Iterator[None]:
    """Turn an SDK error into a ``DeployError`` that names the call."""
    try:
        yield
    except DatabricksError as exc:
        raise DeployError(_sdk_message(action, exc)) from exc


def _already_exists(exc: DatabricksError) -> bool:
    """A 409 or an ALREADY_EXISTS code. ``Aborted`` is a conflict of another kind."""
    return isinstance(exc, ResourceConflict) and not isinstance(exc, Aborted)


def require_warehouse(variables: dict[str, str]) -> str:
    warehouse = variables.get(WAREHOUSE_VAR, "")
    if not warehouse:
        raise DeployConfigError(
            f"live deploy needs --var {WAREHOUSE_VAR}=<warehouse id>"
        )
    return warehouse


def domain_request(body: dict[str, Any]) -> tuple[str, Domain]:
    """The domain id and the SDK ``Domain`` for a compiled domain body."""
    fields = dict(body)
    domain_id = fields.pop("domain_id", None)
    if not domain_id:
        raise DeployError("domain body has no domain_id")
    unknown = sorted(set(fields) - _DOMAIN_FIELDS)
    if unknown:
        raise DeployError(
            f"domain {domain_id}: fields not in the SDK Domain: {unknown}"
        )
    server = sorted(set(fields) & _DOMAIN_SERVER_FIELDS)
    if server:
        raise DeployError(f"domain {domain_id}: fields set by the server: {server}")
    missing = sorted(_DOMAIN_REQUIRED - set(fields))
    if missing:
        raise DeployError(f"domain {domain_id}: missing required fields {missing}")
    return domain_id, Domain(**fields)


def tag_policy_request(body: dict[str, Any]) -> TagPolicy:
    """The SDK ``TagPolicy`` for a compiled tag policy body. Its allowed
    ``values`` become SDK ``Value`` objects."""
    tag_key = body.get("tag_key")
    if not tag_key:
        raise DeployError("tag policy body has no tag_key")
    unknown = sorted(set(body) - _TAG_POLICY_FIELDS)
    if unknown:
        raise DeployError(
            f"tag policy {tag_key}: fields not in the SDK TagPolicy: {unknown}"
        )
    server = sorted(set(body) & _TAG_POLICY_SERVER_FIELDS)
    if server:
        raise DeployError(f"tag policy {tag_key}: fields set by the server: {server}")
    fields = dict(body)
    if "values" in fields:
        fields["values"] = [Value.from_dict(v) for v in fields["values"]]
    return TagPolicy(**fields)


@dataclass
class LiveClient:
    """Applies the steps to a workspace. ``workspace`` is a ``WorkspaceClient``.

    ``sleep`` and ``clock`` drive the statement polling, so tests can fake time.
    After a Genie step, ``genie_space_id`` holds the space id and
    ``genie_action`` says whether the space was created or updated.
    ``running_statement`` holds the id of the statement ``execute_sql`` is
    polling, so a Ctrl-C handler can cancel it with ``cancel_running``.
    """

    workspace: WorkspaceClient
    variables: dict[str, str]
    sleep: Callable[[float], None] = time.sleep
    clock: Callable[[], float] = time.monotonic
    poll_initial: float = 1.0
    poll_max: float = 10.0
    statement_timeout: float = 1800.0
    strict_genie_target: bool = False
    warehouse_id: str = field(init=False)
    genie_space_id: str | None = field(default=None, init=False)
    genie_action: str | None = field(default=None, init=False)
    running_statement: str | None = field(default=None, init=False)

    def __post_init__(self) -> None:
        self.warehouse_id = require_warehouse(self.variables)

    def execute_sql(self, section: str, sql: str) -> None:
        api = self.workspace.statement_execution
        self.running_statement = None
        with _sdk_errors("statement"):
            response = api.execute_statement(
                statement=sql,
                warehouse_id=self.warehouse_id,
                wait_timeout="50s",
                on_wait_timeout=ExecuteStatementRequestOnWaitTimeout.CONTINUE,
            )
            response = self._wait(response)
        self.running_statement = None
        status = response.status
        state = status.state if status else None
        if state == StatementState.SUCCEEDED:
            return
        message = "no message"
        sql_state = ""
        if status is not None:
            if status.error and status.error.message:
                message = status.error.message
            if status.sql_state:
                sql_state = f" (SQLSTATE {status.sql_state})"
        label = state.value if state else "no state"
        raise DeployError(f"statement {label}: {message}{sql_state}")

    def _wait(self, response: StatementResponse) -> StatementResponse:
        """Poll until the statement leaves PENDING and RUNNING."""
        api = self.workspace.statement_execution
        deadline = self.clock() + self.statement_timeout
        delay = self.poll_initial
        while response.status and response.status.state in _WAITING:
            statement_id = response.statement_id
            if statement_id is None:
                raise DeployError("statement is still running but has no id")
            self.running_statement = statement_id
            if self.clock() >= deadline:
                api.cancel_execution(statement_id)
                raise DeployError(
                    f"statement {statement_id} did not finish in "
                    f"{self.statement_timeout:.0f}s and was canceled"
                )
            self.sleep(delay)
            delay = min(delay * 2, self.poll_max)
            response = api.get_statement(statement_id)
        return response

    def cancel_running(self) -> None:
        """Cancel the statement ``execute_sql`` was polling when it stopped.

        A Ctrl-C stops the polling but leaves the statement running on the
        warehouse. A statement still in the first blocking call has no id yet,
        so there is nothing to cancel.
        """
        statement_id, self.running_statement = self.running_statement, None
        if statement_id is None:
            return
        with _sdk_errors("cancel"):
            self.workspace.statement_execution.cancel_execution(statement_id)

    def call_api(
        self,
        section: str,
        method: str,
        path: str,
        body: dict[str, Any],
        update_method: str | None,
        update_path: str | None,
    ) -> None:
        if path == TAG_POLICY_PATH:
            self._upsert_tag_policy(body)
            return
        match section:
            case "domains":
                self._upsert_domain(body)
            case "genie":
                self._upsert_genie(body)
            case _:
                self._rest(method, path, body, update_method, update_path)

    def _upsert_domain(self, body: dict[str, Any]) -> None:
        """Get the domain by id. Create it when it is missing, else update the
        fields that differ. A domain that already matches is left alone."""
        domain_id, domain = domain_request(body)
        name = f"domains/{domain_id}"
        api = self.workspace.domains
        try:
            existing = api.get_domain(name)
        except NotFound:
            with _sdk_errors(f"create domain {domain_id}"):
                api.create_domain(domain, domain_id=domain_id)
            return
        except DatabricksError as exc:
            raise DeployError(_sdk_message(f"get domain {domain_id}", exc)) from exc
        changed = sorted(
            key
            for key in body
            if key != "domain_id" and getattr(existing, key) != getattr(domain, key)
        )
        if changed:
            with _sdk_errors(f"update domain {domain_id}"):
                api.update_domain(name, domain, FieldMask(changed))

    def _get_tag_policy(self, tag_key: str) -> TagPolicy | None:
        """The governed tag, or None when it does not exist."""
        try:
            return self.workspace.tag_policies.get_tag_policy(tag_key)
        except NotFound:
            return None
        except DatabricksError as exc:
            raise DeployError(_sdk_message(f"get tag policy {tag_key}", exc)) from exc

    def _upsert_tag_policy(self, body: dict[str, Any]) -> None:
        """Get the governed tag by key. Create it when it is missing, else
        update the fields that differ. A tag that already matches is left alone.

        Governed tags are account level, so another workspace's deploy can
        create the tag between the lookup and the create. A create that fails
        because the tag already exists looks the tag up again and updates it.

        A description is documentation only. When the only difference is the
        description and the caller may not update the tag, deploy logs a warning
        and goes on. Any other difference, such as the allowed values, must be
        updated, so a refused update fails the step.
        """
        policy = tag_policy_request(body)
        tag_key = policy.tag_key
        api = self.workspace.tag_policies
        existing = self._get_tag_policy(tag_key)
        if existing is None:
            try:
                api.create_tag_policy(policy)
                return
            except DatabricksError as exc:
                if not _already_exists(exc):
                    raise DeployError(
                        _sdk_message(f"create tag policy {tag_key}", exc)
                    ) from exc
            existing = self._get_tag_policy(tag_key)
            if existing is None:
                raise DeployError(
                    f"tag policy {tag_key}: create said it exists, "
                    "but it cannot be found"
                )
        changed = sorted(
            key
            for key in body
            if key != "tag_key" and getattr(existing, key) != getattr(policy, key)
        )
        if not changed:
            return
        action = f"update tag policy {tag_key}"
        try:
            api.update_tag_policy(tag_key, policy, ",".join(changed))
        except PermissionDenied as exc:
            if changed != ["description"]:
                raise DeployError(_sdk_message(action, exc)) from exc
            log.warning(
                "%s. Only the description differs, so deploy goes on with "
                "the existing description.",
                _sdk_message(action, exc),
            )
        except DatabricksError as exc:
            raise DeployError(_sdk_message(action, exc)) from exc

    def _upsert_genie(self, body: dict[str, Any]) -> None:
        """Update the space named by ``GENIE_SPACE_ID``, or the one space with the
        same title and parent path. Create a space only when there is none."""
        api = self.workspace.genie
        title = body["title"]
        parent_path = body.get("parent_path")
        if parent_path == "{{PARENT_PATH}}":
            parent_path = self.variables.get("PARENT_PATH")
        with _sdk_errors("genie space"):
            space_id = self.variables.get(GENIE_SPACE_VAR) or self._find_space(
                title, parent_path
            )
            if space_id:
                if self.strict_genie_target:
                    self._verify_genie_target(space_id, title, parent_path)
                api.update_space(
                    space_id,
                    title=title,
                    description=body.get("description"),
                    serialized_space=body["serialized_space"],
                    warehouse_id=body["warehouse_id"],
                )
                self.genie_action = "updated"
            else:
                space = api.create_space(
                    body["warehouse_id"],
                    body["serialized_space"],
                    title=title,
                    description=body.get("description"),
                    parent_path=parent_path,
                )
                space_id = space.space_id
                self.genie_action = "created"
        self.genie_space_id = space_id

    def _verify_genie_target(
        self, space_id: str, title: str, parent_path: str | None
    ) -> None:
        """Check the selected space's metadata before updating it."""
        space = self.workspace.genie.get_space(space_id)
        if space.space_id != space_id:
            raise DeployError(
                f"Genie lookup for {space_id!r} returned ID {space.space_id!r}."
            )
        if space.title != title:
            raise DeployError(
                f"Genie space {space_id!r} has title {space.title!r}. "
                f"Expected {title!r}."
            )
        if not parent_path and title == DEFAULT_NAMES.genie_title:
            raise DeployError(
                f"Genie space {space_id!r} uses the default title {title!r}. "
                "Set GENIE_PARENT_PATH or pass --var PARENT_PATH=<folder> "
                "to verify its parent before updating."
            )
        if parent_path and (
            not space.parent_path
            or not same_workspace_path(space.parent_path, parent_path)
        ):
            raise DeployError(
                f"Cannot verify the configured parent {parent_path!r} for Genie "
                f"space {space_id!r}. Reported parent is {space.parent_path!r}."
            )

    def _find_space(self, title: str, parent_path: str | None) -> str | None:
        """Resolve a unique title and parent, or return None to create a space."""
        api = self.workspace.genie
        choose_id = f"Set PHARMA_GENIE_SPACE_ID or pass --var {GENIE_SPACE_VAR}=<id>."
        matches: list[str] = []
        token: str | None = None
        while True:
            page = api.list_spaces(page_token=token)
            for space in page.spaces or []:
                if space.title != title:
                    continue
                if self.strict_genie_target and not (space.parent_path and parent_path):
                    raise DeployError(
                        f"Cannot verify the parent for Genie space {space.space_id!r} "
                        f"titled {title!r}. {choose_id}"
                    )
                if space.parent_path and not same_workspace_path(
                    space.parent_path, parent_path or ""
                ):
                    continue
                if not space.space_id:
                    raise DeployError(
                        f"A Genie space titled {title!r} has no ID. {choose_id}"
                    )
                matches.append(space.space_id)
            token = page.next_page_token
            if not token:
                break
        if len(matches) > 1:
            raise DeployError(
                f"{len(matches)} Genie spaces are titled {title!r}: "
                f"{', '.join(matches)}. {choose_id}"
            )
        if matches and self.strict_genie_target and title == DEFAULT_NAMES.genie_title:
            raise DeployError(
                f"An existing Genie space uses the default title {title!r}. "
                f"{choose_id} To create a space, configure a deployment-specific title."
            )
        return matches[0] if matches else None

    def _rest(
        self,
        method: str,
        path: str,
        body: dict[str, Any],
        update_method: str | None,
        update_path: str | None,
    ) -> None:
        """Send the create call. When the object already exists, send the same body
        to the update path."""
        api = self.workspace.api_client
        try:
            api.do(method, path, body=body)
        except DatabricksError as exc:
            if not (update_method and update_path and _already_exists(exc)):
                raise DeployError(_sdk_message(f"{method} {path}", exc)) from exc
            with _sdk_errors(f"{update_method} {update_path}"):
                api.do(update_method, update_path, body=body)


def workspace_client(profile: str | None) -> WorkspaceClient:
    """Build the SDK client from a config profile, or from the environment."""
    try:
        return WorkspaceClient(profile=profile)
    except ValueError as exc:
        raise DeployConfigError(
            f"cannot configure the Databricks client: {exc}"
        ) from exc


def substitute(value: Any, variables: dict[str, str]) -> Any:
    """Replace ``{{NAME}}`` placeholders. Unknown names stay as they are."""
    match value:
        case str():
            return _VAR.sub(lambda m: variables.get(m.group(1), m.group(0)), value)
        case list():
            return [substitute(v, variables) for v in value]
        case dict():
            return {k: substitute(v, variables) for k, v in value.items()}
    return value


def unresolved(
    steps: list[tuple[int, dict[str, Any]]], variables: dict[str, str]
) -> list[str]:
    """Placeholders the steps use that ``variables`` does not fill."""
    names = {
        name
        for _, step in steps
        for name in _VAR.findall(json.dumps(substitute(step, variables)))
    }
    return sorted(names - OPTIONAL_VARS)


def check_live(
    steps: list[tuple[int, dict[str, Any]]], variables: dict[str, str]
) -> None:
    """Fail before any call when a live run lacks a variable it needs."""
    missing = set(unresolved(steps, variables))
    if variables.get(GENIE_SPACE_VAR):
        # The update request does not need a parent. Target validation checks it.
        missing.discard("PARENT_PATH")
    if not variables.get(WAREHOUSE_VAR):
        missing.add(WAREHOUSE_VAR)
    if missing:
        flags = " ".join(f"--var {name}=..." for name in sorted(missing))
        raise DeployConfigError(f"live deploy needs {flags}")


def select_steps(
    plan: dict[str, Any],
    governance: str = "direct",
    only: str | None = None,
    section: str | None = None,
    step: int | None = None,
) -> list[tuple[int, dict[str, Any]]]:
    """The plan steps to run, in order, with their index in ``plan["steps"]``.

    ``section`` keeps one section. ``step`` keeps the one step at that index.
    The filters combine.
    """
    if governance not in GOVERNANCE_CHOICES:
        raise CompileError(f"governance must be one of {GOVERNANCE_CHOICES}")
    if only is not None and only not in PHASES:
        raise CompileError(f"--only must be one of {PHASES}")
    all_steps = plan["steps"]
    if section is not None:
        sections = sorted({s["section"] for s in all_steps})
        if section not in sections:
            raise CompileError(f"--section must be one of {sections}")
    if step is not None and not 0 <= step < len(all_steps):
        raise CompileError(f"--step must be from 0 to {len(all_steps) - 1}")
    out = []
    for index, item in enumerate(all_steps):
        if item.get("variant", governance) != governance:
            continue
        if only is not None and item["phase"] != only:
            continue
        if section is not None and item["section"] != section:
            continue
        if step is not None and index != step:
            continue
        out.append((index, item))
    if not out:
        raise CompileError("no plan steps match the filters")
    return out


def describe(step: dict[str, Any]) -> str:
    """The first line of a SQL step, or the method and path of an API step."""
    if step["kind"] == "sql":
        lines = step["sql"].strip().splitlines()
        first = lines[0] if lines else ""
        return first if len(first) <= 120 else first[:117] + "..."
    return f"{step['method']} {step['path']}"


def run(
    plan: dict[str, Any],
    client: DeployClient,
    *,
    governance: str = "direct",
    only: str | None = None,
    section: str | None = None,
    step: int | None = None,
    variables: dict[str, str] | None = None,
    log: TextIO | None = None,
) -> int:
    """Run the selected steps through ``client`` and return how many ran.

    The run stops at the first failed step. Its ``DeployError`` names the step
    index, the section and the SQL first line or the API call.
    """
    steps = select_steps(plan, governance, only, section, step)
    variables = variables or {}
    for index, raw in steps:
        item = substitute(raw, variables)
        where = f"step {index} [{item['section']}] {describe(item)}"
        if log is not None:
            print(where, file=log, flush=True)
        try:
            if item["kind"] == "sql":
                client.execute_sql(item["section"], item["sql"])
            else:
                client.call_api(
                    item["section"],
                    item["method"],
                    item["path"],
                    item["body"],
                    item.get("update_method"),
                    item.get("update_path"),
                )
        except DeployError as exc:
            raise DeployError(f"{where}: {exc}") from exc
    return len(steps)


def load_plan(path: Path) -> dict[str, Any]:
    plan: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    sections = set(plan.get("metadata_sections", []))
    if sections != set(METADATA_SECTIONS):
        raise CompileError(f"{path}: metadata sections do not match this build")
    catalog = plan.get("catalog_prerequisite", LAYER_CATALOG)
    if catalog != LAYER_CATALOG and plan.get("metadata_scope") != catalog:
        raise CompileError(f"{path}: recompile to scope metadata to {catalog}")
    return plan


def parse_vars(items: list[str]) -> dict[str, str]:
    out = {}
    for item in items:
        key, sep, value = item.partition("=")
        if not sep or not key:
            raise CompileError(f"--var needs KEY=VALUE, got {item!r}")
        out[key] = value
    return out


__all__ = [
    "GENIE_SPACE_VAR",
    "GOVERNANCE_CHOICES",
    "PHASES",
    "WAREHOUSE_VAR",
    "DeployClient",
    "DeployConfigError",
    "DeployError",
    "DryRunClient",
    "LiveClient",
    "check_live",
    "describe",
    "domain_request",
    "load_plan",
    "parse_vars",
    "require_warehouse",
    "run",
    "select_steps",
    "substitute",
    "tag_policy_request",
    "unresolved",
    "workspace_client",
]
