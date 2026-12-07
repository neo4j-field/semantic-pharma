"""Behavior of scripts/b2/fast_checks.py, the B2 merge gate."""

import importlib.util
import subprocess
import sys
from collections import Counter
from pathlib import Path
from types import ModuleType

import pytest
import yaml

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


def test_fast_checks_slots_sit_in_b3_scratch_and_the_base_is_b3() -> None:
    scratch = Path.home() / "projects" / "neo4j-field" / "semantic-pharma-b3-scratch"
    assert scratch / "check-slots" == fc.SLOT_DIR
    assert fc.LEAD_BRANCH == "b3"
    assert fc.BUILDER_PREFIX == "op/b3-"
    assert "do not push b3" in fc.B2_OVER_BUDGET
    for name in ("approval.md", "board.md", "audit-log.md", "blocked.md"):
        assert f"docs/b3/{name}" in fc.NEVER_FENCED
        assert f"docs/b2/{name}" in fc.NEVER_FENCED
    assert {"docs/b3/briefs/", "docs/b3/inputs/"} <= set(fc.NEVER_FENCED)
    assert "docs/plans/b3-plan.md" in fc.NEVER_FENCED
    assert "docs/plans/fix-benchmarking-plan.md" in fc.NEVER_FENCED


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


INFRA_SRC = fc.BUDGETS["infra"][0]


@pytest.mark.parametrize(
    ("was", "now", "fails"),
    [
        (INFRA_SRC - 400, INFRA_SRC + 100, True),
        (INFRA_SRC, INFRA_SRC, False),
        (INFRA_SRC + 200, INFRA_SRC + 100, False),
        (100, INFRA_SRC - 100, False),
    ],
)
def test_budget_fails_only_on_a_rise_over_budget(
    was: int, now: int, fails: bool
) -> None:
    base = Counter({("infra", "src"): was, ("scripts", "src"): 0})
    head = Counter({("infra", "src"): now, ("scripts", "src"): 99999})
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

Owns these paths. See docs/b2/notes/eval.md, docs/plans/b3-plan.md
and docs/b2/approval.md. Log it in docs/b2/board.md, docs/b2/blocked.md,
docs/b2/audit-log.md and docs/b2/briefs/x.md. Read docs/b2/inputs/x/data.csv.
Notes live under docs/b2. The b3 records: docs/b3/approval.md,
docs/b3/board.md, docs/b3/blocked.md, docs/b3/audit-log.md, docs/b3/briefs/x.md
and docs/b3/inputs/x/data.csv.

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
    ("docs/plans/b3-plan.md", True),
    ("docs/b2/approval.md", True),
    ("docs/b2/board.md", True),
    ("docs/b2/blocked.md", True),
    ("docs/b2/audit-log.md", True),
    ("docs/b2/briefs/x.md", True),
    ("docs/b2/inputs/x/data.csv", True),
    ("docs/b2/other.md", True),
    ("docs/b3/approval.md", True),
    ("docs/b3/board.md", True),
    ("docs/b3/blocked.md", True),
    ("docs/b3/audit-log.md", True),
    ("docs/b3/briefs/x.md", True),
    ("docs/b3/inputs/x/data.csv", True),
    ("src/pharma_infra/core/sql.py", True),
]

# (dependency file, its diff, outside the fence)
DEPENDENCY_CASES = [
    ("pyproject.toml", "--- a\n+++ b\n-old = 1\n", False),
    ("uv.lock", "+new = 1\n", True),
    ("pyproject.toml", '+    "certifi",\n', False),
    ("uv.lock", '+    { name = "certifi" },\n+    { name = "certifi" },\n', False),
    ("pyproject.toml", '+    "certifi",\n+    "httpx",\n', True),
    ("uv.lock", '-version = "0.28.1"\n+version = "0.28.2"\n', True),
]


@pytest.mark.parametrize(
    ("path", "diff", "outside"),
    [(path, "", outside) for path, outside in FENCE_CASES] + DEPENDENCY_CASES,
)
def test_fence(path: str, diff: str, outside: bool) -> None:
    failures = fc.fence_failures([path], fc.brief_paths(BRIEF), {path: diff})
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


def test_the_semantic_test_budget_only_warns() -> None:
    base = Counter({("semantic", "tests"): 9000})
    head = Counter({("semantic", "tests"): 9001})
    assert fc.budget_failures(base, head) == []
    assert fc.budget_failures(base, head, warn=True) == [
        "semantic tests 9000 -> 9001, budget 3450"
    ]
    name = f"line budgets{fc.WARNING}"
    lines = fc.render("abc", dirty=False, results=[(name, ["x"])])
    assert f"  WARN {name}" in lines
    assert lines[-1] == "CLEAN"


