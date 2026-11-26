"""``pharma-dbx genie-check``: the live Genie space holds the compile's content.

The first live export, on 2026-11-26, showed that the Genie server stores a
space in its own form. It sorts the tables and the benchmark questions, it
stores the metric views under ``data_sources.tables``, and it drops empty
lists. ``_as_the_server_stores_it`` makes those rewrites here by hand, so the
check is tested against a rewrite it did not write itself.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from pharma_semantic.databricks.cli import main
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_FAILED, EXIT_OK

REPO = Path(__file__).resolve().parents[2]
COMMITTED = REPO / "semantic" / "databricks"
MARK = "sentinel-value-7f3a"


def _committed() -> dict[str, Any]:
    text = (COMMITTED / "genie" / "serialized_space.json").read_text()
    space: dict[str, Any] = json.loads(text)
    return space


def _as_the_server_stores_it(space: dict[str, Any]) -> dict[str, Any]:
    """The three rewrites the server made to the first live export."""
    live = copy.deepcopy(space)
    sources = live["data_sources"]
    sources["tables"] = list(reversed(sources["tables"] + sources.pop("metric_views")))
    for table in sources["tables"]:
        if table["column_configs"] == []:
            del table["column_configs"]
    live["benchmarks"]["questions"].reverse()
    snippets = live["instructions"]["sql_snippets"]
    assert snippets["measures"] == []
    del snippets["measures"]
    snippets["filters"].reverse()
    return live


def _write_export(path: Path, space: dict[str, Any]) -> Path:
    path.write_text(json.dumps({"serialized_space": json.dumps(space)}) + "\n")
    return path


def _check(
    live: Path, capsys: pytest.CaptureFixture[str], compiled: Path = COMMITTED
) -> tuple[int, str]:
    code = main(["genie-check", "--dir", str(compiled), "--live", str(live)])
    captured = capsys.readouterr()
    return code, captured.out + captured.err


def test_the_committed_space_has_the_parts_the_server_rewrites() -> None:
    space = _committed()
    sources = space["data_sources"]
    assert sources["metric_views"] and sources["tables"]
    every = sources["tables"] + sources["metric_views"]
    assert any(t["column_configs"] == [] for t in every)
    assert space["instructions"]["sql_snippets"]["measures"] == []
    assert len(space["benchmarks"]["questions"]) > 1


@pytest.mark.parametrize("rewrite", [False, True], ids=["as-compiled", "as-stored"])
def test_a_live_space_with_the_compile_content_matches(
    rewrite: bool, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    space = _committed()
    live = _as_the_server_stores_it(space) if rewrite else space
    code, out = _check(_write_export(tmp_path / "live.json", live), capsys)
    assert (code, out) == (EXIT_OK, "genie content match\n")


def _first_table_description(live: dict[str, Any]) -> None:
    live["data_sources"]["tables"][0]["description"] = [MARK]


def _drop_a_table(live: dict[str, Any]) -> None:
    live["data_sources"]["tables"].pop()


def _swap_instruction_lines(live: dict[str, Any]) -> None:
    lines = live["instructions"]["text_instructions"][0]["content"]
    lines[0], lines[1] = lines[1], lines[0]


def _drop_full_column_configs(live: dict[str, Any]) -> None:
    table = next(t for t in live["data_sources"]["tables"] if t.get("column_configs"))
    del table["column_configs"]


def _benchmark_answer(live: dict[str, Any]) -> None:
    live["benchmarks"]["questions"][0]["answer"][0]["content"][0] = MARK


def _extra_config_key(live: dict[str, Any]) -> None:
    live["config"]["extra"] = MARK


def _table_identifier(live: dict[str, Any]) -> None:
    live["data_sources"]["tables"][0]["identifier"] = MARK


@pytest.mark.parametrize(
    ("change", "path"),
    [
        (_first_table_description, "description"),
        (_drop_a_table, "$.data_sources.tables"),
        (_swap_instruction_lines, "$.instructions.text_instructions[0].content[0]"),
        (_drop_full_column_configs, "column_configs"),
        (_benchmark_answer, "answer[0].content[0]"),
        (_extra_config_key, "$.config.extra"),
        (_table_identifier, "identifier"),
    ],
)
def test_a_content_change_is_a_difference_that_prints_no_value(
    change: Callable[[dict[str, Any]], None],
    path: str,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    live = _as_the_server_stores_it(_committed())
    change(live)
    code, out = _check(_write_export(tmp_path / "live.json", live), capsys)
    lines = out.splitlines()
    assert code == EXIT_FAILED
    assert lines[0].startswith("genie content differs at ")
    assert any(path in line for line in lines[1:])
    assert MARK not in out


@pytest.mark.parametrize(
    "text",
    [
        '{"space": 1}',
        '{"serialized_space": 5}',
        '{"serialized_space": "not json"}',
        '{"serialized_space": "[1, 2]"}',
        '{"serialized_space": "{}", "extra": 1}',
        "not json",
    ],
)
def test_an_export_of_the_wrong_shape_exits_config(
    text: str, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    live = tmp_path / "live.json"
    live.write_text(text + "\n")
    code, out = _check(live, capsys)
    assert code == EXIT_CONFIG
    assert "genie content" not in out


def test_a_missing_export_or_compile_exits_config(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    assert _check(tmp_path / "none.json", capsys)[0] == EXIT_CONFIG
    live = _write_export(tmp_path / "live.json", _committed())
    assert _check(live, capsys, compiled=tmp_path)[0] == EXIT_CONFIG
