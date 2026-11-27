"""The B2 merge gate: offline checks, line budgets and the scope fence.

    uv run python scripts/b2/fast_checks.py [--full] < /dev/null

Run it from the worktree to check. It waits for one of SLOTS check slots,
because the checks use every core. A slot is a lock on a file in SLOT_DIR in
scratch, never in the shared git folder, which is the main checkout's .git
where B1 runs. The system frees the lock when the process ends. If no slot frees up
within MAX_WAIT_SECONDS, it exits 3 without running anything. Run it again.

It then runs the offline checks and two diff checks against a base. On a
branch the base is the merge base with b2. On b2 it is HEAD^1, which is b2
before the last `git merge --no-ff`, so two branches that each pass but
together go over a budget fail on b2. That failure says what happens next: the
lead does not push b2, writes a blocked.md entry, and the next branch for that
package cuts lines.

- Line budgets: Python lines under src/ and tests/ per package. A package
  fails when its count rises and ends over its budget. When the branch adds
  source lines, the lines it adds may hold at most TEST_RATIO test lines per
  source line.
- Test scope: pytest runs only the test folders for the paths that changed
  since the base, plus the root tests and tests/scripts/test_b2_*.py. A change
  under src/pharma_<x>/ also runs the folders of every package above x in the
  import-linter layers in pyproject.toml, since those may import it. A change
  to pyproject.toml, uv.lock, tests/conftest.py, tests/fixtures/ or any path
  with no rule runs the full suite, and so does --full. CI, each stage end and
  the tip before the tag pass --full. The scope line names what ran.
- Scope fence, on wp/<name> branches only: every changed path must be in the
  brief docs/b2/briefs/<name>.md on b2. Its ```paths block lists the paths. A
  listed path also covers the matching tests/ paths, and every file the brief
  names under docs/ is covered. A docs name counts only when it
  has a file extension. The plan doc, the approval record, the lead's board,
  audit log and blocked.md, and docs/b2/briefs/ belong to the lead, so no
  branch may change them. pyproject.toml and uv.lock may change only to remove
  lines, which is how a dependency removal looks.

The full block goes to .fast-checks.txt. Its top says which commit was checked
and whether the tree was clean, and its last line is CLEAN or NOT CLEAN. A tree
with uncommitted changes is NOT CLEAN. Exit
0 is CLEAN, 1 is NOT CLEAN and 2 is a bad argument.
"""

from __future__ import annotations

import fcntl
import re
import subprocess
import sys
import time
import tomllib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import IO

SLOTS = 2
MAX_WAIT_SECONDS = 360
POLL_SECONDS = 5
NO_SLOT_EXIT = 3
STEP_TIMEOUT = 1500
OUTPUT_NAME = ".fast-checks.txt"
SLOT_DIR = Path.home() / "projects/neo4j-field/semantic-pharma-b2-scratch/check-slots"
LEAD_BRANCH = "b2"
BUILDER_PREFIX = "wp/"
TEST_RATIO = 1.2
DEPENDENCY_FILES = ("pyproject.toml", "uv.lock")
NEVER_FENCED = (
    "docs/plans/fix-benchmarking-plan.md",
    "docs/b2/approval.md",
    "docs/b2/board.md",
    "docs/b2/audit-log.md",
    "docs/b2/blocked.md",
    "docs/b2/briefs/",
)
KIT_DIRS = ("scripts/b2", "scripts/live", ".claude/hooks")
PYTEST = ("uv", "run", "pytest", "-q")
FULL_FLAG = "--full"
# A change here runs the full suite: shared test setup and the dependencies.
FULL_PATHS = (
    "pyproject.toml",
    "uv.lock",
    "tests/conftest.py",
    "tests/azure_replay.py",
    "tests/fixtures/",
)
# Paths whose tests live in tests/scripts/.
SCRIPT_PATHS = ("scripts/", ".claude/", ".github/", "CLAUDE.md")
SCRIPT_TESTS = "tests/scripts/"
# Always run: cheap, and test_b2_launch.py reads docs/b2/approval.md.
ALWAYS = ("tests/test_*.py", "tests/scripts/test_b2_*.py")
# The checks after pytest, whose command depends on the test scope.
CHECKS = (
    ("ruff check", ("uv", "run", "ruff", "check")),
    ("ruff format", ("uv", "run", "ruff", "format", "--check")),
    ("mypy", ("uv", "run", "mypy")),
    ("mypy kit", ("uv", "run", "mypy", "--strict", *KIT_DIRS)),
    ("import contracts", ("uv", "run", "lint-imports")),
)
# Package: (source budget, test budget). None means no budget.
BUDGETS: dict[str, tuple[int | None, int | None]] = {
    "infra": (7800, 5250),
    "semantic": (5100, 3450),
    "eval": (3400, 2300),
    "data": (2200, 1500),
    "load": (1200, 800),
    "settings": (300, 200),
    "scripts": (None, None),
    "root": (None, 500),
}
B2_OVER_BUDGET = (
    "the merged branches together go over: do not push b2, write a blocked.md "
    "entry, and the next branch for that package cuts lines"
)
PACKAGE = re.compile(r"(src|tests)/(?:pharma_([a-z]+)|(scripts))[/_]")
DOCS_NAMED = re.compile(r"docs/[\w./-]*\w")


