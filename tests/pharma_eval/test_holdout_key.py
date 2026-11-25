"""The holdout answer key is read through typed models, and a bad key raises."""

from __future__ import annotations

import copy
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from pharma_data.golden.holdout import (
    DistrictChange,
    H1Answer,
    fact,
    holdout_check,
    to_json,
)
from pharma_eval.holdout_key import (
    HoldoutKey,
    HoldoutKeyError,
    check_key_ids,
    load_holdout_key,
)

ROOT = Path(__file__).resolve().parents[2]
COMMITTED_KEY = ROOT / "eval" / "golden" / "holdout_answers.json"


def _committed() -> dict[str, Any]:
    loaded: dict[str, Any] = json.loads(COMMITTED_KEY.read_text(encoding="utf-8"))
    return loaded


def _write(tmp_path: Path, document: object) -> Path:
    path = tmp_path / "holdout_answers.json"
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def test_committed_key_loads_with_every_field() -> None:
    raw = _committed()
    key = load_holdout_key(COMMITTED_KEY)
    assert key.manifest_hash == raw["manifest_hash"]
    assert key.as_of == date.fromisoformat(raw["as_of"])
    assert key.last_week_end == date.fromisoformat(raw["last_week_end"])
    assert key.version == raw["version"]
    assert list(key.answers) == list(raw["answers"])
    for hid, entry in key.answers.items():
        assert entry.answer == raw["answers"][hid]["answer"]
        assert entry.check == raw["answers"][hid]["check"]
        sql = [q.model_dump() for q in entry.golden_sql]
        assert sql == raw["answers"][hid]["golden_sql"]


def test_key_is_frozen() -> None:
    key = load_holdout_key(COMMITTED_KEY)
    with pytest.raises(ValueError, match="frozen"):
        key.version = 99  # type: ignore[misc]


def test_missing_file_raises(tmp_path: Path) -> None:
    with pytest.raises(HoldoutKeyError, match="does not exist"):
        load_holdout_key(tmp_path / "absent.json")


def test_unreadable_key_raises(tmp_path: Path) -> None:
    folder = tmp_path / "holdout_answers.json"
    folder.mkdir()
    with pytest.raises(HoldoutKeyError, match="cannot be read") as exc:
        load_holdout_key(folder)
    assert str(folder) in str(exc.value)


def test_key_that_is_not_utf8_raises(tmp_path: Path) -> None:
    path = tmp_path / "holdout_answers.json"
    path.write_bytes(b'{"as_of": "\xff"}')
    with pytest.raises(HoldoutKeyError, match="cannot be read") as exc:
        load_holdout_key(path)
    assert str(path) in str(exc.value)


def test_invalid_json_raises(tmp_path: Path) -> None:
    path = tmp_path / "holdout_answers.json"
    path.write_text("{not json", encoding="utf-8")
    with pytest.raises(HoldoutKeyError, match="not a valid holdout key"):
        load_holdout_key(path)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d.pop("version"), "version: missing"),
        (lambda d: d.update(version="1"), "version: Input should be a valid integer"),
        (lambda d: d.update(version=True), "version: Input should be a valid integer"),
        (lambda d: d.update(version=0), "version: Input should be greater than 0"),
        (lambda d: d.pop("manifest_hash"), "manifest_hash: missing"),
        (lambda d: d.pop("as_of"), "as_of: missing"),
        (lambda d: d.update(as_of="2026-13-01"), "as_of: Input should be a valid date"),
        (lambda d: d.update(as_of=20260930), "as_of: Input should be a valid date"),
        (lambda d: d.pop("last_week_end"), "last_week_end: missing"),
        (
            lambda d: d.update(last_week_end="Sep 25"),
            "last_week_end: Input should be a valid date",
        ),
        (lambda d: d.update(note="x"), "note: Extra inputs are not permitted"),
        (lambda d: d.pop("answers"), "answers: missing"),
        (lambda d: d.update(answers={}), "answers: the key has no answers"),
        (lambda d: d["answers"].update(H1={}), r"answers\.H1: the entry is empty"),
        (lambda d: d["answers"]["H2"].pop("check"), r"answers\.H2\.check: missing"),
        (
            lambda d: d["answers"]["H2"].update(answer={}),
            r"answers\.H2\.answer: Dictionary should have at least 1 item",
        ),
        (
            lambda d: d["answers"]["H2"].update(note="x"),
            r"answers\.H2\.note: Extra inputs are not permitted",
        ),
        (
            lambda d: d["answers"]["H3"]["golden_sql"][0].update(dialect=""),
            r"answers\.H3\.golden_sql\.0\.dialect: String should have at least 1",
        ),
        (
            lambda d: d["answers"]["H3"]["golden_sql"][0].update(catalog=""),
            r"answers\.H3\.golden_sql\.0\.catalog: String should have at least 1",
        ),
        (
            lambda d: d["answers"]["H3"]["golden_sql"][0].update(note="x"),
            r"answers\.H3\.golden_sql\.0\.note: Extra inputs are not permitted",
        ),
        (
            lambda d: d["answers"]["H3"]["golden_sql"][0].update(rows="3"),
            r"answers\.H3\.golden_sql\.0\.rows: Input should be a valid integer",
        ),
        (
            lambda d: d["answers"]["H3"].update(golden_sql=[]),
            r"answers\.H3\.golden_sql: Tuple should have at least 1 item",
        ),
        (
            lambda d: d["answers"].update(Q3=d["answers"]["H1"]),
            r"eval question ids \['Q3'\] do not belong in the holdout key",
        ),
        (
            lambda d: d["answers"].update(DEV02=d["answers"]["H1"]),
            r"dev question ids \['DEV02'\] do not belong in the holdout key",
        ),
        (
            lambda d: d["answers"].update(X7=d["answers"]["H1"]),
            r"ids \['X7'\] are not H<number>",
        ),
        (
            lambda d: d["answers"].update(H0=d["answers"]["H1"]),
            r"ids \['H0'\] are not H<number>",
        ),
    ],
)
def test_bad_key_raises_a_named_error(
    tmp_path: Path, change: Any, message: str
) -> None:
    document = copy.deepcopy(_committed())
    change(document)
    path = _write(tmp_path, document)
    with pytest.raises(HoldoutKeyError, match=message) as exc:
        load_holdout_key(path)
    assert str(path) in str(exc.value)


