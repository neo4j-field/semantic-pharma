"""Behavior of scripts/b2/fast_checks.py, the B2 merge gate."""

import importlib.util
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import pytest

_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "b2" / "fast_checks.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("b2_fast_checks", _SCRIPT)
    if spec is None or spec.loader is None:
        raise ImportError(_SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


fc = _load()


def test_no_slot_after_the_wait(tmp_path: Path) -> None:
    held = [fc.take_slot(tmp_path, 2) for _ in range(2)]
    ticks = iter(range(0, 1000, 100))
    got = fc.wait_for_slot(tmp_path, 2, 300, lambda _: None, lambda: next(ticks))
    assert got is None
    held[0].close()
    got = fc.wait_for_slot(tmp_path, 2, 300, lambda _: None, lambda: next(ticks))
    assert got is not None
    got.close()
    held[1].close()


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("src/pharma_eval/agent/runner.py", ("eval", "src")),
        ("tests/pharma_semantic_neo4j/test_x.py", ("semantic", "tests")),
        ("tests/scripts/test_b2_guard.py", ("scripts", "tests")),
        ("tests/test_root.py", ("root", "tests")),
        ("src/pharma_eval/data.yaml", None),
        ("docs/b2/board.md", None),
    ],
)
def test_package(path: str, expected: tuple[str, str] | None) -> None:
    assert fc.package(path) == expected


@pytest.mark.parametrize(
    ("was", "now", "fails"),
    [(3000, 3500, True), (3500, 3500, False), (3600, 3500, False), (100, 3300, False)],
)
def test_budget_fails_only_on_a_rise_over_budget(
    was: int, now: int, fails: bool
) -> None:
    base = Counter({("eval", "src"): was, ("scripts", "src"): 0})
    head = Counter({("eval", "src"): now, ("scripts", "src"): 99999})
    assert bool(fc.budget_failures(base, head)) is fails


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (
            "src/pharma_semantic/databricks/genie.py",
            "tests/pharma_semantic_databricks/",
        ),
        ("src/pharma_semantic/neo4j/", "tests/pharma_semantic_neo4j/"),
        ("src/pharma_semantic/__init__.py", "tests/pharma_semantic/"),
        ("src/pharma_eval/agent/", "tests/pharma_eval/"),
        ("scripts/runs/phase-check.sh", "tests/scripts/"),
        ("docs/b2/x.md", None),
        ("src/other/x.py", None),
    ],
)
def test_test_dir(path: str, expected: str | None) -> None:
    assert fc.test_dir(path) == expected


BRIEF = """# Brief eval-fix

Owns these paths. See docs/b2/notes/eval.md, docs/plans/fix-benchmarking-plan.md
and docs/b2/approval.md. Log it in docs/b2/board.md, docs/b2/blocked.md,
docs/b2/audit-log.md and docs/b2/briefs/x.md. Notes live under docs/b2.

```paths
src/pharma_eval/agent/
src/pharma_eval/cli.py
```
"""

# (changed path, outside the fence)
FENCE_CASES = [
    ("src/pharma_eval/agent/runner.py", False),
    ("src/pharma_eval/cli.py", False),
    ("src/pharma_eval/cli_more.py", True),
    ("tests/pharma_eval/test_runner.py", False),
    ("tests/pharma_evalx/test_runner.py", True),
    ("docs/b2/notes/eval.md", False),
    ("docs/plans/fix-benchmarking-plan.md", True),
    ("docs/b2/approval.md", True),
    ("docs/b2/board.md", True),
    ("docs/b2/blocked.md", True),
    ("docs/b2/audit-log.md", True),
    ("docs/b2/briefs/x.md", True),
    ("docs/b2/other.md", True),
    ("src/pharma_infra/core/sql.py", True),
    ("pyproject.toml", False),
    ("uv.lock", True),
]


@pytest.mark.parametrize(("path", "outside"), FENCE_CASES)
def test_fence(path: str, outside: bool) -> None:
    diffs = {"pyproject.toml": "--- a\n+++ b\n-old = 1\n", "uv.lock": "+new = 1\n"}
    failures = fc.fence_failures([path], fc.brief_paths(BRIEF), diffs)
    assert bool(failures) is outside


