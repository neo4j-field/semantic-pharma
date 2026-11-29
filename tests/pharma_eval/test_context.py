from __future__ import annotations

import json
import shutil
from dataclasses import astuple
from pathlib import Path

import pytest

from pharma_eval.agent.config import ConfigError
from pharma_eval.scoring import context, report, scoring_files
from pharma_eval.scoring.context import RunContext, RunCost, TokenUsage

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/scoring/context"
W, D, N = "t_W_QX1_r1", "t_D_QX1_r1", "t_N_QX1_r1"
W_END = TokenUsage(input=1700, output=6000, cache_read=44000, cache_write=25600)
D_END = TokenUsage(input=2400, output=4000, cache_read=66000, cache_write=38000)
D_CHARS = {"genie_ask": 1500, "describe_table": 700, "run_sql": 2500}
CONTEXTS = {W: RunContext(W, 25800, {"run_sql": 2000}, W_END)}
CONTEXTS[D] = RunContext(D, 39100, D_CHARS, D_END)
FOUR = "'output': 0, 'cache_read': 0, 'cache_write': 0"
BAD = [{"input": 1}, "[1, 2]", "{'input': ", "{'input': 'x', " + FOUR + "}", 5, None]
BAD += ["{'input': 1.5, " + FOUR + "}", "{[1]: 2}"]
PER_ARM = [
    "| W | 1 | 25800.000 | 0.000 | 2000.000 | 0.128 | 0.009 | 0.120 | 0.264 |",
    "| D | 1 | 39100.000 | 2200.000 | 2500.000 | 0.095 | 0.007 | 0.040 | 0.146 |",
    "| N | 1 | 13000.000 | 0.000 | 0.000 | 0.050 | 0.000 | 0.100 | 0.162 |",
]


def _read(run_id: str, d: Path = FIXTURES) -> RunContext:
    return context.read_context(d / f"raw/{run_id}.jsonl", run_id)


@pytest.mark.parametrize("bad", BAD, ids=str)
def test_read_context(tmp_path: Path, bad: object) -> None:
    """The dict log and the repr log read to their RunContext. Other usage raises."""
    assert {i: _read(i) for i in CONTEXTS} == CONTEXTS
    (tmp_path / "raw").mkdir()
    end = {"type": "end", "usage": bad}
    (tmp_path / "raw/t_X_QX1_r1.jsonl").write_text(json.dumps(end) + "\n")
    with pytest.raises(ConfigError, match="run t_X_QX1_r1 has a bad usage"):
        _read("t_X_QX1_r1", tmp_path)


@pytest.mark.parametrize(
    ("run_id", "peak", "meta", "data"),
    [(N, 13000, 0, 0), (W, 25800, 0, 2000), (D, 39100, 2200, 2500)],
    ids=["no tools", "only run_sql", "both kinds"],
)
def test_peak_context_and_chars(run_id: str, peak: int, meta: int, data: int) -> None:
    c = _read(run_id)
    assert (c.peak_context, c.metadata_chars, c.data_chars) == (peak, meta, data)


def test_cost_uses_the_runs_own_model_price(root: Path) -> None:
    """The Sonnet run's record priced it at Opus rates. Its cost is at Sonnet's."""
    prices = context.price_tables(root / "eval/config")
    got = context.run_cost(_read(D).usage, "claude-sonnet-5-5", prices)
    m = 1_000_000
    want = RunCost(2400 * 2.0 / m, 38000 * 2.5 / m, 66000 * 0.1 / m, 4000 * 10.0 / m)
    assert astuple(got) == pytest.approx(astuple(want))
    assert got.total == pytest.approx(0.1464)
    record = next(r for r in scoring_files.runs(FIXTURES) if r.run_id == D)
    assert record.cost_usd == 0.2928  # 2400 * 4 + 4000 * 20 + 66000 * 0.2 + 38000 * 5
    with pytest.raises(ConfigError, match="model claude-x has no price table"):
        context.run_cost(_read(D).usage, "claude-x", prices)


def test_table_25(root: Path, tmp_path: Path) -> None:
    """Per arm, a by-tool cell and the paired cost gaps, then the rows that raise."""
    prices = context.price_tables(root / "eval/config")
    rows = [{"run_id": f"t_{a}_QX1_r1", "agent": a, "question": "QX1"} for a in "WDN"]
    text = "\n".join(report.table_25(FIXTURES, rows, prices))
    assert report.COST_NOTE in text
    assert [row for row in PER_ARM if row not in text] == []
    assert "| D | genie_ask | 1500.000 |" in text
    gaps = {"D - W": 0.1464 - 0.2636, "N - W": 0.162 - 0.2636, "D - N": 0.1464 - 0.162}
    for name, gap in gaps.items():
        assert f"| {name} | {gap:.3f} [{gap:.3f}, {gap:.3f}] |" in text
    with pytest.raises(ConfigError, match="run t_X_QX1_r1 has no record"):
        report.table_25(FIXTURES, [*rows, rows[0] | {"run_id": "t_X_QX1_r1"}], prices)
    shutil.copytree(FIXTURES, d := tmp_path / "d")
    (d / f"raw/{N}.jsonl").unlink()
    with pytest.raises(ConfigError, match=f"run {N} has no raw log"):
        report.table_25(d, rows, prices)
