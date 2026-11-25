"""Fail when a mypy ignore_errors override lists a module that has no file.

mypy says nothing when a module in [[tool.mypy.overrides]] matches no file, so an
entry for a renamed or deleted file stays listed unnoticed. mypy's own
warn_unused_configs is not a gate: it reports only with incremental mode off,
prints a note with exit status 0, and also lists a third-party entry when no
imported module matches it.

A module is current when it names a module or package under one of the mypy_path
roots. A trailing `.*` matches the module itself or any module below it, as in
mypy. A `*` anywhere else is reported, because this script cannot resolve it.

Known limit: each root is checked on its own, so with mypy_path "src:." the entry
src.pkg.mod passes because src/pkg/mod.py exists under ".". mypy names that file
pkg.mod from the nearer src root and never applies the entry.

Usage: uv run python scripts/check_mypy_overrides.py [--root DIR]
"""

import argparse
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from pydantic import BaseModel, ConfigDict, ValidationError

_SUFFIXES = (".py", ".pyi")
_BELOW = ".*"


class OverrideConfigError(ValueError):
    """[tool.mypy] in pyproject.toml does not have the expected shape."""


class Override(BaseModel):
    model_config = ConfigDict(frozen=True)

    module: str | list[str]
    ignore_errors: bool = False

    @property
    def modules(self) -> tuple[str, ...]:
        return (self.module,) if isinstance(self.module, str) else tuple(self.module)


class MypyConfig(BaseModel):
    model_config = ConfigDict(frozen=True)

    mypy_path: str | list[str] = "."
    overrides: list[Override] = []

    @property
    def roots(self) -> tuple[str, ...]:
        # mypy splits a mypy_path string on commas and colons.
        parts = (
            self.mypy_path.replace(",", ":").split(":")
            if isinstance(self.mypy_path, str)
            else self.mypy_path
        )
        return tuple(part.strip() for part in parts if part.strip())


@dataclass(frozen=True)
class Problem:
    module: str
    message: str


def load_config(root: Path) -> MypyConfig:
    with (root / "pyproject.toml").open("rb") as f:
        tool = tomllib.load(f).get("tool", {})
    try:
        return MypyConfig.model_validate(tool.get("mypy", {}))
    except ValidationError as error:
        raise OverrideConfigError(f"[tool.mypy] in pyproject.toml: {error}") from error


def _module_file_exists(root: Path, module: str) -> bool:
    base = root.joinpath(*module.split("."))
    return any(
        path.is_file()
        for suffix in _SUFFIXES
        for path in (base.with_name(base.name + suffix), base / f"__init__{suffix}")
    )


def _has_module_below(root: Path, package: str) -> bool:
    folder = root.joinpath(*package.split("."))
    return folder.is_dir() and any(
        path.is_file() for suffix in _SUFFIXES for path in folder.rglob(f"*{suffix}")
    )


def matches_a_file(roots: Sequence[Path], module: str) -> bool:
    if module.endswith(_BELOW):
        package = module.removesuffix(_BELOW)
        return any(
            _module_file_exists(root, package) or _has_module_below(root, package)
            for root in roots
        )
    return any(_module_file_exists(root, module) for root in roots)


def stale_modules(root: Path, config: MypyConfig) -> list[Problem]:
    roots = [root / part for part in config.roots]
    where = ", ".join(config.roots)
    problems: list[Problem] = []
    for override in config.overrides:
        if not override.ignore_errors:
            continue
        for module in override.modules:
            if "*" in module.removesuffix(_BELOW):
                problems.append(
                    Problem(
                        module,
                        "has a * this check cannot resolve; "
                        "only a trailing .* is supported",
                    )
                )
            elif not matches_a_file(roots, module):
                problems.append(
                    Problem(
                        module,
                        "is in an ignore_errors override but matches "
                        f"no file under {where}",
                    )
                )
    return problems


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd())
    root = parser.parse_args(argv).root.resolve()

    problems = stale_modules(root, load_config(root))

    for problem in problems:
        print(f"pyproject.toml: {problem.module}: {problem.message}")
    if problems:
        print(f"{len(problems)} stale module(s) in the mypy overrides")
        return 1
    print("mypy ignore_errors overrides are current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
