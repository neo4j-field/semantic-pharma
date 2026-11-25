"""Behavior of scripts/check_ruff_baseline.py, the stale-baseline check."""

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_ruff_baseline.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_ruff_baseline", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


crb = _load_script()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def test_reports_listed_code_without_a_finding(tmp_path: Path) -> None:
    _write(tmp_path / "pkg/a.py", "")
    ignores = {"pkg/a.py": ("S101", "T201")}
    findings = [crb.Finding(path="pkg/a.py", code="T201")]

    problems = crb.stale_entries(tmp_path, ignores, findings)

    assert problems == [
        crb.Problem("pkg/a.py", "S101 is ignored here but has no finding")
    ]


def test_reports_listed_file_that_does_not_exist(tmp_path: Path) -> None:
    problems = crb.stale_entries(tmp_path, {"pkg/gone.py": ("T201",)}, [])

    assert problems == [
        crb.Problem("pkg/gone.py", "is listed in per-file-ignores but is not a file")
    ]


def test_glob_entries_are_policy_and_never_stale(tmp_path: Path) -> None:
    ignores = {
        "tests/**": ("S101",),
        "src/**/cli_*.py": ("T201",),
        "src/{a,b}.py": ("T201",),
        "!src/keep.py": ("T201",),
    }

    assert crb.stale_entries(tmp_path, ignores, []) == []


def test_flags_dynamic_imports_of_banned_modules(tmp_path: Path) -> None:
    _write(
        tmp_path / "src/pkg/mod.py",
        "import importlib\n"
        "from importlib import import_module\n"
        'a = importlib.import_module("subprocess")\n'
        'b = import_module("configparser")\n'
        'c = __import__("pty")\n'
        'd = import_module("asyncio")\n'
        'e = import_module("subprocessing")\n'
        "f = import_module(name)\n"
        'g = import_module(name="subprocess")\n',
    )
    _write(tmp_path / "tests/test_x.py", 'import_module("pty")\n')
    _write(tmp_path / "src/pkg/broken.py", "def (:\n")
    banned = ("subprocess", "configparser", "asyncio.create_subprocess_exec", "pty")

    problems = crb.banned_dynamic_imports(tmp_path, banned)

    assert [p.location for p in problems] == [
        "src/pkg/broken.py:1",
        "src/pkg/mod.py:3",
        "src/pkg/mod.py:4",
        "src/pkg/mod.py:5",
        "src/pkg/mod.py:9",
        "tests/test_x.py:1",
    ]
    assert "could not parse" in problems[0].message
    assert "subprocess" in problems[1].message


def test_parse_findings_makes_paths_relative(tmp_path: Path) -> None:
    raw = json.dumps([{"filename": str(tmp_path / "pkg/a.py"), "code": "T201"}])

    assert crb.parse_findings(raw, tmp_path) == [crb.Finding("pkg/a.py", "T201")]


@pytest.mark.parametrize(
    "raw",
    [
        "{}",
        '[{"filename": "a.py"}]',
        '[{"filename": "a.py", "code": null}]',
        '[{"filename": 1, "code": "T201"}]',
    ],
)
def test_parse_findings_rejects_unexpected_output(raw: str, tmp_path: Path) -> None:
    with pytest.raises(crb.RuffOutputError):
        crb.parse_findings(raw, tmp_path)


def _project(root: Path, ignores: str) -> None:
    _write(
        root / "pyproject.toml",
        '[tool.ruff.lint]\nselect = ["T20", "S101"]\n'
        f"[tool.ruff.lint.per-file-ignores]\n{ignores}",
    )
    _write(root / "pkg/a.py", 'print("x")\n')
    _write(root / "tests/test_a.py", "assert True\n")


def test_main_passes_when_every_listed_code_has_a_finding(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, '"tests/**" = ["S101"]\n"pkg/a.py" = ["T201"]\n')

    assert crb.main(["--root", str(tmp_path)]) == 0
    assert "baseline is current" in capsys.readouterr().out


def test_main_fails_on_a_stale_code(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, '"tests/**" = ["S101"]\n"pkg/a.py" = ["S101", "T201"]\n')

    assert crb.main(["--root", str(tmp_path)]) == 1
    assert "pkg/a.py: S101 is ignored here but has no finding" in (
        capsys.readouterr().out
    )


def test_run_ruff_raises_with_ruffs_error_when_it_fails(tmp_path: Path) -> None:
    _write(tmp_path / "pyproject.toml", '[tool.ruff.lint]\nselect = ["NOPE999"]\n')

    with pytest.raises(crb.RuffOutputError, match="NOPE999"):
        crb.run_ruff(tmp_path, {})


def test_main_fails_on_a_missing_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, '"pkg/a.py" = ["T201"]\n"pkg/gone.py" = ["T201"]\n')

    assert crb.main(["--root", str(tmp_path)]) == 1
    assert "pkg/gone.py: is listed in per-file-ignores but is not a file" in (
        capsys.readouterr().out
    )
