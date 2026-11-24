"""UC table and column comments, informational PK and FK constraints and tags."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from pharma_semantic.databricks.common import (
    CERTIFICATION_TAG,
    CERTIFIED,
    DEPRECATED,
    Statement,
    ident,
    is_delta,
    sql_str,
    uc_column,
    uc_table,
)
from pharma_semantic.databricks.context import BuildContext
from pharma_semantic.databricks.joins import JoinEdge, primary_keys
from pharma_semantic.shared.knowledge import KnowledgeBase
from pharma_semantic.shared.manifest import TableEntry


@dataclass(frozen=True)
class TableDoc:
    uc_name: str
    source: str
    comment: str
    columns: dict[str, str]


def _products_by_table(kb: KnowledgeBase) -> dict[str, list[str]]:
    out: dict[str, list[str]] = defaultdict(list)
    for p in kb.data_products:
        for t in p.tables:
            out[t].append(p.name)
    return out


def table_doc(ctx: BuildContext, entry: TableEntry) -> TableDoc:
    """The comment text for one ratified table and its columns."""
    kb = ctx.kb
    fq = entry.fq_name
    curated = next((d for d in kb.table_descriptions if d.table == fq), None)
    meta = kb.metadata_of(fq)
    if curated is not None:
        base = curated.description
    elif meta is not None and meta.comment_recovered and meta.comment:
        base = meta.comment
    else:
        base = entry.comment
    parts = [base.strip()] if base.strip() else []
    products = {p.name: p for p in kb.data_products}
    for name in _products_by_table(kb).get(fq, []):
        p = products[name]
        parts.append(f"Data product: {p.name}, owned by {p.owner}, status {p.status}.")
    concepts = sorted(
        c.name for c in kb.concepts if any(m.table == fq for m in c.maps_to)
    )
    if concepts:
        parts.append(f"Business concepts: {', '.join(concepts)}.")

    col_concepts: dict[str, list[str]] = defaultdict(list)
    for c in kb.concepts:
        for m in c.maps_to:
            if m.table == fq:
                for col in m.columns:
                    col_concepts[col].append(c.name)
    col_metrics: dict[str, list[str]] = defaultdict(list)
    for link in kb.metric_links:
        if link.status != "ratified":
            continue
        for ref in link.computed_from:
            table, _, col = ref.rpartition(".")
            if table == fq:
                col_metrics[col].append(link.name)
    col_policies: dict[str, list[str]] = defaultdict(list)
    for pol in kb.policies:
        for ref in pol.columns:
            table, _, col = ref.rpartition(".")
            if table == fq:
                col_policies[col].append(f"{pol.id} ({pol.effect})")

    columns: dict[str, str] = {}
    for column in entry.columns:
        texts = []
        if curated is not None and column.name in curated.columns:
            texts.append(curated.columns[column.name])
        elif column.comment:
            texts.append(column.comment)
        if names := sorted(set(col_concepts.get(column.name, []))):
            texts.append(f"Concept: {', '.join(names)}.")
        if names := sorted(set(col_metrics.get(column.name, []))):
            texts.append(f"Used by ratified metrics: {', '.join(names)}.")
        if names := sorted(set(col_policies.get(column.name, []))):
            texts.append(f"Governed by {', '.join(names)}.")
        if texts:
            columns[column.name] = " ".join(texts)
    uc = uc_table(fq)
    return TableDoc(uc, fq, " ".join(parts), columns)


def _column_name(entry: TableEntry, column: str) -> str:
    return column.lower() if not is_delta(uc_table(entry.fq_name)) else column


def _docs(ctx: BuildContext) -> list[tuple[TableEntry, TableDoc]]:
    return [(entry, table_doc(ctx, entry)) for entry in ctx.ratified_tables()]


def comment_statements(ctx: BuildContext) -> tuple[list[Statement], list[TableDoc]]:
    """COMMENT ON statements for every ratified table, and every table's doc.

    A foreign catalog table gets no COMMENT ON, because Unity Catalog denies it
    there. Its doc still reaches arm D through ``ref.table_docs`` (see
    ``doc_rows``) and the Genie space.
    """
    statements: list[Statement] = []
    docs: list[TableDoc] = []
    for entry, doc in _docs(ctx):
        docs.append(doc)
        if ctx.is_foreign(entry):
            continue
        if doc.comment:
            statements.append(
                Statement(
                    "uc_comments",
                    f"COMMENT ON TABLE {doc.uc_name} IS {sql_str(doc.comment)}",
                )
            )
        for col, text in doc.columns.items():
            name = _column_name(entry, col)
            statements.append(
                Statement(
                    "uc_comments",
                    f"COMMENT ON COLUMN {doc.uc_name}.{ident(name)} IS {sql_str(text)}",
                )
            )
    return statements, docs


def doc_rows(ctx: BuildContext) -> list[list[str | None]]:
    """The ``ref.table_docs`` rows: ``[uc_table, column_name, comment]``.

    One row per ratified table, with a null column name, and one per documented
    column. Column names are the UC names. Every ratified table is listed, so
    a foreign table, which cannot hold a comment, has its text here too.
    """
    rows: list[list[str | None]] = []
    for entry, doc in _docs(ctx):
        if doc.comment:
            rows.append([doc.uc_name, None, doc.comment])
        rows.extend(
            [doc.uc_name, _column_name(entry, col), text]
            for col, text in doc.columns.items()
        )
    return rows


def _constraint_name(table: str, suffix: str) -> str:
    return f"{table.rsplit('.', 1)[1]}_{suffix}"


def constraint_statements(
    ctx: BuildContext, edges: list[JoinEdge]
) -> tuple[list[Statement], dict[str, Any]]:
    """Drop the old constraints, then NOT NULL on each key, every PK and every FK.

    Delta tables only. The drops make a re-run safe: ``ADD CONSTRAINT`` fails when
    the constraint exists, and a data reload may or may not have removed it.
    """
    keys = primary_keys(ctx.kb, edges)
    fk_edges = []
    for edge in sorted(edges, key=lambda e: (e.left, e.right)):
        if not edge.declares_fk:
            continue
        left_table, left_col = uc_column(edge.left)
        right_table, right_col = uc_column(edge.right)
        if keys.get(right_table) == (right_col,):
            fk_edges.append((left_table, left_col, right_table))
    statements: list[Statement] = [
        Statement(
            "constraints",
            f"ALTER TABLE {left_table} DROP CONSTRAINT IF EXISTS "
            f"{_constraint_name(left_table, f'{left_col}_fk')}",
        )
        for left_table, left_col, _ in fk_edges
    ]
    statements.extend(
        Statement(
            "constraints",
            f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS "
            f"{_constraint_name(table, 'pk')} CASCADE",
        )
        for table in keys
    )
    for table, cols in keys.items():
        for col in cols:
            statements.append(
                Statement(
                    "constraints",
                    f"ALTER TABLE {table} ALTER COLUMN {ident(col)} SET NOT NULL",
                )
            )
    for table, cols in keys.items():
        col_list = ", ".join(ident(c) for c in cols)
        statements.append(
            Statement(
                "constraints",
                f"ALTER TABLE {table} ADD CONSTRAINT "
                f"{_constraint_name(table, 'pk')} PRIMARY KEY ({col_list})",
            )
        )
    fks = []
    for left_table, left_col, right_table in fk_edges:
        name = _constraint_name(left_table, f"{left_col}_fk")
        fks.append({"table": left_table, "column": left_col, "references": right_table})
        statements.append(
            Statement(
                "constraints",
                f"ALTER TABLE {left_table} ADD CONSTRAINT {name} "
                f"FOREIGN KEY ({ident(left_col)}) REFERENCES {right_table}",
            )
        )
    dump = {
        "primary_keys": {t: list(c) for t, c in keys.items()},
        "foreign_keys": fks,
    }
    return statements, dump


def certification(ctx: BuildContext) -> dict[str, str]:
    """Certification status for each table that gets a tag, keyed by UC name.

    Tables in a ratified data product are certified. Deprecated and sandbox
    tables are deprecated. A ratified table only in a restricted product, such
    as the patient-level panel, gets no tag.
    """
    ratified_products = {
        t for p in ctx.kb.data_products if p.status == "ratified" for t in p.tables
    }
    out: dict[str, str] = {}
    for entry in ctx.tables():
        status = ctx.status(entry.fq_name)
        if status in {"deprecated", "sandbox"}:
            out[uc_table(entry.fq_name)] = DEPRECATED
        elif entry.fq_name in ratified_products:
            out[uc_table(entry.fq_name)] = CERTIFIED
    return out


def tag_statement(kind: str, name: str, value: str) -> Statement:
    return Statement(
        "certification",
        f"SET TAG ON {kind} {name} {ident(CERTIFICATION_TAG)} = {ident(value)}",
    )


def certification_statements(ctx: BuildContext) -> list[Statement]:
    return [tag_statement("TABLE", t, v) for t, v in certification(ctx).items()]


def table_status_dump(ctx: BuildContext) -> list[dict[str, Any]]:
    return [
        {
            "table": uc_table(s.table),
            "source": s.table,
            "status": s.status,
            "replaced_by": uc_table(s.replaced_by) if s.replaced_by else None,
            "reason": s.reason,
        }
        for s in sorted(ctx.kb.table_status, key=lambda s: uc_table(s.table))
    ]


__all__ = [
    "TableDoc",
    "certification",
    "certification_statements",
    "comment_statements",
    "constraint_statements",
    "doc_rows",
    "table_doc",
    "table_status_dump",
    "tag_statement",
]
