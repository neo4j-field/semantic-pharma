"""Behavior of scripts/check_mypy_overrides.py, the stale mypy override check."""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "check_mypy_overrides.py"


def _load_script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("check_mypy_overrides", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cmo = _load_script()


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _block(modules: str, ignore_errors: str = "true") -> str:
    return (
        f"[[tool.mypy.overrides]]\nmodule = {modules}\n"
        f"ignore_errors = {ignore_errors}\n"
    )


def _project(root: Path, overrides: str, mypy_path: str | None = '"src:."') -> None:
    path_line = "" if mypy_path is None else f"mypy_path = {mypy_path}\n"
    _write(root / "pyproject.toml", f"[tool.mypy]\n{path_line}{overrides}")
    for name in (
        "src/pkg/mod.py",
        "src/pkg/sub/__init__.py",
        "tests/area/test_a.py",
        "tests/area/deep/test_b.pyi",
        "tests/empty/README.md",
    ):
        _write(root / name, "")


def _stale(root: Path) -> list[str]:
    return [p.module for p in cmo.stale_modules(root, cmo.load_config(root))]


def test_modules_that_name_a_file_or_package_are_current(tmp_path: Path) -> None:
    _project(
        tmp_path,
        _block('["pkg.mod", "pkg.sub", "tests.area.test_a", "tests.area.deep.test_b"]'),
    )

    assert _stale(tmp_path) == []


def test_reports_each_module_that_matches_no_file(tmp_path: Path) -> None:
    _project(tmp_path, _block('["pkg.mod", "pkg.gone", "tests.area.test_gone"]'))

    assert _stale(tmp_path) == ["pkg.gone", "tests.area.test_gone"]


def test_trailing_star_matches_the_module_or_any_module_below(
    tmp_path: Path,
) -> None:
    # tests/ has no Python file of its own, so tests.* needs a match two levels down.
    _project(
        tmp_path,
        _block('["tests.*", "tests.area.*", "tests.area.deep.*", "pkg.mod.*"]'),
    )

    assert _stale(tmp_path) == []


def test_trailing_star_without_a_python_file_below_is_stale(tmp_path: Path) -> None:
    _project(tmp_path, _block('["tests.gone.*", "tests.empty.*"]'))

    assert _stale(tmp_path) == ["tests.gone.*", "tests.empty.*"]


def test_a_single_module_string_is_checked(tmp_path: Path) -> None:
    _project(tmp_path, _block('"tests.area.test_gone"'))

    assert _stale(tmp_path) == ["tests.area.test_gone"]


def test_only_ignore_errors_blocks_are_checked(tmp_path: Path) -> None:
    third_party = (
        '[[tool.mypy.overrides]]\nmodule = ["jsonschema.*"]\n'
        "ignore_missing_imports = true\n"
    )
    _project(tmp_path, third_party + _block('["nosuchpkg"]', ignore_errors="false"))

    assert _stale(tmp_path) == []


def test_only_mypy_path_roots_count(tmp_path: Path) -> None:
    modules = _block('["pkg.mod", "tests.area.test_a"]')
    _project(tmp_path, modules, mypy_path='"src"')

    assert _stale(tmp_path) == ["tests.area.test_a"]


def test_mypy_path_may_be_a_list(tmp_path: Path) -> None:
    _project(
        tmp_path,
        _block('["pkg.mod", "tests.area.test_a"]'),
        mypy_path='["src", "."]',
    )

    assert _stale(tmp_path) == []


def test_mypy_path_may_be_split_on_commas(tmp_path: Path) -> None:
    _project(
        tmp_path,
        _block('["pkg.mod", "tests.area.test_a"]'),
        mypy_path='"src,."',
    )

    assert _stale(tmp_path) == []


def test_without_mypy_path_the_root_is_the_project_folder(tmp_path: Path) -> None:
    _project(tmp_path, _block('["pkg.mod", "tests.area.test_a"]'), mypy_path=None)

    assert _stale(tmp_path) == ["pkg.mod"]


def test_a_star_before_the_end_is_reported(tmp_path: Path) -> None:
    _project(tmp_path, _block('["tests.*.test_a"]'))

    problems = cmo.stale_modules(tmp_path, cmo.load_config(tmp_path))

    assert [p.module for p in problems] == ["tests.*.test_a"]
    assert "only a trailing .*" in problems[0].message


def test_an_override_of_the_wrong_shape_raises(tmp_path: Path) -> None:
    _project(tmp_path, _block("3"))

    with pytest.raises(cmo.OverrideConfigError, match=r"tool\.mypy"):
        cmo.load_config(tmp_path)


def test_main_passes_when_every_module_matches(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, _block('["tests.area.test_a"]'))

    assert cmo.main(["--root", str(tmp_path)]) == 0
    assert "overrides are current" in capsys.readouterr().out


def test_main_fails_and_names_a_stale_module(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _project(tmp_path, _block('["tests.area.test_a", "tests.area.test_gone"]'))

    assert cmo.main(["--root", str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "tests.area.test_gone: is in an ignore_errors override" in out
    assert "tests.area.test_a:" not in out
