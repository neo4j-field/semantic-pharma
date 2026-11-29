"""Pick the CI mode for one push of b3 or an op/b3-<name> branch.

    python3 scripts/b2/ci_mode.py op/b3-<name> < /dev/null >> "$GITHUB_OUTPUT"
    python3 scripts/b2/ci_mode.py b3 <before> < /dev/null >> "$GITHUB_OUTPUT"

An op/b3-<name> push diffs HEAD against its merge base with b3. A b3 push diffs
HEAD against before, the b3 tip the push replaced. It prints `mode=<name>`,
`script=<path>` and `test=<path>`. The modes:

- docs: every changed path is under docs/;
- light: one Python script under scripts/ changed, alone or with its own test
  file, tests/scripts/test_<folder>_<name>.py or else tests/scripts/test_<name>.py,
  when docs/b3/approval.md does not pin the script and no other tracked file
  under tests/, and no other tracked .py file under scripts/ or src/, names its
  stem as a word;
- full: an empty diff and every other diff, and a b3 push whose before is
  missing, all zeros, not a full commit hash, or not an ancestor of HEAD.

A rename counts as a delete of the old path and an add of the new one.
It needs only the standard library, so CI runs it before uv is set up.
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

LEAD_BRANCH = "b3"
APPROVAL = "docs/b3/approval.md"
# The same pin line that scripts/b2/launch.py checks.
PIN_LINE = re.compile(r"^[0-9a-f]{64}  (\S+)$", re.MULTILINE)
SHA = re.compile(r"[0-9a-f]{40}")


@dataclass(frozen=True)
class Mode:
    name: str
    script: str = ""
    test: str = ""

    def lines(self) -> str:
        return f"mode={self.name}\nscript={self.script}\ntest={self.test}\n"


FULL = Mode("full")


@dataclass(frozen=True)
class Tree:
    """What classify reads from the checkout, called only when it is needed."""

    exists: Callable[[str], bool]
    pinned: Callable[[], frozenset[str]]
    naming: Callable[[str], frozenset[str]]


def own_tests(script: str) -> list[str]:
    """The test files a script under scripts/ may have, in the order tried."""
    path = PurePosixPath(script)
    names = [f"test_{path.stem}.py"]
    if path.parent != PurePosixPath("scripts"):
        names.insert(0, f"test_{path.parent.name}_{path.stem}.py")
    return [f"tests/scripts/{name}" for name in names]


def classify(paths: list[str], tree: Tree) -> Mode:
    if not paths:
        return FULL
    if all(p.startswith("docs/") for p in paths):
        return Mode("docs")
    scripts = [p for p in paths if p.startswith("scripts/") and p.endswith(".py")]
    if len(scripts) != 1 or not tree.exists(scripts[0]):
        return FULL
    script = scripts[0]
    test = next((t for t in own_tests(script) if tree.exists(t)), None)
    if test is None or set(paths) - {script, test}:
        return FULL
    # A pinned script, or one another test or script loads, needs the whole suite.
    stem = PurePosixPath(script).stem
    if script in tree.pinned() or tree.naming(stem) - {script, test}:
        return FULL
    return Mode("light", script, test)


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(root), *args], check=True, capture_output=True, text=True
    )
    return done.stdout


def changed_paths(root: Path, base: str) -> list[str]:
    """The paths HEAD changes since base. A git failure raises."""
    return _git(root, "diff", "--no-renames", "--name-only", base, "HEAD").splitlines()


def branch_base(root: Path) -> str:
    """An op/b3-<name> branch's merge base with b3. A git failure raises."""
    return _git(root, "merge-base", LEAD_BRANCH, "HEAD").strip()


def lead_base(root: Path, before: str) -> str | None:
    """before when it is a commit HEAD descends from, else None. A zero, short,
    unknown or unrelated before, as on a new branch or a force push, is None."""
    if not SHA.fullmatch(before) or not before.strip("0"):
        return None
    done = subprocess.run(
        ["git", "-C", str(root), "merge-base", "--is-ancestor", before, "HEAD"],
        capture_output=True,
        check=False,
    )
    return before if done.returncode == 0 else None


def pinned_paths(root: Path) -> frozenset[str]:
    """The paths the approval record pins. A missing or empty record raises."""
    pins = frozenset(PIN_LINE.findall((root / APPROVAL).read_text(encoding="utf-8")))
    if not pins:
        raise ValueError(f"{APPROVAL} lists no pinned paths")
    return pins


def files_naming(root: Path, stem: str) -> frozenset[str]:
    """The tracked files under tests/, and the tracked .py files under scripts/
    and src/, that hold `stem` as a whole word."""
    word = re.compile(rf"\b{re.escape(stem)}\b".encode())
    tests = _git(root, "ls-files", "-z", "tests").split("\0")
    code = _git(root, "ls-files", "-z", "scripts", "src").split("\0")
    files = [f for f in tests if f] + [f for f in code if f.endswith(".py")]
    return frozenset(f for f in files if word.search((root / f).read_bytes()))


def disk_tree(root: Path) -> Tree:
    return Tree(
        lambda p: (root / p).is_file(),
        lambda: pinned_paths(root),
        lambda stem: files_naming(root, stem),
    )


def main(argv: list[str]) -> int:
    lead = bool(argv) and argv[0] == LEAD_BRANCH
    if not argv or len(argv) > (2 if lead else 1):
        print("usage: ci_mode.py op/b3-<name> | b3 [<before>]", file=sys.stderr)
        return 2
    root = Path.cwd()
    before = argv[1] if len(argv) == 2 else ""
    base = lead_base(root, before) if lead else branch_base(root)
    # An unknown b3 base gives no paths, and no paths run in full.
    paths = [] if base is None else changed_paths(root, base)
    mode = classify(paths, disk_tree(root))
    sys.stdout.write(mode.lines())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
