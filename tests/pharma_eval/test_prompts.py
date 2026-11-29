from __future__ import annotations

from pathlib import Path

import pytest

from pharma_eval.agent.arm_tools import ArmDeps, build_registry, stub_handler
from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.config import load_arms_config
from pharma_eval.agent.fakes import FakeSqlBackend, dry_run_catalog
from pharma_eval.agent.prompts import system_prompt
from pharma_semantic.shared.tool_contract import Platform

AS_OF = "2031-01-15"
HINT_WORDS = ("start", "first", "prefer", "only", "before", "carefully")


def _split(prompt: str) -> tuple[str, list[str]]:
    """The prompt without its tool paragraph, and the paragraph's lines."""
    head, heading, rest = prompt.partition("\n\nTools:\n")
    assert heading, f"no tool paragraph in {prompt!r}"
    paragraph, _, tail = rest.partition("\n\n")
    return f"{head}{heading}\n\n{tail}", paragraph.splitlines()


def test_every_arm_prompt_has_one_shape(root: Path) -> None:
    deps = ArmDeps(
        BaseTools(dry_run_catalog(), FakeSqlBackend(Platform.DATABRICKS)),
        stub_handler("genie_ask"),
    )
    shells = set()
    for arm in load_arms_config(root / "eval/config/arms.yaml").values():
        shell, lines = _split(system_prompt(arm.prompt, AS_OF))
        specs = build_registry(arm, deps).specs.values()
        assert lines == [f"- {s.name}: {s.description}" for s in specs], arm.arm
        shells.add(shell)
    [shell] = shells
    assert AS_OF in shell and "decline it and offer the compliant alternative" in shell
    assert shell.split("\n\n")[-1].startswith("Final answer:\nFinish with")
    assert shell.count("Finish with") == 1


@pytest.mark.parametrize("word", HINT_WORDS)
@pytest.mark.parametrize("prompt_name", ["warehouse", "databricks", "neo4j"])
def test_tool_paragraph_holds_no_hint_word(prompt_name: str, word: str) -> None:
    _, lines = _split(system_prompt(prompt_name, AS_OF))
    words = {w.strip(".,:;()") for w in " ".join(lines).lower().split()}
    assert word not in words, lines
