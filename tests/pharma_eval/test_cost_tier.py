from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from pharma_eval.agent.config import Prices, load_harness_config, load_principals
from pharma_eval.agent.cost import Usage, call_cost
from pharma_eval.agent.fakes import ScriptedLLM, text_response, tool_response, tool_use
from pharma_eval.agent.registry import ToolRegistry
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm

CONFIG = Path(__file__).resolve().parents[2] / "eval/config"
HAIKU = load_harness_config(CONFIG / "haiku/harness.yaml")
SONNET = load_harness_config(CONFIG / "sonnet/harness.yaml")
SPLIT = (60_000, 30_000)  # cache read and cache write tokens of the prompt


def test_only_the_haiku_file_has_a_long_card() -> None:
    long = Prices(0.50, 2.50, 0.05, 0.625)
    assert HAIKU.prices == Prices(0.10, 0.50, 0.01, 0.125, long_context=long)
    opus = load_harness_config(CONFIG / "harness.yaml")
    assert (opus.prices.long_context, SONNET.prices.long_context) == (None, None)


@pytest.mark.parametrize(
    ("usage", "prices", "want"),
    [
        (Usage(99_999, 1000), HAIKU.prices, 0.0104999),
        (Usage(100_000, 1000), HAIKU.prices, 0.0105),
        (Usage(100_001, 1000), HAIKU.prices, 0.0525005),
        (Usage(9_999, 1000, *SPLIT), HAIKU.prices, 0.0058499),
        (Usage(10_000, 1000, *SPLIT), HAIKU.prices, 0.00585),
        (Usage(10_001, 1000, *SPLIT), HAIKU.prices, 0.0292505),
        (Usage(100_001, 1000), SONNET.prices, 0.210002),
    ],
)
def test_one_call_is_priced_on_its_prompts_card(
    usage: Usage, prices: Prices, want: float
) -> None:
    """A tier's long card prices a call whose prompt, cached or not, is over 100K."""
    assert call_cost(usage, prices) == pytest.approx(want, abs=1e-6)


@pytest.mark.parametrize(
    ("calls", "want"),
    [
        ((Usage(120_000, 1000), Usage(50_000, 1000)), 0.068),
        ((Usage(60_000, 1000), Usage(60_000, 1000)), 0.013),
    ],
    ids=["one call above the line", "only the sum above the line"],
)
def test_a_runs_cost_sums_its_calls_own_prices(
    root: Path, tmp_path: Path, calls: tuple[Usage, Usage], want: float
) -> None:
    """The first run ends normally. The second fails after its two calls."""
    a, b = (replace(tool_response(tool_use("x", {})), usage=u) for u in calls)
    llm = ScriptedLLM([a, replace(text_response(""), usage=calls[1]), a, b])
    who = load_principals(root / "eval/config/principals.yaml")
    arm = {Arm.WAREHOUSE: "warehouse"}, {Arm.WAREHOUSE: ToolRegistry()}
    runner = Runner(tmp_path, HAIKU, *arm, who, llm, "2026-10-01")
    qs = load_questions(root / "eval/questions/questions.yaml")
    runs = [RunSpec("B1", Arm.WAREHOUSE, qs.by_id(q), 1) for q in ("Q1", "Q2")]
    ends = [(r.infra_error is None, r.cost_usd) for r in map(runner.run_one, runs)]
    assert ends == [(True, want), (False, want)]
    summed = Usage()
    for usage in calls:
        summed.add(usage)
    assert round(call_cost(summed, HAIKU.prices), 4) != want
