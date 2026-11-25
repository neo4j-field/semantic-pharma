"""UC governance compiled from the shared policies.

- A ``mask`` policy becomes a column mask on each of its columns.
- An ``allow_only`` policy becomes a row filter on each of its tables that lets
  only the permitted role groups read rows.
- ``deny`` policies scoped by table status become certification tags. Purpose
  based ``deny`` policies stay in the knowledge, because UC cannot see purpose.

The default plan applies masks and filters to the tables directly. The ABAC
variant expresses the same two controls as tag-matched policies. They match the
governed tag, which the first step of the ABAC section creates or updates. The
tag is ``pharma_governance`` on the default catalog and is scoped on renamed
catalogs. It allows only the ids of the policies that become a column mask or
a row filter.
"""

from __future__ import annotations

from dataclasses import dataclass

from pharma_semantic.databricks import pages
from pharma_semantic.databricks.common import (
    TOOLS_SCHEMA,
    ApiCall,
    CompileError,
    Statement,
    ident,
    scoped_metadata_id,
    slug,
    sql_str,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.shared.knowledge import Policy
from pharma_settings.resources import DEFAULT_NAMES, ResourceNames

MASK_VALUE = "***MASKED***"
ABAC_TAG_KEY = "pharma_governance"
ABAC_PRINCIPAL = "account users"
ABAC_KINDS = frozenset({"column_mask", "row_filter"})
"""The control kinds that become an ABAC policy."""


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


def _group_check(roles: tuple[str, ...], resources: ResourceNames) -> str:
    return " OR ".join(
        f"is_account_group_member({sql_str(resources.group(role))})" for role in roles
    )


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


def _column_type(ctx: BuildContext, ref: str) -> str:
    resolved = ctx.catalog.resolve(ref)
    if resolved is None or resolved.column is None:
        raise CompileError(f"column {ref} is not in the manifest")
    return resolved.column.type.upper()


def function_statements(
    ctx: BuildContext, resources: ResourceNames = DEFAULT_NAMES
) -> list[Statement]:
    """The mask and filter functions. Both variants use them."""
    statements: list[Statement] = []
    for p in ctx.kb.policies:
        if p.effect == "mask":
            types = {_column_type(ctx, ref) for ref in p.columns}
            if len(types) != 1:
                raise CompileError(f"{p.id}: masked columns differ in type")
            col_type = types.pop()
            value = sql_str(MASK_VALUE) if col_type == "STRING" else "NULL"
            statements.append(
                Statement(
                    "governance",
                    resources.physical(
                        f"CREATE OR REPLACE FUNCTION {_mask_fn(p)}(val {col_type})\n"
                        f"RETURNS {col_type}\n"
                        f"COMMENT {sql_str(f'{p.id}: {p.text}')}\n"
                        f"RETURN {value}"
                    ),
                )
            )
        elif p.effect == "allow_only":
            definition = resources.physical(
                f"CREATE OR REPLACE FUNCTION {_filter_fn(p)}()\n"
                "RETURNS BOOLEAN\n"
                f"COMMENT {sql_str(f'{p.id}: {p.text}')}\n"
            )
            statements.append(
                Statement(
                    "governance",
                    definition + f"RETURN {_group_check(p.permits_roles, resources)}",
                )
            )
    return statements


def direct_statements(ctx: BuildContext) -> list[Statement]:
    """Masks and row filters set on each table. This is the default variant.

    Each control is dropped first. ``DROP MASK`` and ``DROP ROW FILTER`` succeed
    when nothing is set, so the pair is safe to re-run after a data reload.
    """
    statements: list[Statement] = []
    for c in controls(ctx):
        if c.kind == "column_mask":
            table, _, column = c.target.rpartition(".")
            statements.append(
                Statement(
                    "governance_direct",
                    f"ALTER TABLE {table} ALTER COLUMN {ident(column)} DROP MASK",
                )
            )
            statements.append(
                Statement(
                    "governance_direct",
                    f"ALTER TABLE {table} ALTER COLUMN {ident(column)} "
                    f"SET MASK {c.function}",
                )
            )
        elif c.kind == "row_filter":
            statements.append(
                Statement(
                    "governance_direct", f"ALTER TABLE {c.target} DROP ROW FILTER"
                )
            )
            statements.append(
                Statement(
                    "governance_direct",
                    f"ALTER TABLE {c.target} SET ROW FILTER {c.function} ON ()",
                )
            )
    return statements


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


def abac_statements(
    ctx: BuildContext, resources: ResourceNames = DEFAULT_NAMES
) -> list[Statement]:
    """The same controls as ABAC policies on each schema, matched by a governed tag.

    The governed tag and functions must exist before these statements run.
    The tag allows one value per column mask or row filter policy id.
    """
    tag_key = scoped_metadata_id(
        ABAC_TAG_KEY, resources.semantic_catalog, separator="_"
    )
    statements: list[Statement] = []
    for c in controls(ctx):
        value = slug(c.policy)
        name = f"{value}_{c.kind}"
        if c.kind == "column_mask":
            table, _, column = c.target.rpartition(".")
            schema = table.rsplit(".", 1)[0]
            statements.append(
                Statement(
                    "governance_abac",
                    f"SET TAG ON COLUMN {table}.{ident(column)} "
                    f"{ident(tag_key)} = {ident(value)}",
                )
            )
            statements.append(
                Statement(
                    "governance_abac",
                    f"CREATE OR REPLACE POLICY {name}\nON SCHEMA {schema}\n"
                    f"COMMENT {sql_str(c.policy)}\n"
                    f"COLUMN MASK {c.function}\n"
                    f"TO {ident(ABAC_PRINCIPAL)}\n"
                    "FOR TABLES\n"
                    f"MATCH COLUMNS has_tag_value({sql_str(tag_key)}, "
                    f"{sql_str(value)}) AS masked_col\n"
                    "ON COLUMN masked_col",
                )
            )
        elif c.kind == "row_filter":
            schema = c.target.rsplit(".", 1)[0]
            statements.append(
                Statement(
                    "governance_abac",
                    f"SET TAG ON TABLE {c.target} {ident(tag_key)} = {ident(value)}",
                )
            )
            statements.append(
                Statement(
                    "governance_abac",
                    f"CREATE OR REPLACE POLICY {name}\nON SCHEMA {schema}\n"
                    f"COMMENT {sql_str(c.policy)}\n"
                    f"ROW FILTER {c.function}\n"
                    f"TO {ident(ABAC_PRINCIPAL)}\n"
                    "FOR TABLES\n"
                    f"WHEN has_tag_value({sql_str(tag_key)}, {sql_str(value)})",
                )
            )
    return statements
