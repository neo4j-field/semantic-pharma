"""The certified query reader: one frozen value per ``.sql`` file."""

from pathlib import Path

import pytest

from pharma_semantic.shared.certified import CertifiedQueryError, load_certified

SQL = """WITH m AS (SELECT * FROM supply_demo.dbo.material WHERE id = :id)
SELECT * FROM m JOIN pharma_demo.core.product AS p ON p.ndc = :ndc"""


@pytest.mark.parametrize(
    ("files", "want"),
    [
        ({"units.sql": f"-- Units of one\n-- material.\n{SQL}\n"}, "ok"),
        ({}, "no certified query files"),
        ({"bad.sql": "SELECT * FROM ("}, "bad.sql"),
    ],
    ids=["good", "empty", "unparsable"],
)
def test_load_certified(tmp_path: Path, files: dict[str, str], want: str) -> None:
    for name, text in files.items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    if want != "ok":
        with pytest.raises(CertifiedQueryError, match=want):
            load_certified(tmp_path)
        return
    [q] = load_certified(tmp_path)
    assert (q.name, q.description, q.text) == ("units", "Units of one material.", SQL)
    assert q.inputs == ("ndc", "id")
    assert q.tables == ("pharma_demo.core.product", "supply_demo.dbo.material")
