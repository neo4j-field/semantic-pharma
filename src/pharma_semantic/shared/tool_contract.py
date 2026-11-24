"""Contract C3: the JSON envelope every agent tool returns.

Every tool, for every arm, takes a JSON object and returns ``ToolResult.to_dict()``:
a ``result``, an optional ``error`` and a ``meta`` block that records the
platform, latency, rows returned and every SQL statement executed.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

ROW_LIMIT = 200
TIMEOUT_S = 60


class Platform(StrEnum):
    DATABRICKS = "databricks"
    FABRIC = "fabric"


BASE_TOOLS: tuple[str, ...] = ("list_tables", "describe_table", "run_sql")
ARM_N_TOOLS: tuple[str, ...] = (
    "get_context",
    "trace_supply_exposure",
    "get_lead_times",
    "get_reference",
    "check_policy",
)
ARM_D_FIXED_TOOLS: tuple[str, ...] = ("genie_ask", "uc_describe")


def utc_timestamp() -> str:
    """The C3 timestamp format: ISO 8601 in UTC with milliseconds."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class SqlStatement:
    """One SQL statement a tool executed.

    ``principal`` and ``started_at`` let the auditor match the statement to
    ``system.query.history``.
    """

    platform: Platform
    sql: str
    rows_returned: int | None = None
    error: str | None = None
    principal: str | None = None
    started_at: str | None = None


@dataclass
class ToolMeta:
    platform: Platform | None = None
    latency_s: float = 0.0
    rows_returned: int | None = None
    truncated: bool = False
    sql: list[SqlStatement] = field(default_factory=list)


@dataclass
class ToolResult:
    result: Any
    meta: ToolMeta = field(default_factory=ToolMeta)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        payload = asdict(self)
        if self.error is None:
            del payload["error"]
        return payload
