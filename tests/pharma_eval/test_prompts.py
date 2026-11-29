from __future__ import annotations

from pathlib import Path

import pytest

from pharma_eval.agent.arm_tools import ArmDeps, build_registry, stub_handler
from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.config import load_arms_config
from pharma_eval.agent.fakes import FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.prompts import FINAL_ANSWER, system_prompt
from pharma_semantic.shared.tool_contract import Platform


def _split(prompt: str) -> tuple[str, list[str]]:
    """The prompt without its tool paragraph, and the paragraph's lines."""
    head, heading, rest = prompt.partition("\nTools:\n")
    assert heading, prompt
    paragraph, _, tail = rest.partition("\n\n")
    return f"{head}{heading}\n{tail}", paragraph.splitlines()


def test_every_arm_prompt_has_one_shape(root: Path) -> None:
    base = BaseTools(dry_run_catalog(), FakeSqlBackend(Platform.DATABRICKS))
    deps, shells = ArmDeps(base, stub_handler("genie_ask")), set()
    for arm in load_arms_config(root / "eval/config/arms.yaml").values():
        shell, lines = _split(system_prompt(arm.prompt, "2031-01-15"))
        specs = build_registry(arm, deps).specs.values()
        assert lines == [f"- {s.name}: {s.description}" for s in specs], arm.arm
        shells.add(shell)
    [shell] = shells
    assert shell.endswith(FINAL_ANSWER) and shell.count("Finish with") == 1
    assert "2031-01-15" in shell and "offer the compliant alternative" in shell


@pytest.mark.parametrize(
    "word", ["start", "first", "prefer", "only", "before", "carefully"]
)
def test_no_tool_paragraph_holds_a_hint_word(word: str) -> None:
    for name in ("warehouse", "databricks", "neo4j"):
        words = " ".join(_split(system_prompt(name))[1]).lower().split()
        assert word not in {w.strip(".,:;()") for w in words}, name
