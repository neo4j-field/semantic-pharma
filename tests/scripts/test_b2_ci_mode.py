"""Behavior of scripts/b2/ci_mode.py and the b3.yml workflow that runs it."""

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_REPO = Path(__file__).resolve().parents[2]
_WORKFLOW = _REPO / ".github" / "workflows" / "b3.yml"


def _load(name: str) -> ModuleType:
    path = _REPO / "scripts" / "b2" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"b2_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


cm = _load("ci_mode")
fc = _load("fast_checks")
SCRIPT = "scripts/b2/watcher.py"
TEST = "tests/scripts/test_b2_watcher.py"
ON_DISK = {SCRIPT, TEST, "scripts/b2/spec_docs.py", "tests/scripts/test_spec_docs.py"}
ON_DISK |= {"scripts/b2/launch.py", "scripts/check_ruff_baseline.py"}
ON_DISK |= {"tests/scripts/test_check_ruff_baseline.py"}
# No pins and no other test names a script, so only the paths decide.
TREE = cm.Tree(ON_DISK.__contains__, frozenset, lambda _stem: frozenset())


@pytest.mark.parametrize(
    ("paths", "want"),
    [
        (["docs/b3/notes.md", "docs/plans/b3-plan.md"], cm.Mode("docs")),
        ([SCRIPT, TEST], cm.Mode("light", SCRIPT, TEST)),
        ([SCRIPT], cm.Mode("light", SCRIPT, TEST)),
        ([TEST, SCRIPT], cm.Mode("light", SCRIPT, TEST)),
        (
            ["scripts/b2/spec_docs.py", "tests/scripts/test_spec_docs.py"],
            cm.Mode(
                "light", "scripts/b2/spec_docs.py", "tests/scripts/test_spec_docs.py"
            ),
        ),
        (
            ["scripts/check_ruff_baseline.py"],
            cm.Mode(
                "light",
                "scripts/check_ruff_baseline.py",
                "tests/scripts/test_check_ruff_baseline.py",
            ),
        ),
        ([SCRIPT, "scripts/b2/launch.py"], cm.FULL),
        ([SCRIPT, TEST, "docs/b3/notes.md"], cm.FULL),
        ([SCRIPT, "tests/scripts/test_b2_launch.py"], cm.FULL),
        ([TEST], cm.FULL),
        (["scripts/b2/launch.py"], cm.FULL),
        (["scripts/b2/gone.py"], cm.FULL),
        (["scripts/b2/codex-run.sh"], cm.FULL),
        (["src/pharma_eval/cli.py"], cm.FULL),
        ([], cm.FULL),
    ],
)
def test_classify(paths: list[str], want: object) -> None:
    assert cm.classify(paths, TREE) == want


def test_a_pinned_script_runs_in_full() -> None:
    tree = cm.Tree(ON_DISK.__contains__, lambda: frozenset({SCRIPT}), TREE.naming)
    assert cm.classify([SCRIPT, TEST], tree) == cm.FULL


@pytest.mark.parametrize(
    ("naming", "want"),
    [
        ({TEST}, cm.Mode("light", SCRIPT, TEST)),
        ({TEST, "tests/scripts/test_b2_launch.py"}, cm.FULL),
        ({"tests/pharma_data/conftest.py"}, cm.FULL),
    ],
)
def test_a_script_another_test_names_runs_in_full(
    naming: set[str], want: object
) -> None:
    def names(stem: str) -> frozenset[str]:
        assert stem == "watcher"
        return frozenset(naming)

    tree = cm.Tree(ON_DISK.__contains__, frozenset, names)
    assert cm.classify([SCRIPT, TEST], tree) == want


def test_the_real_tree_reads_the_pins_the_launcher_checks() -> None:
    launch = _load("launch")
    pins = {path for _, path in launch.HASH_LINE.findall(launch.APPROVAL.read_text())}
    assert "scripts/b2/launch.py" in pins
    assert cm.disk_tree(_REPO).pinned() == pins


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


