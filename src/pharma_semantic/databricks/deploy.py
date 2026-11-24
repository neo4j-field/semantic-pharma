"""Apply a compiled deploy plan through a client.

Every step is safe to run again. SQL steps use CREATE OR REPLACE, IF NOT EXISTS,
COMMENT ON, SET TAG, or a DROP IF EXISTS before each ADD or SET. API steps
create the object, or update it when it already exists.

A data reload overwrites table and column comments and tags. Deploy therefore
runs the metadata phase on every run, after the build phase. ``--only metadata``
re-applies just that phase after a reload.

Only the dry run client exists. The live client is a stub until G3.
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

PHASES = ("build", "metadata", "knowledge")
GOVERNANCE_CHOICES = ("direct", "abac")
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


class LiveClient:
    """Placeholder for the workspace client. Deploying is out of scope before G3."""

    def execute_sql(self, section: str, sql: str) -> None:
        raise NotImplementedError("live deploy is not built; use --dry-run")

    def call_api(
        self,
        section: str,
        method: str,
        path: str,
        body: dict[str, Any],
        update_method: str | None,
        update_path: str | None,
    ) -> None:
        raise NotImplementedError("live deploy is not built; use --dry-run")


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


def select_steps(
    plan: dict[str, Any], governance: str = "direct", only: str | None = None
) -> list[dict[str, Any]]:
    """The plan steps to run, in order, for one governance variant and phase."""
    if governance not in GOVERNANCE_CHOICES:
        raise CompileError(f"governance must be one of {GOVERNANCE_CHOICES}")
    if only is not None and only not in PHASES:
        raise CompileError(f"--only must be one of {PHASES}")
    steps = []
    for step in plan["steps"]:
        if step.get("variant", governance) != governance:
            continue
        if only is not None and step["phase"] != only:
            continue
        steps.append(step)
    return steps


def run(
    plan: dict[str, Any],
    client: DeployClient,
    *,
    governance: str = "direct",
    only: str | None = None,
    variables: dict[str, str] | None = None,
) -> int:
    """Run the selected steps through ``client`` and return how many ran."""
    steps = select_steps(plan, governance, only)
    variables = variables or {}
    for step in steps:
        step = substitute(step, variables)
        if step["kind"] == "sql":
            client.execute_sql(step["section"], step["sql"])
        else:
            client.call_api(
                step["section"],
                step["method"],
                step["path"],
                step["body"],
                step.get("update_method"),
                step.get("update_path"),
            )
    return len(steps)


def load_plan(path: Path) -> dict[str, Any]:
    plan: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    sections = set(plan.get("metadata_sections", []))
    if sections != set(METADATA_SECTIONS):
        raise CompileError(f"{path}: metadata sections do not match this build")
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
    "GOVERNANCE_CHOICES",
    "PHASES",
    "DeployClient",
    "DryRunClient",
    "LiveClient",
    "load_plan",
    "parse_vars",
    "run",
    "select_steps",
    "substitute",
]