def git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=root, capture_output=True, text=True, check=True
    ).stdout.strip()


def take_slot(folder: Path, slots: int) -> IO[str] | None:
    """Lock the first free slot file and return it, or None when all are taken."""
    folder.mkdir(parents=True, exist_ok=True)
    for n in range(slots):
        handle = (folder / f"slot-{n}").open("a")
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            handle.close()
            continue
        return handle
    return None


def wait_for_slot(
    folder: Path,
    slots: int = SLOTS,
    max_wait: float = MAX_WAIT_SECONDS,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> IO[str] | None:
    """Poll for a slot until max_wait seconds pass. None means none came free."""
    started = clock()
    while (handle := take_slot(folder, slots)) is None:
        if clock() - started >= max_wait:
            return None
        sleep(POLL_SECONDS)
    return handle


def package(path: str) -> tuple[str, str] | None:
    """(package, "src" or "tests") for a Python file the budgets count."""
    if not path.endswith(".py"):
        return None
    if match := PACKAGE.match(path):
        kind, name, scripts = match.groups()
        return (name or scripts, kind)
    if path.startswith("tests/") and path.count("/") == 1:
        return ("root", "tests")
    return None


def line_counts(root: Path, rev: str) -> Counter[tuple[str, str]]:
    """Lines per (package, kind) at rev. git grep exits 1 when no file matches."""
    cmd = ["git", "grep", "-c", "", rev, "--", "src", "tests"]
    run = subprocess.run(cmd, cwd=root, capture_output=True, text=True, check=False)
    if run.returncode not in (0, 1):
        raise subprocess.CalledProcessError(run.returncode, cmd, run.stdout, run.stderr)
    counts: Counter[tuple[str, str]] = Counter()
    for line in run.stdout.splitlines():
        _, path, count = line.rsplit(":", 2)
        if key := package(path):
            counts[key] += int(count)
    return counts


def budget_failures(
    base: Counter[tuple[str, str]], head: Counter[tuple[str, str]]
) -> list[str]:
    """A package fails when its count rises and ends over its budget."""
    failures = []
    for name, limits in BUDGETS.items():
        for kind, limit in zip(("src", "tests"), limits, strict=True):
            was, now = base[(name, kind)], head[(name, kind)]
            if limit is not None and now > was and now > limit:
                failures.append(f"{name} {kind} {was} -> {now}, budget {limit}")
    return failures


def added_lines(root: Path, base: str) -> tuple[int, int]:
    """Python source and test lines the branch adds."""
    out = git(
        root, "diff", "--numstat", "--no-renames", base, "HEAD", "--", "src", "tests"
    )
    added = {"src": 0, "tests": 0}
    for line in out.splitlines():
        plus, _, path = line.split("\t")
        if plus != "-" and (key := package(path)):
            added[key[1]] += int(plus)
    return added["src"], added["tests"]


def ratio_failures(src: int, tests: int) -> list[str]:
    """The test ratio holds only for a branch that adds source lines."""
    if src > 0 and tests > TEST_RATIO * src:
        return [f"adds {tests} test lines for {src} source lines, cap {TEST_RATIO}"]
    return []


def test_dir(path: str) -> str | None:
    """The tests/ folder for a listed source path, with a trailing slash."""
    parts = path.split("/")
    if parts[0] == "scripts":
        return "tests/scripts/"
    if parts[0] != "src" or len(parts) < 2 or not parts[1].startswith("pharma_"):
        return None
    name = parts[1]
    if name == "pharma_semantic" and len(parts) > 2 and "." not in parts[2]:
        name = f"{name}_{parts[2]}"
    return f"tests/{name}/"


def brief_paths(brief: str) -> list[str]:
    """The paths a brief allows: its paths block, their tests and named docs."""
    block = re.search(r"```paths\n(.*?)```", brief, re.DOTALL)
    listed = block.group(1).split() if block else []
    tests = [t for t in map(test_dir, listed) if t]
    docs = [d for d in DOCS_NAMED.findall(brief) if "." in Path(d).name]
    return listed + tests + docs


def covered(path: str, allowed: str) -> bool:
    """A folder entry covers what is under it, and a file entry only itself."""
    if allowed.endswith("/") or "." not in Path(allowed).name:
        return path.startswith(allowed.rstrip("/") + "/")
    return path == allowed


def gains_lines(diff: str) -> bool:
    lines = diff.splitlines()
    return any(ln.startswith("+") and not ln.startswith("+++") for ln in lines)


def fence_failures(
    changed: list[str], allowed: list[str], diffs: dict[str, str]
) -> list[str]:
    """Changed paths outside the brief, and dependency files that gain lines."""
    failures = []
    for path in changed:
        if path in DEPENDENCY_FILES:
            if gains_lines(diffs[path]):
                failures.append(f"{path} may only lose lines, for a dependency removal")
        elif any(covered(path, n) for n in NEVER_FENCED) or not any(
            covered(path, a) for a in allowed
        ):
            failures.append(f"{path} is outside the brief")
    return failures


def base_rev(root: Path, branch: str) -> str:
    """HEAD^1 on b2, else the merge base with b2."""
    if branch == LEAD_BRANCH:
        return git(root, "rev-parse", "HEAD^1")
    return git(root, "merge-base", LEAD_BRANCH, "HEAD")


def layer_names(contract: dict[str, object]) -> list[list[str]]:
    """An import-linter layers list, top first, with each "a | b" split."""
    layers = contract["layers"]
    if not isinstance(layers, list):
        raise TypeError(f"contract {contract['id']} has no layers list")
    return [[name.strip() for name in str(layer).split("|")] for layer in layers]


def import_layers(root: Path) -> tuple[list[list[str]], list[list[str]]]:
    """The top-level and pharma_semantic layers. A missing contract raises."""
    data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    by_id = {c["id"]: c for c in data["tool"]["importlinter"]["contracts"]}
    return layer_names(by_id["top-layers"]), layer_names(by_id["semantic-layers"])


def importers(layers: list[list[str]], name: str) -> list[str] | None:
    """name and every module above it, which may import it. Siblings in its own
    layer are independent. None when name is in no layer."""
    for i, layer in enumerate(layers):
        if name in layer:
            return [n for above in layers[:i] for n in above] + [name]
    return None


def source_tests(
    parts: list[str], top: list[list[str]], semantic: list[list[str]]
) -> set[str] | None:
    """Test folders for a changed src/ path. None means no rule fits."""
    found = importers(top, parts[1]) if len(parts) > 2 else None
    if found is None:
        return None
    folders = {f"tests/{pkg}/" for pkg in found if pkg != "pharma_semantic"}
    if "pharma_semantic" in found:
        sub = parts[2] if parts[1] == "pharma_semantic" and len(parts) > 3 else ""
        subs = importers(semantic, sub) if sub else None
        every = [n for layer in semantic for n in layer]
        folders |= {f"tests/pharma_semantic_{s}/" for s in subs or every}
    return folders


def pytest_scope(
    changed: list[str], top: list[list[str]], semantic: list[list[str]]
) -> tuple[list[str] | None, str]:
    """(test folders, why). None folders means the full suite."""
    folders: set[str] = set()
    for path in changed:
        parts = path.split("/")
        if parts[0] == "docs":
            continue
        if any(covered(path, p) for p in FULL_PATHS):
            return None, f"full, {path} changed"
        if any(covered(path, p) for p in SCRIPT_PATHS):
            folders.add(SCRIPT_TESTS)
        elif parts[0] == "tests" and len(parts) > 2:
            folders.add(f"tests/{parts[1]}/")
        elif parts[0] == "tests" and parts[1].startswith("test_"):
            continue
        elif parts[0] == "src" and (found := source_tests(parts, top, semantic)):
            folders |= found
        else:
            return None, f"full, no test rule for {path}"
    return sorted(folders), "changed: " + (", ".join(sorted(folders)) or "none")


def pytest_command(root: Path, base: str, full: bool) -> tuple[tuple[str, ...], str]:
    """The pytest command for the changes since base, and the scope line."""
    if full:
        return PYTEST, f"full, {FULL_FLAG}"
    changed = git(root, "diff", "--name-only", "--no-renames", base, "HEAD")
    folders, why = pytest_scope(changed.splitlines(), *import_layers(root))
    if folders is None:
        return PYTEST, why
    present = [f for f in folders if (root / f).is_dir()]
    always = sorted(
        p.relative_to(root).as_posix() for g in ALWAYS for p in root.glob(g)
    )
    extra = [p for p in always if not any(p.startswith(f) for f in present)]
    return (*PYTEST, *present, *extra), f"{why}, plus the root and test_b2_* tests"


def diff_checks(root: Path, branch: str) -> list[tuple[str, list[str]]]:
    on_b2 = branch == LEAD_BRANCH
    base = base_rev(root, branch)
    budgets = budget_failures(line_counts(root, base), line_counts(root, "HEAD"))
    if on_b2 and budgets:
        budgets.append(B2_OVER_BUDGET)
    results = [
        ("line budgets", budgets),
        ("test ratio", ratio_failures(*added_lines(root, base))),
    ]
    if branch.startswith(BUILDER_PREFIX):
        name = branch.removeprefix(BUILDER_PREFIX)
        rel = f"docs/b2/briefs/{name}.md"
        try:
            brief = git(root, "show", f"{LEAD_BRANCH}:{rel}")
        except subprocess.CalledProcessError:
            return [*results, ("scope fence", [f"no brief {rel} on {LEAD_BRANCH}"])]
        changed = git(root, "diff", "--name-only", "--no-renames", base, "HEAD")
        diffs = {f: git(root, "diff", base, "HEAD", "--", f) for f in DEPENDENCY_FILES}
        fence = fence_failures(changed.splitlines(), brief_paths(brief), diffs)
        results.append(("scope fence", fence))
    return results


def run_checks(
    root: Path, checks: tuple[tuple[str, tuple[str, ...]], ...]
) -> list[tuple[str, list[str]]]:
    results = []
    for name, cmd in checks:
        try:
            run = subprocess.run(
                cmd,
                cwd=root,
                capture_output=True,
                text=True,
                check=False,
                stdin=subprocess.DEVNULL,
                timeout=STEP_TIMEOUT,
            )
        except subprocess.TimeoutExpired:
            results.append((name, [f"timed out after {STEP_TIMEOUT}s"]))
            continue
        tail = (run.stdout + run.stderr).strip().splitlines()[-15:]
        results.append((name, [] if run.returncode == 0 else tail or ["failed"]))
    return results


def render(
    tip: str, dirty: bool, results: list[tuple[str, list[str]]], scope: str = ""
) -> list[str]:
    tree = "clean"
    if dirty:
        tree = "UNCOMMITTED CHANGES: these results are not for the tip"
    lines = [f"tip: {tip}", f"tree: {tree}", f"pytest scope: {scope}", ""]
    failed = ["uncommitted changes"] if dirty else []
    failed += [name for name, problems in results if problems]
    for name, problems in results:
        lines.append(f"  {'FAIL' if problems else 'ok  '} {name}")
        lines += [f"         {p}" for p in problems]
    lines.append(f"NOT CLEAN: failed: {'; '.join(failed)}" if failed else "CLEAN")
    return lines


def main(argv: list[str]) -> int:
    if argv not in ([], [FULL_FLAG]):
        print(f"usage: fast_checks.py [{FULL_FLAG}]", file=sys.stderr)
        return 2
    root = Path(git(Path.cwd(), "rev-parse", "--show-toplevel"))
    slot = wait_for_slot(SLOT_DIR)
    if slot is None:
        print(f"no check slot came free in {MAX_WAIT_SECONDS}s, so nothing ran")
        return NO_SLOT_EXIT
    with slot:
        tip = git(root, "rev-parse", "HEAD")
        dirty = bool(git(root, "status", "--porcelain"))
        branch = git(root, "branch", "--show-current")
        pytest, scope = pytest_command(root, base_rev(root, branch), bool(argv))
        checks = (("pytest", pytest), *CHECKS)
        results = run_checks(root, checks) + diff_checks(root, branch)
    lines = render(tip, dirty, results, scope)
    (root / OUTPUT_NAME).write_text("\n".join(lines) + "\n")
    print("\n".join([*lines[:3], *(ln for ln in lines if "FAIL" in ln), lines[-1]]))
    return 0 if lines[-1] == "CLEAN" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