APPROVAL = f"```\n{'a' * 64}  scripts/b2/pinned.py\n```\n"
BASE = {
    "docs/b3/approval.md": APPROVAL,
    "src/core.py": "x = 1\n",
    "scripts/b2/tool.py": "x = 1\n",
    "scripts/b2/pinned.py": "x = 1\n",
    "scripts/b2/shared.py": "x = 1\n",
    "tests/scripts/test_b2_tool.py": "def test_tool() -> None: ...\n",
    "tests/scripts/test_b2_pinned.py": "def test_pinned() -> None: ...\n",
    "tests/scripts/test_b2_shared.py": "def test_shared() -> None: ...\n",
    "tests/scripts/test_other.py": 'NAME = "scripts/b2/shared.py"\n',
}


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text)


def _branch(root: Path, files: dict[str, str]) -> None:
    """Commit files on b3, then switch to a new op/b3-x branch."""
    _git(root, "init", "-q", "-b", "b3")
    for key, value in (("user.email", "t@example.com"), ("user.name", "t")):
        _git(root, "config", key, value)
    _git(root, "config", "commit.gpgsign", "false")
    _write(root, files)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "base")
    _git(root, "switch", "-q", "-c", "op/b3-x")


def _mode(
    root: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "change")
    monkeypatch.chdir(root)
    assert cm.main(["op/b3-x"]) == 0
    return capsys.readouterr().out


@pytest.mark.parametrize(
    ("src", "dst", "test"),
    [
        ("src/core.py", "docs/core.py", None),
        ("src/core.py", "scripts/b2/core.py", "tests/scripts/test_b2_core.py"),
    ],
)
def test_a_rename_counts_its_old_path(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    src: str,
    dst: str,
    test: str | None,
) -> None:
    _branch(tmp_path, BASE)
    (tmp_path / dst).parent.mkdir(parents=True, exist_ok=True)
    _git(tmp_path, "mv", src, dst)
    if test is not None:
        _write(tmp_path, {test: "def test_core() -> None: ...\n"})
    assert _mode(tmp_path, monkeypatch, capsys) == "mode=full\nscript=\ntest=\n"


@pytest.mark.parametrize(
    ("name", "want"),
    [
        (
            "tool",
            "mode=light\nscript=scripts/b2/tool.py\ntest=tests/scripts/test_b2_tool.py\n",
        ),
        ("pinned", "mode=full\nscript=\ntest=\n"),
        ("shared", "mode=full\nscript=\ntest=\n"),
    ],
)
def test_main_reads_the_pins_and_the_tests_from_the_tree(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    name: str,
    want: str,
) -> None:
    _branch(tmp_path, BASE)
    _write(tmp_path, {f"scripts/b2/{name}.py": "x = 2\n"})
    assert _mode(tmp_path, monkeypatch, capsys) == want


LIB_LIGHT = "mode=light\nscript=scripts/b2/lib.py\ntest=tests/scripts/test_b2_lib.py\n"


@pytest.mark.parametrize(
    ("importer", "want"),
    [
        ({"scripts/b2/user.py": "from lib import x\n"}, "mode=full\nscript=\ntest=\n"),
        ({"src/pkg/uses.py": "import lib\n"}, "mode=full\nscript=\ntest=\n"),
        ({"scripts/b2/run.sh": "python3 lib\n"}, LIB_LIGHT),
        ({"docs/lib.py": "import lib\n"}, LIB_LIGHT),
        ({}, LIB_LIGHT),
    ],
)
def test_a_script_another_script_imports_runs_in_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    importer: dict[str, str],
    want: str,
) -> None:
    lib = {"scripts/b2/lib.py": "x = 1\n", "tests/scripts/test_b2_lib.py": "x = 1\n"}
    _branch(tmp_path, BASE | lib | importer)
    # The script naming its own stem does not count.
    _write(tmp_path, {"scripts/b2/lib.py": '"""lib"""\nx = 2\n'})
    assert _mode(tmp_path, monkeypatch, capsys) == want