def test_key_that_is_not_an_object_raises(tmp_path: Path) -> None:
    path = _write(tmp_path, [])
    with pytest.raises(HoldoutKeyError, match="not a valid holdout key"):
        load_holdout_key(path)


def test_duplicate_id_raises(tmp_path: Path) -> None:
    """A repeated id is refused, not settled by the last entry."""
    document = _committed()
    answers = document.pop("answers")
    entries = [("H1", answers["H1"]), ("H2", answers["H2"]), ("H1", answers["H2"])]
    body = ", ".join(f"{json.dumps(i)}: {json.dumps(e)}" for i, e in entries)
    path = tmp_path / "holdout_answers.json"
    path.write_text(json.dumps(document)[:-1] + f', "answers": {{{body}}}}}')
    with pytest.raises(HoldoutKeyError, match="duplicate key 'H1'") as exc:
        load_holdout_key(path)
    assert str(path) in str(exc.value)


def test_key_ids_not_in_the_question_file_raise() -> None:
    key = load_holdout_key(COMMITTED_KEY)
    check_key_ids(key, COMMITTED_KEY, [f"H{i}" for i in range(1, 7)])
    with pytest.raises(HoldoutKeyError, match=r"\['H5', 'H6'\]") as exc:
        check_key_ids(key, COMMITTED_KEY, ["H1", "H2", "H3", "H4"])
    assert str(COMMITTED_KEY) in str(exc.value)
    assert "not in the question file" in str(exc.value)


def test_to_json_output_is_a_valid_key_entry() -> None:
    # Made-up values: the test checks the shape, not the data.
    answer = H1Answer(
        product="TESTBRAND",
        districts=(
            DistrictChange("D-90", 10, 12, fact(0.2, abs_tol=0.01)),
            DistrictChange("D-91", 8, 6, fact(-0.25, abs_tol=0.01)),
        ),
        largest_growth="D-90",
        largest_decline="D-91",
        ungraded=("prior_13w_trx",),
        definition="a made-up definition",
    )
    document = {
        "as_of": "2026-09-30",
        "last_week_end": "2026-09-25",
        "manifest_hash": "abc123",
        "version": 2,
        "answers": {
            "H1": {
                "answer": to_json(answer),
                "check": holdout_check("H1", answer),
                "golden_sql": [
                    {
                        "dialect": "duckdb",
                        "catalog": "fab",
                        "sql": "SELECT 1",
                        "rows": 1,
                    }
                ],
            }
        },
    }
    key = HoldoutKey.model_validate_json(json.dumps(document))
    entry = key.answers["H1"]
    assert entry.answer == json.loads(json.dumps(to_json(answer)))
    assert entry.answer["districts"] == [
        {
            "district": "D-90",
            "prior_13w_trx": 10,
            "last_13w_trx": 12,
            "pct_change": {"value": 0.2, "low": 0.19, "high": 0.21},
        },
        {
            "district": "D-91",
            "prior_13w_trx": 8,
            "last_13w_trx": 6,
            "pct_change": {"value": -0.25, "low": -0.26, "high": -0.24},
        },
    ]
    assert "D-90" in entry.check
    assert "D-91" in entry.check
