"""Fail when the Ruff per-file-ignores baseline has gone stale.

Ruff runs once with only the glob entries of [tool.ruff.lint.per-file-ignores],
which are policy. Every entry that names one file must then match at least one
finding for each code it lists, and the file must exist. A code with no finding
is stale: delete it so the rule guards that file again.

The script also fails on `import_module("subprocess")` and `__import__` calls in
src and tests, which load a banned-api module without an import statement that
TID251 can see. Known limits: it reads only a string literal passed as the first
argument or as `name=`, so a variable, an f-string or a joined string is missed.

Usage: uv run python scripts/check_ruff_baseline.py [--root DIR]
"""

import argparse
import ast
import json
import subprocess
import sys
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

# The ruff package ships no py.typed marker.
from ruff import find_ruff_bin  # type: ignore[import-untyped]

_GLOB_CHARS = frozenset("*?[{!")
_DYNAMIC_IMPORTERS = frozenset({"import_module", "__import__"})
_SCANNED_DIRS = ("src", "tests")
_RUFF_TIMEOUT_SECONDS = 120


class RuffOutputError(ValueError):
    """Ruff failed, or its JSON output did not have the expected shape."""


@dataclass(frozen=True)
class Finding:
    path: str
    code: str


@dataclass(frozen=True)
class Problem:
    location: str
    message: str


@dataclass(frozen=True)
class RuffConfig:
    per_file_ignores: dict[str, tuple[str, ...]]
    banned_api: tuple[str, ...]


def load_config(root: Path) -> RuffConfig:
    with (root / "pyproject.toml").open("rb") as f:
        lint = tomllib.load(f)["tool"]["ruff"]["lint"]
    ignores = lint.get("per-file-ignores", {})
    banned = lint.get("flake8-tidy-imports", {}).get("banned-api", {})
    return RuffConfig(
        per_file_ignores={path: tuple(codes) for path, codes in ignores.items()},
        banned_api=tuple(banned),
    )


def is_glob(path: str) -> bool:
    return not _GLOB_CHARS.isdisjoint(path)


def parse_findings(raw: str, root: Path) -> list[Finding]:
    items = json.loads(raw)
    if not isinstance(items, list):
        raise RuffOutputError(f"expected a JSON list, got {type(items).__name__}")
    findings: list[Finding] = []
    for item in items:
        filename = item.get("filename") if isinstance(item, dict) else None
        code = item.get("code") if isinstance(item, dict) else None
        if not isinstance(filename, str) or not isinstance(code, str):
            raise RuffOutputError(f"finding without a filename and code: {item!r}")
        path = Path(filename).resolve().relative_to(root).as_posix()
        findings.append(Finding(path=path, code=code))
    return findings


def run_ruff(root: Path, policy: Mapping[str, Sequence[str]]) -> list[Finding]:
    table = ", ".join(
        f"{json.dumps(k)} = {json.dumps(list(v))}" for k, v in policy.items()
    )
    result = subprocess.run(
        [
            find_ruff_bin(),
            "check",
            "--no-cache",
            "--exit-zero",
            "--output-format",
            "json",
            "--config",
            f"lint.per-file-ignores = {{{table}}}",
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
        timeout=_RUFF_TIMEOUT_SECONDS,
    )
    if result.returncode != 0:
        raise RuffOutputError(
            f"ruff exited {result.returncode}: {result.stderr.strip()}"
        )
    return parse_findings(result.stdout, root)


def stale_entries(
    root: Path,
    ignores: Mapping[str, Sequence[str]],
    findings: Iterable[Finding],
) -> list[Problem]:
    seen = set(findings)
    problems: list[Problem] = []
    for path, codes in ignores.items():
        if is_glob(path):
            continue
        if not (root / path).is_file():
            problems.append(
                Problem(path, "is listed in per-file-ignores but is not a file")
            )
            continue
        problems.extend(
            Problem(path, f"{code} is ignored here but has no finding")
            for code in codes
            if Finding(path, code) not in seen
        )
    return problems


def _called_name(call: ast.Call) -> str | None:
    match call.func:
        case ast.Name(id=name) | ast.Attribute(attr=name):
            return name
    return None


def _is_banned(module: str, banned: Sequence[str]) -> bool:
    return any(module == b or module.startswith(f"{b}.") for b in banned)


def _banned_module(node: ast.AST, banned: Sequence[str]) -> str | None:
    if not isinstance(node, ast.Call) or _called_name(node) not in _DYNAMIC_IMPORTERS:
        return None
    names = [kw.value for kw in node.keywords if kw.arg == "name"]
    match [*node.args[:1], *names]:
        case [ast.Constant(value=str(module)), *_] if _is_banned(module, banned):
            return module
    return None


def banned_dynamic_imports(root: Path, banned: Sequence[str]) -> list[Problem]:
    problems: list[Problem] = []
    files = sorted(f for d in _SCANNED_DIRS for f in (root / d).rglob("*.py"))
    for file in files:
        relative = file.relative_to(root).as_posix()
        try:
            tree = ast.parse(file.read_text(), filename=str(file))
        except SyntaxError as error:
            problems.append(
                Problem(f"{relative}:{error.lineno}", f"could not parse: {error.msg}")
            )
            continue
        hits = [
            (node.lineno, module)
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and (module := _banned_module(node, banned)) is not None
        ]
        problems.extend(
            Problem(f"{relative}:{line}", f"loads banned module {module!r} dynamically")
            for line, module in sorted(hits)
        )
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    root = parser.parse_args(argv).root.resolve()

    config = load_config(root)
    policy = {p: c for p, c in config.per_file_ignores.items() if is_glob(p)}
    findings = run_ruff(root, policy)
    problems = stale_entries(root, config.per_file_ignores, findings)
    problems += banned_dynamic_imports(root, config.banned_api)

    for problem in problems:
        print(f"{problem.location}: {problem.message}")
    if problems:
        print(f"{len(problems)} problem(s) in the Ruff baseline")
        return 1
    print(f"Ruff baseline is current ({len(findings)} findings outside policy globs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