@pytest.mark.parametrize(
    ("approval", "error"),
    [(None, FileNotFoundError), ("no pins\n", ValueError)],
)
def test_a_record_with_no_pins_raises(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    approval: str | None,
    error: type[Exception],
) -> None:
    base = dict(BASE)
    del base["docs/b3/approval.md"]
    if approval is not None:
        base["docs/b3/approval.md"] = approval
    _branch(tmp_path, base)
    _write(tmp_path, {"scripts/b2/tool.py": "x = 2\n"})
    with pytest.raises(error):
        _mode(tmp_path, monkeypatch, capsys)


def test_main_diffs_against_the_b3_merge_base(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(tmp_path, "init", "-q", "-b", "b3")
    for key, value in (("user.email", "t@example.com"), ("user.name", "t")):
        _git(tmp_path, "config", key, value)
    _git(tmp_path, "config", "commit.gpgsign", "false")
    (tmp_path / "src").mkdir()
    (tmp_path / "src/a.py").write_text("x = 1\n")
    _git(tmp_path, "add", "src")
    _git(tmp_path, "commit", "-q", "-m", "base")
    _git(tmp_path, "switch", "-q", "-c", "op/b3-x")
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs/n.md").write_text("n\n")
    _git(tmp_path, "add", "docs")
    _git(tmp_path, "commit", "-q", "-m", "docs")
    # b3 moving on after the fork is not part of the branch's diff.
    _git(tmp_path, "switch", "-q", "b3")
    (tmp_path / "src/a.py").write_text("x = 2\n")
    _git(tmp_path, "commit", "-q", "-am", "code")
    _git(tmp_path, "switch", "-q", "op/b3-x")
    monkeypatch.chdir(tmp_path)
    assert cm.main(["op/b3-x"]) == 0
    assert capsys.readouterr().out == "mode=docs\nscript=\ntest=\n"
    assert cm.main([]) == 2
    # Only a b3 push takes a before; an op branch always diffs from the base.
    assert cm.main(["op/b3-x", "a" * 40]) == 2
    assert cm.main(["b3", "a" * 40, "b" * 40]) == 2


FULL_OUT = "mode=full\nscript=\ntest=\n"
TOOL_LIGHT = (
    "mode=light\nscript=scripts/b2/tool.py\ntest=tests/scripts/test_b2_tool.py\n"
)


def _head(root: Path) -> str:
    done = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=root, check=True, capture_output=True
    )
    return done.stdout.decode().strip()


@pytest.mark.parametrize(
    ("change", "want"),
    [
        ({"docs/b3/notes.md": "n\n"}, "mode=docs\nscript=\ntest=\n"),
        (
            {
                "scripts/b2/tool.py": "x = 2\n",
                "tests/scripts/test_b2_tool.py": "y = 1\n",
            },
            TOOL_LIGHT,
        ),
        ({"scripts/b2/tool.py": "x = 2\n"}, TOOL_LIGHT),
        ({"scripts/b2/tool.py": "x = 2\n", "scripts/b2/lib.py": "x = 2\n"}, FULL_OUT),
        ({"scripts/b2/pinned.py": "x = 2\n"}, FULL_OUT),
    ],
)
def test_a_b3_push_diffs_against_the_previous_b3_tip(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    change: dict[str, str],
    want: str,
) -> None:
    _branch(tmp_path, BASE | {"scripts/b2/lib.py": "x = 1\n"})
    _git(tmp_path, "switch", "-q", "b3")
    # An earlier b3 change is not part of this push.
    _write(tmp_path, {"src/core.py": "x = 2\n"})
    _git(tmp_path, "commit", "-q", "-am", "earlier")
    before = _head(tmp_path)
    _write(tmp_path, change)
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "push")
    monkeypatch.chdir(tmp_path)
    assert cm.main(["b3", before]) == 0
    assert capsys.readouterr().out == want


