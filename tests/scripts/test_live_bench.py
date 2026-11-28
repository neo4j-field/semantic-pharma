"""The live bench script's refusals, with a fake guard, OpenSSL check and
settings load. No test makes a live call or reads a settings file."""

import importlib.util
import sys
from pathlib import Path

import pytest

from pharma_eval.agent.config import DATABRICKS_ENV_DEFAULTS
from pharma_infra.databricks.warehouse import SHARED_WAREHOUSE_ID

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"
_WAREHOUSE_ENV = DATABRICKS_ENV_DEFAULTS["warehouse_id_env"]
_CHECKS = ["guard", "openssl", "load_env"]


@pytest.mark.parametrize(
    ("argv", "warehouse", "steps"),
    [
        (["pharma-score", "holdout-audit", "--results-dir", "r"], None, []),
        (["pharma-bench", "run", "--plan", "p.yaml"], SHARED_WAREHOUSE_ID, _CHECKS),
    ],
)
def test_a_refusal_exits_2_before_any_entry_function(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    warehouse: str | None,
    steps: list[str],
) -> None:
    monkeypatch.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location("live_bench", _LIVE / "bench.py")
    assert spec is not None and spec.loader is not None
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    if warehouse is None:
        monkeypatch.delenv(_WAREHOUSE_ENV, raising=False)
    else:
        monkeypatch.setenv(_WAREHOUSE_ENV, warehouse)
    called: list[str] = []

    def entry(name: str) -> object:
        return lambda forwarded: called.append(name) or 0

    for name in ("pharma-bench", "pharma-score"):
        monkeypatch.setitem(script.ENTRIES, name, entry(name))
    monkeypatch.setattr(script.guard, "require_ready", lambda: called.append("guard"))
    monkeypatch.setattr(script, "require_openssl3", lambda: called.append("openssl"))
    monkeypatch.setattr(script, "load_env", lambda: called.append("load_env"))
    monkeypatch.setattr(sys, "argv", ["bench.py", *argv])
    with pytest.raises(SystemExit) as exit_info:
        script.main()
    out, err = capsys.readouterr()
    assert (exit_info.value.code, called) == (2, steps), out + err
    assert (out, len(err.splitlines())) == ("", 1), out + err
    assert SHARED_WAREHOUSE_ID not in err, err
