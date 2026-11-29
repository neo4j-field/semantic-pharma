"""The B3 arms T and K: ids, K's knowledge text and fence, per-arm setup, dry run."""

from __future__ import annotations

import json
from dataclasses import fields
from fnmatch import fnmatchcase
from hashlib import sha256
from pathlib import Path

import jsonschema
import pytest
import yaml

from pharma_eval.agent.base_tools import BaseTools
from pharma_eval.agent.cli import _registries, run_needs
from pharma_eval.agent.cli import main as eval_main
from pharma_eval.agent.config import (
    Service,
    load_arms_config,
    load_harness_config,
    load_principals,
)
from pharma_eval.agent.fakes import (
    DryRunLLM,
    FakeGenieClient,
    FakeSqlBackend,
    dry_run_catalog,
)
from pharma_eval.agent.genie import GenieAdapter
from pharma_eval.agent.prompts import (
    FINAL_ANSWER,
    KNOWLEDGE_OPEN_GAPS,
    knowledge_snapshot,
    knowledge_text,
    system_prompt,
)
from pharma_eval.agent.registry import ToolContext
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.questions import load_questions
from pharma_eval.records import Arm, Role, read_runs
from pharma_semantic.shared.cli_common import DEFAULT_DEV_QUESTIONS
from pharma_semantic.shared.knowledge import REPO_KNOWLEDGE_DIR, load_knowledge
from pharma_semantic.shared.tool_contract import Platform

from .conftest import ROOT

SCHEMA = json.loads((ROOT / "contracts/results.schema.json").read_text())
PARITY = ROOT / "tests/pharma_semantic_databricks/knowledge_parity/item_parity.yaml"
ARMS_YAML = ROOT / "eval/config/arms.yaml"
SEMANTIC_SQL = "SELECT pharma_semantic.tools.check_policy('MARKET_ACCESS', 'x')"
D_LAYER = "sha256:d-layer"


def test_the_results_schema_names_every_arm() -> None:
    arm = SCHEMA["properties"]["arm"]
    assert arm["enum"] == [a.value for a in Arm] == ["W", "D", "N", "T", "K"]
    assert all(f"{a.value} " in arm["description"] for a in Arm)


def test_k_prompt_holds_only_the_served_knowledge() -> None:
    prompt, kb = system_prompt("knowledge"), load_knowledge(REPO_KNOWLEDGE_DIR)
    w_head = system_prompt("warehouse").removesuffix(FINAL_ANSWER)
    assert prompt.startswith(w_head) and prompt.endswith(FINAL_ANSWER)
    assert all(p.text in prompt for p in kb.policies)
    [note] = [p.implementation_note for p in kb.policies if p.implementation_note]
    assert not [s for s in (note, "implementation_note", "auditor_flags") if s in prompt]
    parity = yaml.safe_load(PARITY.read_text())
    assert KNOWLEDGE_OPEN_GAPS == {g["pattern"] for g in parity["open_gaps"]}
    hidden = []
    for kind in (f.name for f in fields(kb) if f.name != "root"):
        for item in getattr(kb, kind):
            keys = [getattr(item, a) for a in ("id", "name", "table") if hasattr(item, a)]
            ids = [f"{kind}:{k}" for k in keys[:1]]
            if any(fnmatchcase(i, p) for i in ids for p in KNOWLEDGE_OPEN_GAPS):
                hidden.append(getattr(item, parity["main_text"][kind]))
    assert len(hidden) == 24 and not [t for t in hidden if t in prompt]
    digest = sha256(knowledge_text().encode()).hexdigest()
    assert knowledge_snapshot() == knowledge_snapshot() == f"sha256:{digest}"


def test_k_run_sql_refuses_the_semantic_catalog(ctx: ToolContext) -> None:
    base = BaseTools(dry_run_catalog(), FakeSqlBackend(Platform.DATABRICKS))
    arms = load_arms_config(ARMS_YAML)
    registry = _registries(arms, [Arm.KNOWLEDGE], base, None)[Arm.KNOWLEDGE]
    out = registry.dispatch("run_sql", {"sql": SEMANTIC_SQL}, ctx)
    assert out.error == "permission denied: this agent cannot use pharma_semantic"


def test_per_arm_needs_and_layer_snapshot(tmp_path: Path) -> None:
    arms = load_arms_config(ARMS_YAML)
    question = load_questions(ROOT / DEFAULT_DEV_QUESTIONS).questions[0]
    base = BaseTools(dry_run_catalog(), FakeSqlBackend(Platform.DATABRICKS))
    genie = GenieAdapter("space", lambda p: FakeGenieClient(), sleep=lambda s: None)
    runner = Runner(
        results_dir=tmp_path,
        harness=load_harness_config(ROOT / "eval/config/harness.yaml"),
        arm_prompts={a: c.prompt for a, c in arms.items()},
        registries=_registries(arms, list(arms), base, genie.handler),
        principals=load_principals(ROOT / "eval/config/principals.yaml"),
        llm=DryRunLLM(),
        as_of="2026-09-30",
        layer_snapshot=D_LAYER,
    )
    one, every = frozenset({question.role}), frozenset(Role)
    sql, genie, neo = Service.DATABRICKS_SQL, Service.GENIE, Service.NEO4J
    expected = {
        Arm.WAREHOUSE: ({sql: one}, "none"),
        Arm.DATABRICKS: ({sql: every, genie: one}, D_LAYER),
        Arm.NEO4J: ({sql: one, neo: one}, "none"),
        Arm.TUNED: ({sql: every, genie: one}, D_LAYER),
        Arm.KNOWLEDGE: ({sql: one}, knowledge_snapshot()),
    }
    got = {
        arm: (
            run_needs(arms, [arm], [question.role]),
            runner.run_one(RunSpec("b", arm, question, 1)).layer_snapshot,
        )
        for arm in Arm
    }
    gateway = {Service.AI_GATEWAY: frozenset[Role]()}
    assert got == {a: (gateway | n, s) for a, (n, s) in expected.items()}


@pytest.mark.parametrize(
    "harness", ["eval/config/harness.yaml", "eval/config/sonnet/harness.yaml"]
)
def test_dry_run_writes_a_valid_record_per_arm_and_model(
    harness: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(ROOT)
    argv = ["dry-run", "--results-dir", str(tmp_path), "--harness", harness]
    assert eval_main([*argv, "--arms", *Arm]) == 0
    runs = tmp_path / "runs.jsonl"
    validator = jsonschema.Draft202012Validator(SCHEMA)
    for line in runs.read_text().splitlines():
        validator.validate(json.loads(line))
    model = load_harness_config(ROOT / harness).model
    assert [(r.arm, r.model) for r in read_runs(runs)] == [(a, model) for a in Arm]
