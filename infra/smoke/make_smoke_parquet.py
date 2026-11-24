"""Write the five-row MATERIAL_NDC_XREF parquet file used by the Fabric smoke tests.

The rows match docs/pharma-schema.md. NDC values keep their dashes, as in the
original Fabric source. The smoke load uses this file only when the generator's
data/fabric/dbo/MATERIAL_NDC_XREF.parquet does not exist yet.

Run with: uv run python infra/smoke/make_smoke_parquet.py OUTPUT_PATH
"""

import argparse
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

ROWS: list[tuple[str, str]] = [
    ("FG-1001", "99101-0101-05"),
    ("FG-1002", "99101-0101-10"),
    ("FG-1003", "99101-0202-05"),
    ("FG-2001", "99101-0303-25"),
    ("FG-2002", "99101-0303-50"),
]


def build_table() -> pa.Table:
    """Return the smoke rows as an Arrow table with string columns."""
    return pa.table(
        {
            "MATERIAL_ID": pa.array([row[0] for row in ROWS], type=pa.string()),
            "NDC": pa.array([row[1] for row in ROWS], type=pa.string()),
        }
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("output", type=Path, help="Path of the parquet file to write")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    pq.write_table(build_table(), args.output)
    print(f"Wrote {len(ROWS)} rows to {args.output}")


if __name__ == "__main__":
    main()
