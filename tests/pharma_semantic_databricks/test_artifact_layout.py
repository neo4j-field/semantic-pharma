"""Large compiler artifacts retain complete statements and readable records."""

from pathlib import Path

from pharma_infra.core.templates import split_sql
from pharma_semantic.databricks.common import Statement
from pharma_semantic.databricks.compile import SqlFile, _write_sql_artifact
from pharma_settings.resources import DEFAULT_NAMES


def test_sql_artifact_parts_keep_statement_order_and_replace_stale_parts(
    tmp_path: Path,
) -> None:
    name = "statements.sql"
    statements = [
        Statement("test", "\n".join([f"-- row {n}"] * 280 + [f"SELECT {n}"]))
        for n in range(3)
    ]
    _write_sql_artifact(
        tmp_path, SqlFile(name, "Statement order", statements), DEFAULT_NAMES
    )
    sql_dir = tmp_path / "sql"
    parts = sorted(sql_dir.glob("*.sql"))
    assert [part.name for part in parts] == [
        name,
        "statements_02.sql",
        "statements_03.sql",
    ]
    rendered = [part.read_text() for part in parts]
    assert all(len(text.splitlines()) <= 500 for text in rendered)
    assert [query for text in rendered for query in split_sql(text)] == [
        "SELECT 0",
        "SELECT 1",
        "SELECT 2",
    ]

    _write_sql_artifact(
        tmp_path, SqlFile(name, "Updated statements", statements[:1]), DEFAULT_NAMES
    )
    assert [part.name for part in sql_dir.glob("*.sql")] == [name]
