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

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, TextIO

from pharma_semantic.databricks.common import CompileError
from pharma_semantic.databricks.compile import METADATA_SECTIONS
from pharma_semantic.databricks.deploy_scope import check_metadata_scope
from pharma_semantic.shared.knowledge import REPO_KNOWLEDGE_DIR

from .deploy_live import (
    GENIE_SPACE_VAR,
    WAREHOUSE_VAR,
    DeployConfigError,
    DeployError,
    LiveClient,
    domain_request,
    require_warehouse,
    tag_policy_request,
    workspace_client,
)
from .deploy_live import (
    log as log,
)

PHASES = ("build", "metadata", "knowledge")
GOVERNANCE_CHOICES = ("direct", "abac")


OPTIONAL_VARS = frozenset({GENIE_SPACE_VAR})
"""Placeholders that may stay unfilled in a live run. Deploy finds the space."""

_VAR = re.compile(r"\{\{([A-Z_]+)\}\}")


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
    knowledge: Path = REPO_KNOWLEDGE_DIR,
) -> int:
    """Run the selected steps through ``client`` and return how many ran.

    Validate renamed metadata against the compiling knowledge before selection.
    The run stops at the first failed step. Its ``DeployError`` names the step
    index, the section and the SQL first line or the API call.
    """
    check_metadata_scope(plan, knowledge, "Deploy plan")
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


def load_plan(path: Path, *, knowledge: Path = REPO_KNOWLEDGE_DIR) -> dict[str, Any]:
    plan: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    sections = set(plan.get("metadata_sections", []))
    if sections != set(METADATA_SECTIONS):
        raise CompileError(f"{path}: metadata sections do not match this build")
    check_metadata_scope(plan, knowledge, str(path))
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
