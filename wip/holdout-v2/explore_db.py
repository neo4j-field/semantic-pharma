"""Scratch helper: open DuckDB views over the parquet and run SQL from argv."""
import sys
from pathlib import Path

import duckdb

DATA = Path("/Users/ryanknight/projects/neo4j-field/semantic-pharma/data")


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("ATTACH ':memory:' AS pharma_demo")
    con.execute("ATTACH ':memory:' AS supply_demo")
    for p in sorted((DATA / "databricks").glob("*/*.parquet")):
        con.execute(f"CREATE SCHEMA IF NOT EXISTS pharma_demo.{p.parent.name}")
        con.execute(f"CREATE VIEW pharma_demo.{p.parent.name}.{p.stem} AS SELECT * FROM read_parquet('{p}')")
    con.execute("CREATE SCHEMA IF NOT EXISTS supply_demo.dbo")
    for p in sorted((DATA / "fabric" / "dbo").glob("*.parquet")):
        con.execute(f"CREATE VIEW supply_demo.dbo.{p.stem} AS SELECT * FROM read_parquet('{p}')")
    return con


if __name__ == "__main__":
    con = connect()
    for sql in sys.argv[1:]:
        print(">>", sql[:120])
        print(con.sql(sql))
