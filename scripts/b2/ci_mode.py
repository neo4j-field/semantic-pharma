"""Pick the CI mode for one push of b3 or an op/b3-<name> branch.

    python3 scripts/b2/ci_mode.py <branch> < /dev/null >> "$GITHUB_OUTPUT"

It diffs HEAD against its merge base with b3 and prints `mode=<name>`,
`script=<path>` and `test=<path>`. The modes:

- docs: every changed path is under docs/;
- light: one Python script under scripts/ changed, alone or with its own test
  file, tests/scripts/test_<folder>_<name>.py or else tests/scripts/test_<name>.py;
- full: the b3 tip, an empty diff and every other diff.

It needs only the standard library, so CI runs it before uv is set up.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

LEAD_BRANCH = "b3"


@dataclass(frozen=True)
class Mode:
    name: str
    script: str = ""
    test: str = ""

    def lines(self) -> str:
        return f"mode={self.name}\nscript={self.script}\ntest={self.test}\n"


FULL = Mode("full")


def own_tests(script: str) -> list[str]:
    """The test files a script under scripts/ may have, in the order tried."""
    path = PurePosixPath(script)
    names = [f"test_{path.stem}.py"]
    if path.parent != PurePosixPath("scripts"):
        names.insert(0, f"test_{path.parent.name}_{path.stem}.py")
    return [f"tests/scripts/{name}" for name in names]


def classify(branch: str, paths: list[str], exists: Callable[[str], bool]) -> Mode:
    if branch == LEAD_BRANCH or not paths:
        return FULL
    if all(p.startswith("docs/") for p in paths):
        return Mode("docs")
    scripts = [p for p in paths if p.startswith("scripts/") and p.endswith(".py")]
    if len(scripts) != 1 or not exists(scripts[0]):
        return FULL
    test = next((t for t in own_tests(scripts[0]) if exists(t)), None)
    if test is None or set(paths) - {scripts[0], test}:
        return FULL
    return Mode("light", scripts[0], test)


def changed_paths(root: Path) -> list[str]:
    """The paths HEAD changes since its merge base with b3. A git failure raises."""

    def git(*args: str) -> str:
        done = subprocess.run(
            ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
        )
        return done.stdout

    base = git("merge-base", LEAD_BRANCH, "HEAD").strip()
    return git("diff", "--name-only", base, "HEAD").splitlines()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: ci_mode.py <branch>", file=sys.stderr)
        return 2
    root = Path.cwd()
    paths = [] if argv[0] == LEAD_BRANCH else changed_paths(root)
    mode = classify(argv[0], paths, lambda p: (root / p).is_file())
    sys.stdout.write(mode.lines())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
