"""The shared config error base and the C3 statement and row helpers."""

from __future__ import annotations

import pytest

from pharma_eval.agent import config as eval_config
from pharma_load import config as load_config
from pharma_semantic.neo4j.config import SettingsError
from pharma_semantic.shared import errors
from pharma_semantic.shared.tool_contract import (
    Platform,
    SqlStatement,
    StatementStamp,
    trim_rows,
)


@pytest.mark.parametrize(
    "error_type",
    [load_config.ConfigError, eval_config.ConfigError, SettingsError],
)
def test_config_errors_share_one_base(error_type: type[Exception]) -> None:
    with pytest.raises(errors.ConfigError):
        raise error_type("missing")
    assert issubclass(error_type, ValueError)


def test_statement_stamp_keeps_its_start_time() -> None:
    stamp = StatementStamp(Platform.FABRIC, "SELECT 1", "sp-x", "2026-01-01T00:00")
    assert stamp.ok(3) == SqlStatement(
        Platform.FABRIC,
        "SELECT 1",
        rows_returned=3,
        principal="sp-x",
        started_at="2026-01-01T00:00",
    )
    assert stamp.failed("boom") == SqlStatement(
        Platform.FABRIC,
        "SELECT 1",
        error="boom",
        principal="sp-x",
        started_at="2026-01-01T00:00",
    )


@pytest.mark.parametrize(
    ("rows", "limit", "expected"),
    [([1, 2, 3], 3, ([1, 2, 3], False)), ([1, 2, 3, 4], 3, ([1, 2, 3], True))],
)
def test_trim_rows(
    rows: list[int], limit: int, expected: tuple[list[int], bool]
) -> None:
    assert trim_rows(rows, limit) == expected
