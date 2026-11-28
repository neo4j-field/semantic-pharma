"""pharma-bench run: the start checks, the phase order, resume and the stops."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest

from pharma_eval import bench
from pharma_eval.agent import cli
from pharma_eval.agent.config import HarnessConfig, Prices, Principal, load_principals
from pharma_eval.agent.fakes import text_response
from pharma_eval.agent.llm import LLMError, LLMRequestError, LLMResponse
from pharma_eval.agent.manifest import Manifest, run_setup
from pharma_eval.agent.registry import ToolRegistry
from pharma_eval.agent.runner import Runner
from pharma_eval.records import Arm, Role, append_run, read_runs
from pharma_semantic.shared.cli_common import EXIT_CONFIG, EXIT_INFRA, EXIT_OK

from ._harness_fakes import ENDPOINTS, PHASE, SECRET, _plan
from ._harness_fakes import no_credentials as no_credentials
from ._harness_fakes import prepared_harness as prepared_harness
from .scores_fixtures import _record


@pytest.mark.parametrize(
    "case",
    [
        ({"phases": [PHASE | {"workers": 2}]}, "phases.0.workers"),
        ({"phases": [PHASE | {"questions": ["Q1", "Q99"]}]}, "ids ['Q99']"),
        ({"manifest": "none.json"}, "cannot read none.json"),
        ({}, "manifest stop: holdout_dir differs"),
    ],
)
def test_run_checks_the_plan_and_the_manifest_before_any_backend(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    no_credentials: dict[Role, Principal],
    case: tuple[dict[str, Any], str],
) -> None:
    """Exit 2, reason last. The manifest names another holdout than the plan."""
    changes, reason = case
    keys = {k for p in no_credentials.values() for k in p.credential_keys}
    for key in keys | ENDPOINTS.keys():
        monkeypatch.setenv(key, SECRET)
    fields: dict[str, object] = {"commit": "a" * 40, "genie_space_id": SECRET}
    fields |= {"holdout_dir": "/x", "holdout_sha256": "b" * 64}
    fields["run_setup"] = run_setup(cli.load_harness_config(Path()))
    manifest = Manifest.model_validate(fields).model_dump_json()
    (tmp_path / "m.json").write_text(manifest, encoding="utf-8")
    monkeypatch.delattr(cli, "databricks_backend")
    plan = _plan(tmp_path, **changes)
    assert bench.main(["run", "--plan", str(plan)]) == EXIT_CONFIG
    assert reason in capsys.readouterr().err.splitlines()[-1]


@dataclass
class OutcomeLLM:
    """Per call: o answers with its number for $1, f fails on infra, r is refused."""

    letters: str
    calls: int = 0

    def create(self, **kwargs: object) -> LLMResponse:
        self.calls += 1
        if (letter := self.letters[self.calls - 1]) != "o":
            raise LLMError("reset") if letter == "f" else LLMRequestError("403")
        return text_response(str(self.calls))


def _fake_setup(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, letters: str
) -> OutcomeLLM:
    llm = OutcomeLLM(letters)
    dollar = Prices(input=0, output=5000, cache_read=0, cache_write=0)
    runner = Runner(
        results_dir=tmp_path / "results",
        harness=HarnessConfig(prices=dollar, infra_retries=1),
        arm_prompts={Arm.WAREHOUSE: "warehouse"},
        registries={Arm.WAREHOUSE: ToolRegistry()},
        principals=load_principals(root / "eval/config/principals.yaml"),
        llm=llm,  # type: ignore[arg-type]
        as_of="2026-10-01",
    )
    monkeypatch.setattr(cli, "open_runner", lambda *args: nullcontext(runner))
    return llm


def test_phases_run_in_order_and_a_rerun_starts_no_finished_run(
    root: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The questions come only from the sealed files, in a folder with no eval/."""
    sealed, work = tmp_path / "sealed", tmp_path / "work"
    sealed.mkdir()
    work.mkdir()
    entry = "- {{id: {}, category: c, role: FIELD_SALES, question: q, check: c}}\n"
    text = "version: 1\nholdout: true\nas_of: '2026-10-01'\nquestions:\n"
    (sealed / "H.yaml").write_text(text + entry.format("Q1") + entry.format("Q2"))
    files = {"holdout_dir": str(sealed), "holdout_questions": [str(sealed / "H.yaml")]}
    phases = [PHASE | {"questions": ["Q1", "Q2"]}, PHASE | {"name": "P1"}]
    plan = str(_plan(tmp_path, phases=phases, questions=[], **files))
    monkeypatch.chdir(work)
    _fake_setup(root, tmp_path, monkeypatch, "ooo")
    assert bench.main(["run", "--plan", plan]) == EXIT_OK
    rerun = _fake_setup(root, tmp_path, monkeypatch, "")
    assert bench.main(["run", "--plan", plan]) == EXIT_OK
    assert rerun.calls == 0
    runs = [read_runs(tmp_path / "results" / p / "runs.jsonl") for p in ("P0", "P1")]
    assert [[r.final_answer for r in phase] for phase in runs] == [["1", "2"], ["3"]]
    assert {r.holdout for phase in runs for r in phase} == {True}


@pytest.mark.parametrize(
    "case",
    [
        ("oo", "", bench.EXIT_CAP, "cap stop: phase P0 spent $2.00", 0),
        ("o", "ooo", bench.EXIT_CAP, "cap stop: phase P0 spent $2.00", 1),
        ("", "ffo", EXIT_INFRA, "infra stop: 2 infra attempts", 2),
        ("f", "fo", EXIT_INFRA, "infra stop: 2 infra attempts", 1),
        ("", "fr", EXIT_CONFIG, "model request refused", 2),
    ],
)
def test_a_phase_stops_at_its_cap_and_its_infra_limit(
    root: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    case: tuple[str, str, int, str, int],
) -> None:
    """Earlier records, o for $1 and f for infra, count toward both stops."""
    earlier, letters, code, stop, new = case
    runs = tmp_path / "results/P0/runs.jsonl"
    for n, letter in enumerate(earlier):
        record = _record(f"old{n}", infra="InfraError: down" if letter == "f" else None)
        append_run(runs, replace(record, cost_usd=float(letter == "o")))
    _fake_setup(root, tmp_path, monkeypatch, letters)
    phase = PHASE | {"questions": ["Q1", "Q2", "Q3", "Q4"], "cap_usd": 2}
    plan = _plan(tmp_path, phases=[phase])
    assert bench.main(["run", "--plan", str(plan)]) == code
    out, err = capsys.readouterr()
    assert stop in err.splitlines()[-1]
    assert len(read_runs(runs)) - len(earlier) == len(out.splitlines()) == new
