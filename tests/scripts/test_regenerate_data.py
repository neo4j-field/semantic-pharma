"""Behavior of the regenerate-data live script, with the guard and generator patched."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

_LIVE = Path(__file__).resolve().parents[2] / "scripts" / "live"


@pytest.fixture
def script(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    monkeypatch.syspath_prepend(str(_LIVE))
    spec = importlib.util.spec_from_file_location(
        "regenerate_data", _LIVE / "regenerate_data.py"
    )
    if spec is None or spec.loader is None:
        raise ImportError("regenerate_data")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record_generate(
    monkeypatch: pytest.MonkeyPatch, script: ModuleType
) -> list[tuple[int, Path]]:
    calls: list[tuple[int, Path]] = []

    def fake_generate(seed: int, out: Path) -> dict[str, object]:
        calls.append((seed, out))
        return {"manifest_hash": "abc123"}

    monkeypatch.setattr(script, "generate", fake_generate)
    return calls


def test_guard_refusal_stops_before_generate(
    monkeypatch: pytest.MonkeyPatch, script: ModuleType
) -> None:
    calls = _record_generate(monkeypatch, script)

    def refuse() -> None:
        sys.exit("live script refused: test")

    monkeypatch.setattr(script.guard, "require_ready", refuse)
    with pytest.raises(SystemExit, match="refused"):
        script.main()
    assert calls == []


def test_generates_seed_42_into_root_data_and_prints_each_step(
    monkeypatch: pytest.MonkeyPatch,
    script: ModuleType,
    capsys: pytest.CaptureFixture[str],
) -> None:
    calls = _record_generate(monkeypatch, script)
    monkeypatch.setattr(script.guard, "require_ready", lambda: None)
    script.main()
    out = _LIVE.parents[1] / "data"
    assert calls == [(42, out)]
    assert capsys.readouterr().out.splitlines() == [
        "guard passed",
        f"generating seed 42 data in {out}",
        f"done: manifest_hash abc123 in {out}",
    ]