def test_render_marks_dirty_trees_and_failures() -> None:
    lines = fc.render("abc", dirty=True, results=[("pytest", []), ("mypy", ["x"])])
    assert lines[1].startswith("tree: UNCOMMITTED")
    assert lines[-1] == "NOT CLEAN: failed: uncommitted changes; mypy"
    dirty_only = fc.render("abc", dirty=True, results=[("pytest", [])])
    assert dirty_only[-1] == "NOT CLEAN: failed: uncommitted changes"
    assert fc.render("abc", dirty=False, results=[("pytest", [])])[-1] == "CLEAN"


@pytest.mark.parametrize(
    ("src", "tests", "fails"),
    [(10, 12, False), (10, 13, True), (0, 500, False), (1, 10, True)],
)
def test_ratio_only_when_source_lines_are_added(
    src: int, tests: int, fails: bool
) -> None:
    assert bool(fc.ratio_failures(src, tests)) is fails


def test_scripts_tests_have_no_budget() -> None:
    base = Counter({("scripts", "tests"): 0})
    head = Counter({("scripts", "tests"): 99999})
    assert fc.budget_failures(base, head) == []


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def test_diff_checks_on_a_builder_branch(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b2")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "docs/b2/briefs").mkdir(parents=True)
    (tmp_path / "docs/b2/briefs/x.md").write_text(BRIEF)
    (tmp_path / "src/pharma_eval").mkdir(parents=True)
    (tmp_path / "src/pharma_eval/cli.py").write_text("x = 1\n")
    _git(tmp_path, "add", "docs", "src")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "switch", "-q", "-c", "wp/x")
    (tmp_path / "tests/pharma_eval").mkdir(parents=True)
    (tmp_path / "tests/pharma_eval/test_a.py").write_text("x = 1\n" * 10)
    (tmp_path / "src/pharma_infra").mkdir(parents=True)
    (tmp_path / "src/pharma_infra/a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "src", "tests")
    _git(tmp_path, "commit", "-q", "-m", "work")
    results = dict(fc.diff_checks(tmp_path, "wp/x"))
    assert results["line budgets"] == []
    assert results["test ratio"] == ["adds 10 test lines for 1 source lines, cap 1.2"]
    assert results["scope fence"] == ["src/pharma_infra/a.py is outside the brief"]


def test_line_counts_on_a_tree_with_no_python(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b2")
    (tmp_path / "README.md").write_text("x\n")
    _git(tmp_path, "add", "README.md")
    _git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@example.com",
         "-c", "commit.gpgsign=false", "commit", "-q", "-m", "base")  # fmt: skip
    assert fc.line_counts(tmp_path, "HEAD") == Counter()
    with pytest.raises(subprocess.CalledProcessError):
        fc.line_counts(tmp_path, "no-such-rev")


def _commit_file(root: Path, path: str, lines: int, message: str) -> None:
    (root / path).parent.mkdir(parents=True, exist_ok=True)
    (root / path).write_text("x = 1\n" * lines)
    _git(root, "add", path)
    _git(root, "commit", "-q", "-m", message)


def test_b2_fails_when_two_passing_branches_go_over_together(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b2")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    _commit_file(tmp_path, "src/pharma_settings/a.py", 200, "base")
    for name in ("a", "b"):
        _git(tmp_path, "switch", "-q", "-c", f"wp/{name}", "b2")
        _commit_file(tmp_path, f"src/pharma_settings/{name}2.py", 90, name)
        assert dict(fc.diff_checks(tmp_path, f"wp/{name}"))["line budgets"] == []
    _git(tmp_path, "switch", "-q", "b2")
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "merge a", "wp/a")
    assert dict(fc.diff_checks(tmp_path, "b2"))["line budgets"] == []
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "merge b", "wp/b")
    assert dict(fc.diff_checks(tmp_path, "b2"))["line budgets"] == [
        "settings src 290 -> 380, budget 300",
        fc.B2_OVER_BUDGET,
    ]


_REPO = _SCRIPT.parents[2]
TOP, SEMANTIC = fc.import_layers(_REPO)


