"""Check that Databricks accepts the layer's functions and metric views.

The DuckDB tests run the function bodies, but some SQL fails only in Unity
Catalog. ``pharma-dbx validate`` creates each function and metric view of the
deploy plan in a scratch schema and reports every statement the server rejects.

- **Scratch schema:** Validate creates ``<layer catalog>.validate_<hex>`` with a
  random suffix. It uses ``CREATE SCHEMA`` without ``IF NOT EXISTS``, so it never
  takes over a schema it did not create.
- **Rewrite:** Only the name after ``CREATE [OR REPLACE] FUNCTION`` or
  ``CREATE [OR REPLACE] VIEW`` changes. The catalog and schema become the
  scratch schema and the object keeps its own name, because a function body
  qualifies its inputs with that name (``check_policy.role``). The body stays
  as it is, so it still reads the real ``pharma_semantic.ref`` tables and the
  data catalogs. Nothing is created in the layer's real schemas.
- **Name resolution:** Every table, view and function a body reads is fully
  qualified, and deploy runs each statement with no default catalog or schema.
  A scratch copy therefore reads the same objects as the deployed one.
- **Errors:** A rejected statement does not stop the run. Validate tries every
  statement and returns each failure with its step index, section and object.
- **Cleanup:** The scratch schema is dropped with ``CASCADE`` in a ``finally``,
  so it goes on success, on failure and on Ctrl-C.
- **Ctrl-C:** A Ctrl-C first cancels the statement the warehouse is running,
  through the Statement Execution API. Then the schema is dropped and the
  interrupt goes on to the caller.

The caller needs ``USE CATALOG`` and ``CREATE SCHEMA`` on the layer catalog, the
same reads as deploy, and a warehouse that runs metric views.
"""

from __future__ import annotations

import re
import secrets
import sys
from dataclasses import dataclass, field
from typing import Any, Protocol, TextIO, runtime_checkable

from pharma_semantic.databricks import deploy
from pharma_semantic.databricks.common import LAYER_CATALOG, sql_str

SECTION = "validate"
"""The section the scratch schema statements run under."""
SCRATCH_PREFIX = "validate_"

_PART = r"(?:`(?:[^`]|``)+`|[A-Za-z_][A-Za-z0-9_]*)"
_CREATE = re.compile(
    r"\A\s*CREATE\s+(?:OR\s+REPLACE\s+)?(?P<kind>FUNCTION|VIEW)\s+"
    r"(?:IF\s+NOT\s+EXISTS\s+)?",
    re.IGNORECASE,
)
_QUALIFIED = re.compile(rf"{_PART}(?:\s*\.\s*{_PART})*")
_METRICS = re.compile(r"\s+WITH\s+METRICS\b", re.IGNORECASE)


class ValidateError(deploy.DeployError):
    """A plan step cannot be placed in the scratch schema."""


@dataclass(frozen=True)
class Target:
    """One plan step that creates a function or a metric view."""

    index: int
    section: str
    kind: str
    """``function`` or ``metric view``."""
    name: str
    """The object's ``catalog.schema.name`` in the plan."""
    sql: str
    """The statement with only its target name moved into the scratch schema."""

    @property
    def short(self) -> str:
        """The object's own name, the same in the plan and the scratch schema."""
        parts: list[str] = re.findall(_PART, self.name)
        return parts[-1]

    @property
    def where(self) -> str:
        return f"step {self.index} [{self.section}] {self.kind} {self.name}"


@dataclass(frozen=True)
class Failure:
    target: Target
    message: str

    def __str__(self) -> str:
        return f"{self.target.where}: {self.message}"


@dataclass
class Result:
    schema: str
    targets: list[Target]
    failures: list[Failure] = field(default_factory=list)
    cleanup_error: str | None = None

    @property
    def ok(self) -> bool:
        return not self.failures and self.cleanup_error is None


def scratch_schema(catalog: str, suffix: str | None = None) -> str:
    """``<catalog>.validate_<suffix>``. The suffix defaults to 8 random hex digits."""
    return f"{catalog}.{SCRATCH_PREFIX}{suffix or secrets.token_hex(4)}"


def plan_catalog(plan: dict[str, Any]) -> str:
    """The layer catalog the plan deploys to."""
    catalog: str = plan.get("catalog_prerequisite") or LAYER_CATALOG
    return catalog


def retarget(sql: str, schema: str) -> tuple[str, str, str] | None:
    """Move the object a CREATE statement makes into ``schema``.

    Returns the kind, the plan's ``catalog.schema.name`` and the rewritten
    statement, or None when ``sql`` creates neither a function nor a metric
    view. Only the target name changes: the text before and after it is kept
    byte for byte, so the same name later in the body is left alone.
    """
    create = _CREATE.match(sql)
    if create is None:
        return None
    name = _QUALIFIED.match(sql, create.end())
    if create.group("kind").upper() == "FUNCTION":
        kind = "function"
    elif name is not None and _METRICS.match(sql, name.end()):
        kind = "metric view"
    else:
        return None
    parts: list[str] = re.findall(_PART, name.group(0)) if name is not None else []
    if name is None or len(parts) != 3:
        raise ValidateError(
            f"cannot move into a scratch schema, the {kind} name is not "
            f"catalog.schema.name: {deploy.describe({'kind': 'sql', 'sql': sql})}"
        )
    renamed = f"{schema}.{parts[2]}"
    return kind, ".".join(parts), sql[: name.start()] + renamed + sql[name.end() :]


