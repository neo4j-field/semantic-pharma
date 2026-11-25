"""No module under src/ runs the az or fab CLI.

The Azure SDKs and the Fabric REST API replaced both. A string that is not a
docstring and starts with ``az`` or ``fab`` as its first word is a command,
such as an argv list ``["fab", "get", ...]`` or a label ``f"az {verb}"``.
Docstrings may name the old commands as history. ``fab auth login`` may not
appear anywhere, because no command needs it any more.
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"
TOOLS = frozenset({"az", "fab"})
OLD_LOGIN = "fab auth login"
DOC_OWNERS = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def _docstrings(tree: ast.Module) -> set[int]:
    """The ids of the string nodes that are docstrings."""
    found: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, DOC_OWNERS) or not node.body:
            continue
        first = node.body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
            found.add(id(first.value))
    return found


def cli_strings(source: str) -> list[str]:
    """Each string in ``source``, docstrings aside, whose first word is a tool."""
    tree = ast.parse(source)
    docs = _docstrings(tree)
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docs
        and node.value.split(maxsplit=1)[:1] in ([tool] for tool in TOOLS)
    ]


def _sources() -> list[Path]:
    return sorted(SRC.rglob("*.py"))


def test_the_guard_reads_every_src_package() -> None:
    packages = {path.relative_to(SRC).parts[0] for path in _sources()}
    assert {"pharma_infra", "pharma_load", "pharma_settings"} <= packages


def test_no_src_module_runs_az_or_fab() -> None:
    found = {
        str(path.relative_to(SRC)): hits
        for path in _sources()
        if (hits := cli_strings(path.read_text()))
    }
    assert found == {}


def test_no_src_module_says_fab_auth_login() -> None:
    found = [
        str(path.relative_to(SRC))
        for path in _sources()
        if OLD_LOGIN in path.read_text()
    ]
    assert found == []


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        pytest.param('ARGS = ["fab", "get", "x"]\n', ["fab"], id="argv"),
        pytest.param('LABEL = "az account show"\n', ["az account show"], id="command"),
        pytest.param('def f(v):\n    return f"az {v}"\n', ["az "], id="f-string"),
        pytest.param('"""Uses ``fab table load``."""\n', [], id="module-docstring"),
        pytest.param('def f():\n    """fab get."""\n', [], id="function-docstring"),
        pytest.param('NAME = "fabric"\nHELP = "Run az login."\n', [], id="other-words"),
        pytest.param('X = 1\n"fab get"\n', ["fab get"], id="later-bare-string"),
    ],
)
def test_cli_strings_finds_commands_and_skips_docstrings(
    source: str, expected: list[str]
) -> None:
    assert cli_strings(source) == expected