@pytest.mark.parametrize(
    "before",
    ["zeros", "missing", "empty", "side", "unknown", "HEAD~1", "head", "short"],
)
def test_a_b3_push_with_an_unknown_base_runs_in_full(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    before: str,
) -> None:
    _branch(tmp_path, BASE)
    _write(tmp_path, {"docs/side.md": "s\n"})
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "side")
    side = _head(tmp_path)
    _git(tmp_path, "switch", "-q", "b3")
    base = _head(tmp_path)
    _write(tmp_path, {"docs/b3/notes.md": "n\n"})
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "docs push")
    args = {
        "zeros": ["b3", "0" * 40],
        "missing": ["b3"],
        "empty": ["b3", ""],
        "side": ["b3", side],
        "unknown": ["b3", "f" * 40],
        "HEAD~1": ["b3", "HEAD~1"],
        "head": ["b3", _head(tmp_path)],
        "short": ["b3", base[:12]],
    }[before]
    monkeypatch.chdir(tmp_path)
    assert cm.main(args) == 0
    assert capsys.readouterr().out == FULL_OUT


def test_b3_yml_runs_for_b3_and_picks_one_mode() -> None:
    workflow = yaml.safe_load(_WORKFLOW.read_text())
    # YAML reads the bare key `on` as True.
    assert workflow[True]["push"]["branches"] == ["b3", "op/b3-**"]
    # The lead's stage-end run: a dispatch has no before, and no before is full.
    assert "workflow_dispatch" in workflow[True]
    assert "b2" not in str(workflow).replace("scripts/b2/", "")
    jobs = workflow["jobs"]
    mode = " ".join(str(s.get("run", "")) for s in jobs["mode"]["steps"])
    assert "origin/b3:scripts/b2/ci_mode.py" in mode
    assert "origin/b3 is missing" in mode
    # A b3 push passes the previous b3 tip by env, never as inline text.
    pick = {s["name"]: s for s in jobs["mode"]["steps"]}["Pick the mode"]
    assert pick["env"]["BEFORE"] == "${{ github.event.before }}"
    assert '"$RUNNER_TEMP/ci_mode.py" b3 "$BEFORE" < /dev/null' in pick["run"]
    assert '"$RUNNER_TEMP/ci_mode.py" "$BRANCH" < /dev/null' in pick["run"]
    assert "${{" not in mode
    checks = " ".join(str(s.get("run", "")) for s in jobs["checks"]["steps"])
    assert "fast_checks.py --no-pytest" in checks
    assert "git branch -f b3 origin/b3" in checks
    assert jobs["tests"]["if"] == "needs.mode.outputs.mode == 'full'"
    assert jobs["light"]["if"] == "needs.mode.outputs.mode == 'light'"
    shards = jobs["tests"]["strategy"]["matrix"]["shard"]
    assert shards == list(range(fc.SHARD_COUNT))
    for name in ("tests", "light"):
        lead = Path(jobs[name]["defaults"]["run"]["working-directory"])
        assert lead.parts[-3:] == ("projects", "neo4j-field", "semantic-pharma-b3")
    # The paths reach the shell as quoted env vars, never as inline text.
    steps = {s["name"]: s for s in jobs["light"]["steps"]}
    mypy, pytest_ = steps["Mypy on the script"], steps["Its test file"]
    assert mypy["env"]["SCRIPT"] == "${{ needs.mode.outputs.script }}"
    assert pytest_["env"]["TEST"] == "${{ needs.mode.outputs.test }}"
    assert 'mypy "$SCRIPT" < /dev/null' in mypy["run"]
    assert 'pytest -q "$TEST" < /dev/null' in pytest_["run"]
    light = " ".join(str(s.get("run", "")) for s in jobs["light"]["steps"])
    assert "${{" not in light
    assert jobs["mypy"]["if"] == "github.ref == 'refs/heads/b3'"
    assert "docs/b3/stages" in str(jobs["mypy"]["steps"])
