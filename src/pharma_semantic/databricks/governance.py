"""UC governance for the shared policies.

- A ``mask`` policy becomes a column mask on each of its columns.
- An ``allow_only`` policy becomes a row filter on each of its tables that lets
  only the permitted role groups read rows.
- ``deny`` policies scoped by table status become certification tags. Purpose
  based ``deny`` policies stay in the knowledge, because UC cannot see purpose.

The masks, row filters and their functions are hand-written SQL in
``semantic/databricks/governance/``, with the default resource names.
``controls`` lists them from the policies. The default plan applies masks and
filters to the tables directly. The ABAC variant expresses the same two
controls as tag-matched policies. They match the governed tag, which the first
step of the ABAC section creates or updates. The tag is ``pharma_governance``
on the default catalog and is scoped on renamed catalogs. It allows only the
ids of the policies that become a column mask or a row filter.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from pharma_semantic.databricks import pages
from pharma_semantic.databricks.common import (
    TOOLS_SCHEMA,
    ApiCall,
    CompileError,
    Statement,
    scoped_metadata_id,
    slug,
    sql_str,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.shared.knowledge import Policy
from pharma_settings.resources import BENCHMARK_ROLES, DEFAULT_NAMES, ResourceNames

GOVERNANCE_DIR = Path(__file__).resolve().parents[3] / "semantic/databricks/governance"
"""The hand-written governance SQL, with the default resource names."""
ABAC_TAG_KEY = "pharma_governance"
ABAC_KINDS = frozenset({"column_mask", "row_filter"})
"""The control kinds that become an ABAC policy."""
_GROUP = re.compile(
    "|".join(re.escape(sql_str(DEFAULT_NAMES.group(r))) for r in BENCHMARK_ROLES)
)


@dataclass(frozen=True)
class Control:
    """One compiled UC control and the policy it enforces."""

    policy: str
    kind: str
    """``column_mask``, ``row_filter``, ``certification`` or ``knowledge_only``."""
    target: str
    function: str | None
    detail: str


def _mask_fn(policy: Policy) -> str:
    return f"{TOOLS_SCHEMA}.gov_mask_{slug(policy.id)}"


def _filter_fn(policy: Policy) -> str:
    return f"{TOOLS_SCHEMA}.gov_filter_{slug(policy.id)}"


def controls(ctx: BuildContext) -> list[Control]:
    out: list[Control] = []
    for p in ctx.kb.policies:
        if p.effect == "mask":
            for ref in p.columns:
                table, column = uc_column(ref)
                out.append(
                    Control(p.id, "column_mask", f"{table}.{column}", _mask_fn(p), "")
                )
        elif p.effect == "allow_only":
            if not p.permits_roles:
                raise CompileError(f"{p.id}: allow_only without permits_roles")
            for table in p.tables:
                out.append(
                    Control(
                        p.id,
                        "row_filter",
                        uc_table(table),
                        _filter_fn(p),
                        f"Rows visible only to {', '.join(p.permits_roles)}.",
                    )
                )
        elif p.table_status:
            out.append(
                Control(
                    p.id,
                    "certification",
                    ", ".join(p.table_status),
                    None,
                    "Deprecated and sandbox tables carry the deprecated "
                    "certification tag. The Genie space leaves them out.",
                )
            )
        else:
            why = (
                f"Purpose based ({', '.join(p.purposes)}). UC cannot see purpose."
                if p.tables
                else "Agent limits are enforced by the harness."
            )
            out.append(Control(p.id, "knowledge_only", ", ".join(p.tables), None, why))
    return out


def _read(name: str, resources: ResourceNames) -> list[str]:
    """The statements of one hand-written file, with the names of ``resources``.

    Comment lines are dropped, and a statement ends at a ``;`` that ends a line.
    The role groups go in last, so a group name that holds a default catalog
    name or the tag key stays as it is.
    """
    text = (GOVERNANCE_DIR / name).read_text(encoding="utf-8")
    body = "\n".join(line for line in text.splitlines() if not line.startswith("--"))
    tag_key = scoped_metadata_id(
        ABAC_TAG_KEY, resources.semantic_catalog, separator="_"
    )
    groups = {
        sql_str(DEFAULT_NAMES.group(r)): sql_str(resources.group(r))
        for r in BENCHMARK_ROLES
    }
    sql = resources.physical(body.replace(ABAC_TAG_KEY, tag_key))
    sql = _GROUP.sub(lambda match: groups[match[0]], sql)
    return [s.strip() for s in re.split(r";\s*$", sql, flags=re.MULTILINE) if s.strip()]


def function_statements(resources: ResourceNames) -> list[Statement]:
    """The mask and filter functions. Both variants use them."""
    return [
        Statement("governance", sql)
        for sql in _read("40_governance.sql", resources)
        if sql.startswith("CREATE ")
    ]


def direct_statements(resources: ResourceNames) -> list[Statement]:
    """Masks and row filters set on each table. This is the default variant.

    Each control is dropped first. ``DROP MASK`` and ``DROP ROW FILTER`` succeed
    when nothing is set, so the pair is safe to re-run after a data reload.
    """
    return [
        Statement("governance_direct", sql)
        for sql in _read("40_governance.sql", resources)
        if not sql.startswith("CREATE ")
    ]


def abac_values(ctx: BuildContext) -> tuple[str, ...]:
    """The values of ``pharma_governance``: one per policy id that becomes a
    column mask or a row filter, in the order of ``controls``."""
    return tuple(
        dict.fromkeys(slug(c.policy) for c in controls(ctx) if c.kind in ABAC_KINDS)
    )


def abac_tag_policy(
    ctx: BuildContext, resources: ResourceNames = DEFAULT_NAMES
) -> ApiCall:
    """Create or update the governed tag that the ABAC policies match.

    It allows the values of ``abac_values``, the ones that
    ``abac_statements`` sets. It goes first in the ABAC section."""
    return pages.tag_policy_call(
        "governance_abac",
        scoped_metadata_id(ABAC_TAG_KEY, resources.semantic_catalog, separator="_"),
        "The shared policy that a Unity Catalog ABAC policy enforces on the "
        "tagged table or column.",
        abac_values(ctx),
    )


def abac_statements(resources: ResourceNames) -> list[Statement]:
    """The same controls as ABAC policies on each schema, matched by a governed tag.

    The governed tag and functions must exist before these statements run.
    The tag allows one value per column mask or row filter policy id.
    """
    return [
        Statement("governance_abac", sql)
        for sql in _read("41_governance_abac.sql", resources)
    ]
