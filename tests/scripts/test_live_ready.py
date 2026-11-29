"""Behavior of scripts/live/ready.py with recorded fixtures and no live call."""

import dataclasses
import importlib.util
import json
import shutil
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import pydantic
import pytest
from databricks.sdk.service.catalog import EffectivePermissionsList
from databricks.sdk.service.iam import User

from pharma_eval.agent.governance_check import GOVERNANCE_SQL

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "ready"
MARKER = "MARKER-ready-not-a-secret"
ALL = ("host", "settings", "role_keys", "grants", "governance")


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.setattr(sys, "path", [str(_LIVE), *sys.path])
    spec = importlib.util.spec_from_file_location("ready", _LIVE / "ready.py")
    if spec is None or spec.loader is None:
        raise ImportError("ready")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module.guard, "require_ready", lambda: None)
    return module


def _json(name: str) -> dict[str, object]:
    data: dict[str, object] = json.loads((_FIXTURES / name).read_text())
    return data


def _facts(ready: ModuleType, name: str) -> Any:
    return pydantic.TypeAdapter(ready.Facts).validate_python(_json("facts.json")[name])


def _config(ready: ModuleType, items: tuple[str, ...]) -> Any:
    return ready.BatchConfig.model_construct(ready=items)


ORDER = ("governance", "host", "settings", "role_keys", "grants")
ROWS = {
    "all ok": ("ok", {}, {}),
    "three gaps in one run": (
        "gaps",
        {},
        {
            "settings": "mode 0o644",
            "role_keys": "PHARMA_DBX_COMP_ANALYST_CLIENT_SECRET",
            "governance": "row filter pharma_demo.core.ic_goal",
        },
    ),
    "no profile": ("ok", {"profile": None}, {"host": "DATABRICKS_CONFIG_PROFILE"}),
    "no host": ("ok", {"host_found": False}, {"host": "no workspace host"}),
    "no sign-in": ("ok", {"signed_in": False}, {"host": "current-user call"}),
    "no env var": ("ok", {"env_file": None}, {"settings": "PHARMA_ENV_FILE"}),
    "no env file": ("ok", {"env_mode": None}, {"settings": "does not exist"}),
    "bad env file": ("ok", {"env_parses": False}, {"settings": "does not parse"}),
    "grants unchecked": ("ok", {"unread": None}, {"grants": "not checked"}),
    "no select": (
        "ok",
        {"unread": ("COMP_ANALYST on pharma_semantic.layer.t",)},
        {"grants": "COMP_ANALYST on pharma_semantic.layer.t"},
    ),
    "no governance": (
        "ok",
        {"governance_missing": None},
        {"governance": "does not exist"},
    ),
}


@pytest.mark.parametrize("row", ROWS.values(), ids=ROWS.keys())
def test_report_gives_one_line_per_item_and_every_gap(
    ready: ModuleType, row: tuple[str, dict[str, object], dict[str, str]]
) -> None:
    name, changes, gaps = row
    facts = dataclasses.replace(_facts(ready, name), **changes)
    lines = [str(line) for line in ready.report(_config(ready, ORDER), facts)]
    assert [line.split(":")[0] for line in lines] == list(ORDER), lines
    for item, line in zip(ORDER, lines, strict=True):
        if item not in gaps:
            assert line == f"{item}: ok"
            continue
        state, _, fix = line.removeprefix(f"{item}: gap: ").partition("; fix: ")
        assert gaps[item] in state, line
        assert fix, line


def test_gather_reads_recorded_inputs_and_prints_no_secret(
    ready: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    env_file = tmp_path / "live.env"
    shutil.copy(_FIXTURES / "env", env_file)
    env_file.chmod(0o600)
    deployed = tmp_path / "40_governance.sql"
    shutil.copy(GOVERNANCE_SQL, deployed)
    read: list[str] = []

    def effective(securable_type: str, full_name: str) -> EffectivePermissionsList:
        read.append(f"{securable_type} {full_name}")
        return EffectivePermissionsList.from_dict(_json("effective.json"))

    client = SimpleNamespace(
        current_user=SimpleNamespace(me=lambda: User.from_dict(_json("me.json"))),
        grants=SimpleNamespace(get_effective=effective),
    )
    monkeypatch.setenv("PHARMA_ENV_FILE", str(env_file))
    monkeypatch.setenv("DATABRICKS_CONFIG_FILE", str(_FIXTURES / "profiles.cfg"))
    monkeypatch.setattr(ready, "DEPLOYED_GOVERNANCE", deployed)
    monkeypatch.setattr(ready, "workspace_client", lambda env: client)
    monkeypatch.setattr(ready, "load", lambda path: _config(ready, ALL))

    facts = ready.gather(_config(ready, ALL))
    with pytest.raises(SystemExit) as done:
        ready.main()

    out = capsys.readouterr()
    assert MARKER not in repr(facts) + out.out + out.err
    assert out.out.splitlines() == [f"{item}: ok" for item in ALL], out.out
    assert done.value.code == 0
    assert read, "grants reads each layer table"
    assert all(call.startswith("table pharma_semantic.") for call in read), read


@pytest.mark.parametrize(("name", "code"), [("ok", 0), ("gaps", 1)])
def test_main_exits_1_on_any_gap(
    ready: ModuleType,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    code: int,
) -> None:
    monkeypatch.setattr(ready, "load", lambda path: _config(ready, ALL))
    monkeypatch.setattr(ready, "gather", lambda config: _facts(ready, name))
    with pytest.raises(SystemExit) as done:
        ready.main()
    assert done.value.code == code
    assert len(capsys.readouterr().out.splitlines()) == len(ALL)
