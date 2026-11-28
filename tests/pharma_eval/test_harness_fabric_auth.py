"""The fabric.auth setting and the run metadata that records it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pharma_eval.agent.config import (
    ConfigError,
    FabricAuth,
    HarnessConfig,
    load_harness_config,
    load_principals,
    parse_fabric_auth,
)
from pharma_eval.agent.fakes import (
    ScriptedLLM,
    text_response,
)
from pharma_eval.agent.registry import ToolRegistry
from pharma_eval.agent.runner import Runner, RunSpec
from pharma_eval.questions import load_questions
from pharma_eval.records import SCORES_COLUMNS, Arm, RunRecord, read_runs

from ._harness_fakes import _with_auth


def test_fabric_auth_parses_both_modes_and_defaults_to_service_principal(
    root: Path, tmp_path: Path
) -> None:
    assert parse_fabric_auth(None) is FabricAuth.SERVICE_PRINCIPAL
    assert parse_fabric_auth("azure_cli") is FabricAuth.AZURE_CLI
    assert parse_fabric_auth("service_principal") is FabricAuth.SERVICE_PRINCIPAL
    assert HarnessConfig().fabric_auth is FabricAuth.SERVICE_PRINCIPAL
    committed = load_harness_config(root / "eval/config/harness.yaml")
    assert committed.fabric_auth is FabricAuth.AZURE_CLI
    path = tmp_path / "harness.yaml"
    path.write_text("fabric:\n  server_env: F\n  database: D\n", encoding="utf-8")
    assert load_harness_config(path).fabric_auth is FabricAuth.SERVICE_PRINCIPAL


def test_an_unknown_fabric_auth_is_a_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="azure_cli, service_principal"):
        parse_fabric_auth("managed_identity")
    path = tmp_path / "harness.yaml"
    path.write_text("fabric:\n  auth: managed_identity\n", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"fabric\.auth is 'managed_identity'"):
        load_harness_config(path)


def _auth_runner(root: Path, tmp_path: Path, auth: FabricAuth) -> Runner:
    return Runner(
        results_dir=tmp_path,
        harness=_with_auth(HarnessConfig(), auth),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: ToolRegistry()},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=ScriptedLLM([text_response("Done.")]),
        as_of="2026-10-01",
    )


@pytest.mark.parametrize("auth", list(FabricAuth))
def test_runner_records_the_fabric_auth(
    root: Path, tmp_path: Path, auth: FabricAuth
) -> None:
    runner = _auth_runner(root, tmp_path, auth)
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    assert record.fabric_auth == auth.value
    assert json.loads(record.to_json())["fabric_auth"] == auth.value
    assert read_runs(runner.runs_path) == [record]


def test_old_records_read_as_service_principal(root: Path, tmp_path: Path) -> None:
    runner = _auth_runner(root, tmp_path, FabricAuth.AZURE_CLI)
    question = load_questions(root / "eval/questions/questions.yaml").by_id("Q1")
    record = runner.run_one(RunSpec("B1", Arm.WAREHOUSE, question, 1))
    old = json.loads(record.to_json())
    del old["fabric_auth"]
    assert RunRecord.from_dict(old).fabric_auth == FabricAuth.SERVICE_PRINCIPAL
    assert "fabric_auth" not in SCORES_COLUMNS
