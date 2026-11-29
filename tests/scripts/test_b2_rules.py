"""Behavior of scripts/b2/rules.py, the missing allow rules check."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_ROOT = Path(__file__).resolve().parents[2]
_B2 = _ROOT / "scripts" / "b2"
_CONFIG = Path("eval/config/batches/b3.yaml")


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"b2rules_{name}", _B2 / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = _load("rules")

_A = "Bash(gh workflow run b3.yml --ref b3)"
_B = "Bash(uv run python scripts/b2/*)"
_REFUSED = "rules refused: {tree}/.claude/settings.local.json: "


def _settings(allow: list[str]) -> str:
    return json.dumps({"permissions": {"allow": allow, "deny": []}})


@pytest.mark.parametrize(
    ("argv", "project", "local", "code", "out", "err"),
    [
        pytest.param(
            ["O2"], [_A, _B], [], 0, "rules ok: O2, 2 rules present\n", "", id="all"
        ),
        pytest.param(
            ["O2"], [_A], [_B], 0, "rules ok: O2, 2 rules present\n", "", id="local"
        ),
        pytest.param(
            ["O2"],
            ["Bash(uv run python scripts/b2/fast_checks.py)"],
            [],
            1,
            f"missing: {_A}\nmissing: {_B}\n",
            "",
            id="two missing, no glob match",
        ),
        pytest.param(["O2"], [_B], None, 1, f"missing: {_A}\n", "", id="no local"),
        pytest.param(
            ["O2"],
            [_B],
            '{"permissions": {"deny": []}}',
            1,
            f"missing: {_A}\n",
            "",
            id="local without allow",
        ),
        pytest.param(["O9"], [_A, _B], [], 2, "", "usage:", id="unknown stage"),
        pytest.param([], [_A, _B], [], 2, "", "usage:", id="no stage"),
        pytest.param(["O2", "O2"], [_A, _B], [], 2, "", "usage:", id="two args"),
        pytest.param(["O2"], [_A, _B], "{", 1, "", _REFUSED, id="bad json"),
        pytest.param(["O2"], [_A, _B], b"\xff{}", 1, "", _REFUSED, id="not utf-8"),
    ],
)
def test_main_prints_each_missing_rule(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    argv: list[str],
    project: list[str],
    local: list[str] | str | bytes | None,
    code: int,
    out: str,
    err: str,
) -> None:
    tree = tmp_path / "tree"
    for rel in (".claude/personas/lead.md", "docs/b3/approval.md", "docs/plan.md"):
        (tree / rel).parent.mkdir(parents=True, exist_ok=True)
        (tree / rel).write_text("x\n")
    data = yaml.safe_load((_ROOT / _CONFIG).read_text())
    data.update(tree=str(tree), plan="docs/plan.md", stages={"O2": [_A, _B]})
    root = tmp_path / "root"
    (root / _CONFIG).parent.mkdir(parents=True)
    (root / _CONFIG).write_text(yaml.safe_dump(data))
    (tree / ".claude" / "settings.json").write_text(_settings(project))
    if local is not None:
        text = local if isinstance(local, str | bytes) else _settings(local)
        raw = text if isinstance(text, bytes) else text.encode()
        (tree / ".claude" / "settings.local.json").write_bytes(raw)
    before = sorted((tree / ".claude").iterdir())
    monkeypatch.setattr(rules, "ROOT", root)
    got = rules.main(argv)
    captured = capsys.readouterr()
    assert (got, captured.out) == (code, out), captured.err
    assert err.format(tree=tree) in captured.err, captured.err
    assert sorted((tree / ".claude").iterdir()) == before, "no settings file written"