def targets(
    plan: dict[str, Any],
    schema: str,
    governance: str = "direct",
    variables: dict[str, str] | None = None,
) -> list[Target]:
    """The plan's function and metric view steps, moved into ``schema``.

    The steps are those a deploy with ``governance`` runs, with ``variables``
    filled in, in plan order.
    """
    out: list[Target] = []
    for index, raw in deploy.select_steps(plan, governance=governance):
        if raw["kind"] != "sql":
            continue
        step = deploy.substitute(raw, variables or {})
        moved = retarget(step["sql"], schema)
        if moved is not None:
            kind, name, sql = moved
            out.append(Target(index, step["section"], kind, name, sql))
    short = [t.short.strip("`").lower() for t in out]
    clashes = sorted({s for s in short if short.count(s) > 1})
    if clashes:
        raise ValidateError(
            f"more than one plan step creates {', '.join(clashes)}, so they "
            "cannot share one scratch schema"
        )
    if not out:
        raise ValidateError("the plan has no function or metric view to validate")
    return out


def as_steps(found: list[Target]) -> list[tuple[int, dict[str, Any]]]:
    """``found`` in the shape ``deploy.check_live`` reads."""
    return [
        (t.index, {"kind": "sql", "section": t.section, "sql": t.sql}) for t in found
    ]


def create_schema_sql(schema: str) -> str:
    comment = sql_str("Scratch schema for pharma-dbx validate. Safe to drop.")
    return f"CREATE SCHEMA {schema} COMMENT {comment}"


def drop_schema_sql(schema: str) -> str:
    return f"DROP SCHEMA IF EXISTS {schema} CASCADE"


@runtime_checkable
class Cancels(Protocol):
    """A client that can cancel the statement it is running, as LiveClient can."""

    def cancel_running(self) -> None: ...


def _cancel(client: deploy.DeployClient, log: TextIO) -> None:
    """Cancel the running statement after a Ctrl-C, so the drop does not wait."""
    if not isinstance(client, Cancels):
        return
    try:
        client.cancel_running()
    except deploy.DeployError as exc:
        # The drop still runs. A statement left running ends on its own.
        print(f"validate: could not cancel the statement: {exc}", file=log, flush=True)


def _drop(client: deploy.DeployClient, schema: str, log: TextIO) -> str | None:
    """Drop the scratch schema. Returns the error, or None when it is gone."""
    try:
        client.execute_sql(SECTION, drop_schema_sql(schema))
    except deploy.DeployError as exc:
        message = f"could not drop {schema}: {exc}. Run: {drop_schema_sql(schema)}"
        print(f"validate: {message}", file=log, flush=True)
        return message
    return None


def run(
    client: deploy.DeployClient,
    schema: str,
    found: list[Target],
    *,
    log: TextIO | None = None,
) -> Result:
    """Create every target in ``schema``, then drop the schema.

    A statement the server rejects becomes a ``Failure`` and the run goes on.
    The schema is dropped in a ``finally``, so a Ctrl-C drops it too. A Ctrl-C
    cancels the running statement before the drop. A schema the server refuses
    to create may belong to someone else, so it is not dropped.
    """
    log = log if log is not None else sys.stderr
    result = Result(schema, found)
    print(f"create {schema}", file=log, flush=True)
    try:
        client.execute_sql(SECTION, create_schema_sql(schema))
    except deploy.DeployError as exc:
        raise ValidateError(f"cannot create {schema}: {exc}") from exc
    except KeyboardInterrupt:
        # The server may have created the schema before the interrupt.
        _cancel(client, log)
        _drop(client, schema, log)
        raise
    try:
        for target in found:
            print(target.where, file=log, flush=True)
            try:
                client.execute_sql(target.section, target.sql)
            except deploy.DeployError as exc:
                result.failures.append(Failure(target, str(exc)))
                print(f"  FAILED: {exc}", file=log, flush=True)
    except KeyboardInterrupt:
        _cancel(client, log)
        raise
    finally:
        print(f"drop {schema}", file=log, flush=True)
        result.cleanup_error = _drop(client, schema, log)
    return result


def report(result: Result, out: TextIO) -> None:
    """Print each failure with its step and object, then a summary line."""
    for failure in result.failures:
        print(f"FAILED {failure}", file=out)
    if result.cleanup_error is not None:
        print(f"FAILED cleanup: {result.cleanup_error}", file=out)
    total = len(result.targets)
    if result.failures:
        print(
            f"validate: {len(result.failures)} of {total} statements failed",
            file=out,
        )
    else:
        print(f"validate: all {total} statements passed", file=out)


__all__ = [
    "SCRATCH_PREFIX",
    "SECTION",
    "Failure",
    "Result",
    "Target",
    "ValidateError",
    "as_steps",
    "create_schema_sql",
    "drop_schema_sql",
    "plan_catalog",
    "report",
    "retarget",
    "run",
    "scratch_schema",
    "targets",
]