@pytest.mark.parametrize(
    ("changed", "folders"),
    [
        (["docs/plans/x.md"], []),
        (["tests/test_env_scrub.py"], []),
        (["scripts/b2/duck.py", "CLAUDE.md"], ["tests/scripts/"]),
        ([".github/workflows/b2.yml"], ["tests/scripts/"]),
        (["tests/pharma_load/test_a.py"], ["tests/pharma_load/"]),
        (["src/pharma_infra/a.py"], ["tests/pharma_infra/"]),
        (["src/pharma_eval/a.py"], ["tests/pharma_eval/", "tests/pharma_infra/"]),
        (
            ["src/pharma_semantic/neo4j/a.py"],
            ["tests/pharma_data/", "tests/pharma_eval/", "tests/pharma_infra/",
             "tests/pharma_load/", "tests/pharma_semantic_neo4j/"],
        ),
        (
            ["src/pharma_semantic/shared/parity/x.yaml"],
            ["tests/pharma_data/", "tests/pharma_eval/", "tests/pharma_infra/",
             "tests/pharma_load/", "tests/pharma_semantic_databricks/",
             "tests/pharma_semantic_neo4j/", "tests/pharma_semantic_shared/"],
        ),
        (
            ["src/pharma_settings/a.py"],
            ["tests/pharma_data/", "tests/pharma_eval/", "tests/pharma_infra/",
             "tests/pharma_load/", "tests/pharma_semantic_databricks/",
             "tests/pharma_semantic_neo4j/", "tests/pharma_semantic_shared/",
             "tests/pharma_settings/"],
        ),
    ],
)  # fmt: skip
def test_scope_runs_the_changed_folders_and_their_importers(
    changed: list[str], folders: list[str]
) -> None:
    assert fc.pytest_scope(changed, TOP, SEMANTIC)[0] == folders


@pytest.mark.parametrize(
    "path",
    [
        "pyproject.toml",
        "uv.lock",
        "tests/conftest.py",
        "tests/azure_replay.py",
        "tests/fixtures/azure/a.json",
        "README.md",
        "src/pharma_new/a.py",
    ],
)
def test_scope_runs_the_full_suite_for_shared_setup_or_no_rule(path: str) -> None:
    folders, why = fc.pytest_scope(["scripts/b2/duck.py", path], TOP, SEMANTIC)
    assert folders is None
    assert path in why


def test_every_layer_has_a_test_folder() -> None:
    every = fc.pytest_scope(["src/pharma_settings/a.py"], TOP, SEMANTIC)[0]
    assert every
    assert all((_REPO / f).is_dir() for f in every)


def test_command_adds_the_always_tests_and_honors_full(
    tmp_path: Path,
) -> None:
    _git(tmp_path, "init", "-q", "-b", "b2")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "pyproject.toml").write_bytes((_REPO / "pyproject.toml").read_bytes())
    for path in (
        "tests/test_a.py",
        "tests/scripts/test_b2_x.py",
        "tests/pharma_infra/t.py",
    ):
        _commit_file(tmp_path, path, 1, path)
    base = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tmp_path, check=True,
                          capture_output=True, text=True).stdout.strip()  # fmt: skip
    _commit_file(tmp_path, "src/pharma_infra/a.py", 1, "work")
    cmd, scope = fc.pytest_command(tmp_path, base, full=False)
    assert cmd == (*fc.PYTEST, "tests/pharma_infra/", "tests/scripts/test_b2_x.py",
                   "tests/test_a.py")  # fmt: skip
    assert scope.startswith("changed: tests/pharma_infra/")
    _commit_file(tmp_path, "tests/scripts/test_b2_x.py", 2, "kit")
    cmd, _ = fc.pytest_command(tmp_path, base, full=False)
    assert "tests/scripts/test_b2_x.py" not in cmd
    assert "tests/scripts/" in cmd
    assert fc.pytest_command(tmp_path, base, full=True) == (fc.PYTEST, "full, --full")


def test_render_names_the_pytest_scope() -> None:
    lines = fc.render(
        "abc", dirty=False, results=[("pytest", [])], scope="full, --full"
    )
    assert lines[2] == "pytest scope: full, --full"


def test_main_refuses_an_unknown_argument(capsys: pytest.CaptureFixture[str]) -> None:
    assert fc.main(["--fast"]) == 2
    assert "usage" in capsys.readouterr().err