@pytest.mark.parametrize(
    "key", [("scripts", "tests"), ("eval", "src"), ("eval", "tests")]
)
def test_entries_with_no_budget_never_fail(key: tuple[str, str]) -> None:
    base = Counter({key: 0})
    head = Counter({key: 99999})
    assert fc.budget_failures(base, head) == []


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def test_diff_checks_on_a_builder_branch(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b3")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "docs/b3/briefs").mkdir(parents=True)
    (tmp_path / "docs/b3/briefs/x.md").write_text(BRIEF)
    (tmp_path / "src/pharma_eval").mkdir(parents=True)
    (tmp_path / "src/pharma_eval/cli.py").write_text("x = 1\n")
    _git(tmp_path, "add", "docs", "src")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "switch", "-q", "-c", "op/b3-x")
    (tmp_path / "tests/pharma_eval").mkdir(parents=True)
    (tmp_path / "tests/pharma_eval/test_a.py").write_text("x = 1\n" * 10)
    (tmp_path / "src/pharma_infra").mkdir(parents=True)
    (tmp_path / "src/pharma_infra/a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "src", "tests")
    _git(tmp_path, "commit", "-q", "-m", "work")
    results = dict(fc.diff_checks(tmp_path, "op/b3-x"))
    assert results["line budgets"] == []
    assert results["test ratio"] == ["adds 10 test lines for 1 source lines, cap 1.2"]
    assert results["scope fence"] == ["src/pharma_infra/a.py is outside the brief"]
    # An operator or old wp/ branch at the same commit gets no fence.
    _git(tmp_path, "branch", "op/x")
    operator = dict(fc.diff_checks(tmp_path, "op/x"))
    assert "scope fence" not in operator
    assert "scope fence" not in dict(fc.diff_checks(tmp_path, "wp/x"))
    assert operator["test ratio"] == results["test ratio"]


def test_line_counts_on_a_tree_with_no_python(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b3")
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


def test_the_ratio_counts_a_scripts_file_as_source(tmp_path: Path) -> None:
    """Kit fix, coordinator ruling 2026-12-07: scripts/ Python is source."""
    _git(tmp_path, "init", "-q", "-b", "b3")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    _commit_file(tmp_path, "src/pharma_infra/a.py", 1, "base")
    _commit_file(tmp_path, "scripts/live/x.py", 10, "script")
    _commit_file(tmp_path, "scripts/live/notes.md", 50, "not python")
    _commit_file(tmp_path, "tests/scripts/test_x.py", 12, "tests")
    assert fc.added_lines(tmp_path, "HEAD~3") == (10, 12)
    assert fc.ratio_failures(*fc.added_lines(tmp_path, "HEAD~3")) == []


def test_the_ratio_counts_gross_source_and_net_test_lines(tmp_path: Path) -> None:
    """Kit ruling, b3 bba4f7b2, with seq's review: a +75 -75 test refold adds no
    test lines, and a +20 -20 source refold still sets a cap."""
    _git(tmp_path, "init", "-q", "-b", "b3")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    _commit_file(tmp_path, "tests/scripts/test_x.py", 75, "base")
    _commit_file(tmp_path, "src/pharma_infra/b.py", 20, "base source")
    (tmp_path / "tests/scripts/test_x.py").write_text("y = 2\n" * 75)
    _git(tmp_path, "add", "tests")
    _commit_file(tmp_path, "src/pharma_infra/a.py", 10, "test refold")
    assert fc.added_lines(tmp_path, "HEAD~1") == (10, 0)
    _commit_file(tmp_path, "tests/scripts/test_y.py", 13, "13 net test lines")
    assert fc.ratio_failures(*fc.added_lines(tmp_path, "HEAD~2")) != []
    (tmp_path / "src/pharma_infra/b.py").write_text("y = 2\n" * 20)
    _git(tmp_path, "add", "src")
    _commit_file(tmp_path, "tests/scripts/test_z.py", 10, "source refold")
    assert fc.added_lines(tmp_path, "HEAD~1") == (20, 10)
    _git(tmp_path, "rm", "-q", "tests/scripts/test_x.py")
    (tmp_path / "src/pharma_infra/c.py").write_text("x = 1\n" * 10)
    _git(tmp_path, "add", "src")
    _commit_file(tmp_path, "tests/scripts/test_w.py", 13, "test swap")
    swap = fc.added_lines(tmp_path, "HEAD~1")
    assert swap == (10, 13) and fc.ratio_failures(*swap) != []


def test_b2_fails_when_two_passing_branches_go_over_together(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b3")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    _commit_file(tmp_path, "src/pharma_settings/a.py", 200, "base")
    for name in ("a", "b"):
        _git(tmp_path, "switch", "-q", "-c", f"wp/{name}", "b3")
        _commit_file(tmp_path, f"src/pharma_settings/{name}2.py", 90, name)
        assert dict(fc.diff_checks(tmp_path, f"wp/{name}"))["line budgets"] == []
    _git(tmp_path, "switch", "-q", "b3")
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "merge a", "wp/a")
    assert dict(fc.diff_checks(tmp_path, "b3"))["line budgets"] == []
    _git(tmp_path, "merge", "-q", "--no-ff", "-m", "merge b", "wp/b")
    assert dict(fc.diff_checks(tmp_path, "b3"))["line budgets"] == [
        "settings src 290 -> 380, budget 300",
        fc.B2_OVER_BUDGET,
    ]


_REPO = _SCRIPT.parents[2]


def test_shards_cover_every_test_folder_once() -> None:
    named = [f for folders in fc.SHARDS for f in folders]
    assert len(named) == len(set(named))
    assert all((_REPO / f).is_dir() for f in named)
    last = fc.shard_command(fc.SHARD_COUNT - 1)
    assert [a for a in last if a.startswith("--ignore=")] == [
        f"--ignore={f.rstrip('/')}" for f in named
    ]
    assert fc.shard_command(0) == (*fc.PYTEST, *fc.SHARDS[0])


def test_the_ci_matrix_runs_every_shard() -> None:
    workflow = yaml.safe_load((_REPO / ".github/workflows/b2.yml").read_text())
    shards = workflow["jobs"]["tests"]["strategy"]["matrix"]["shard"]
    assert shards == list(range(fc.SHARD_COUNT))
    steps = " ".join(str(s.get("run", "")) for s in workflow["jobs"]["tests"]["steps"])
    assert "fast_checks.py --shard ${{ matrix.shard }}" in steps
    checks = " ".join(
        str(s.get("run", "")) for s in workflow["jobs"]["checks"]["steps"]
    )
    assert f"fast_checks.py {fc.NO_PYTEST_FLAG}" in checks
    # A newer push cancels an older run on a wp branch. Each b2 SHA has its
    # own group, so no b2 run is pending behind another and cancelled.
    concurrency = workflow["concurrency"]
    assert concurrency["cancel-in-progress"] == "${{ github.ref != 'refs/heads/b2' }}"
    assert concurrency["group"] == (
        "b2-${{ github.ref == 'refs/heads/b2' && github.sha || github.ref }}"
    )
    assert "origin/b2 is missing" in checks


def test_ci_runs_on_b2_builder_and_operator_branches() -> None:
    workflow = yaml.safe_load((_REPO / ".github/workflows/b2.yml").read_text())
    # YAML reads the bare key `on` as True.
    # GitHub lets a later pattern override an earlier one, so the b3 exclusion
    # must come after op/**. B3 branches run b3.yml only.
    assert workflow[True]["push"]["branches"] == ["b2", "wp/**", "op/**", "!op/b3-**"]


def test_the_tests_job_gives_the_kit_the_mac_layout() -> None:
    workflow = yaml.safe_load((_REPO / ".github/workflows/b2.yml").read_text())
    job = workflow["jobs"]["tests"]
    steps = job["steps"]
    runs = [str(s.get("run", "")) for s in steps]
    shard = next(i for i, r in enumerate(runs) if "--shard" in r)
    link = next(i for i, r in enumerate(runs) if "/opt/homebrew/bin/timeout" in r)
    copy = next(i for i, r in enumerate(runs) if "semantic-pharma-b2" in r)
    assert link < shard
    assert copy < shard
    lead = Path(job["defaults"]["run"]["working-directory"])
    assert lead.parts[-3:] == ("projects", "neo4j-field", "semantic-pharma-b2")
    assert steps[shard]["env"]["TMPDIR"] == "${{ runner.temp }}"


def test_a_failed_check_keeps_the_tail_it_was_given(tmp_path: Path) -> None:
    say = "import sys; print(*range(50), sep=chr(10)); sys.exit(1)"
    checks = (("noisy", (sys.executable, "-c", say)),)
    ((_, short),) = fc.run_checks(tmp_path, checks)
    assert short == [str(n) for n in range(50 - fc.TAIL, 50)]
    ((_, long),) = fc.run_checks(tmp_path, checks, fc.SHARD_TAIL)
    assert long == [str(n) for n in range(50)]


def test_modes_pick_their_checks() -> None:
    full, scope, diffs = fc.checks_for(fc.FULL_FLAG, 0)
    assert full[0] == ("pytest", fc.PYTEST)
    assert diffs
    assert scope == "full, --full"
    checks, _, diffs = fc.checks_for(fc.SHARD_FLAG, 2)
    assert checks == (("pytest shard 2", fc.shard_command(2)),)
    assert not diffs


@pytest.mark.parametrize("flag", ["", fc.NO_PYTEST_FLAG])
def test_the_default_leaves_every_test_to_ci(flag: str) -> None:
    checks, scope, diffs = fc.checks_for(flag, 0)
    assert checks == fc.CHECKS
    # Full mypy runs only in the stage mypy CI job. Kit mypy stays here.
    assert [cmd for _, cmd in checks if "mypy" in cmd] == [
        ("uv", "run", "mypy", "--strict", *fc.KIT_DIRS)
    ]
    assert diffs
    assert "CI" in scope


def test_full_mypy_runs_in_ci_only_at_stage_end() -> None:
    workflow = yaml.safe_load((_REPO / ".github/workflows/b2.yml").read_text())
    # YAML reads the bare key `on` as True.
    assert "workflow_dispatch" in workflow[True]
    job = workflow["jobs"]["mypy"]
    assert job["if"] == "github.ref == 'refs/heads/b2'"
    gate = next(s["run"] for s in job["steps"] if s.get("id") == "stage")
    assert "docs/b2/stages" in gate
    assert "workflow_dispatch" in gate
    assert 'git cat-file -e "$BEFORE^{commit}"' in gate
    last = job["steps"][-1]
    assert last["run"] == "uv run --no-sync mypy < /dev/null"
    assert last["if"] == "steps.stage.outputs.run == 'true'"


def test_render_names_the_pytest_scope() -> None:
    lines = fc.render(
        "abc", dirty=False, results=[("pytest", [])], scope="full, --full"
    )
    assert lines[2] == "pytest scope: full, --full"
    assert lines[3] == "diff: not measured"
    sized = fc.render("abc", False, [("pytest", [])], "s", "+3 -2 lines against 0123")
    assert sized[3] == "diff: +3 -2 lines against 0123"
    assert sized[4] == ""


def test_size_counts_every_changed_line_but_binaries(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q", "-b", "b3")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "t")
    _git(tmp_path, "config", "commit.gpgsign", "false")
    _commit_file(tmp_path, "src/pharma_eval/a.py", 5, "base")
    base = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    _git(tmp_path, "switch", "-q", "-c", "wp/x")
    (tmp_path / "src/pharma_eval/a.py").write_text("x = 1\n" * 3 + "y = 2\n")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/n.md").write_text("a\nb\n")
    (tmp_path / "docs/b.bin").write_bytes(bytes(range(256)))
    _git(tmp_path, "add", "src", "docs")
    _git(tmp_path, "commit", "-q", "-m", "work")
    assert fc.diff_size(tmp_path, base) == (3, 2)
    assert fc.size_line(tmp_path, base) == f"+3 -2 lines against {base[:12]}"


@pytest.mark.parametrize(
    "argv",
    [["--fast"], ["--shard"], ["--shard", "9"], ["--shard", "-1"],
     ["--full", "--no-pytest"]],
)  # fmt: skip
def test_main_refuses_a_bad_argument(
    argv: list[str], capsys: pytest.CaptureFixture[str]
) -> None:
    assert fc.main(argv) == 2
    out = capsys.readouterr()
    assert "usage" in out.err
    assert out.out.splitlines()[-1] == "exit: 2"


def test_parse_mode() -> None:
    assert fc.parse_mode([]) == ("", 0)
    assert fc.parse_mode(["--no-pytest"]) == ("--no-pytest", 0)
    assert fc.parse_mode(["--shard", str(fc.SHARD_COUNT - 1)]) == (
        "--shard",
        fc.SHARD_COUNT - 1,
    )
