"""The certified query reader: one frozen value per ``.sql`` file."""

from __future__ import annotations

from pathlib import Path

import pytest

from pharma_semantic.shared.certified import (
    CertifiedQuery,
    CertifiedQueryError,
    load_certified,
)

GOOD = """-- Units of one supplier's materials
-- in one product.
WITH m AS (
  SELECT * FROM supply_demo.dbo.supplier_material WHERE supplier_id = :supplier_id
)
SELECT COUNT(*) AS n FROM m JOIN pharma_demo.core.product AS p ON p.prod_ndc11 = :ndc
"""


@pytest.mark.parametrize(
    ("files", "want"),
    [
        (
            {"units.sql": GOOD},
            CertifiedQuery(
                name="units",
                description="Units of one supplier's materials in one product.",
                text=GOOD.split("\n", 2)[2].strip(),
                inputs=("ndc", "supplier_id"),
                tables=(
                    "pharma_demo.core.product",
                    "supply_demo.dbo.supplier_material",
                ),
            ),
        ),
        ({}, "no certified query files"),
        ({"bad.sql": "SELECT * FROM ("}, "bad.sql"),
    ],
    ids=["good", "empty", "unparsable"],
)
def test_load_certified(
    tmp_path: Path, files: dict[str, str], want: CertifiedQuery | str
) -> None:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    if isinstance(want, str):
        with pytest.raises(CertifiedQueryError, match=want):
            load_certified(tmp_path)
    else:
        assert load_certified(tmp_path) == [want]
