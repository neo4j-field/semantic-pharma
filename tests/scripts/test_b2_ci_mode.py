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


@pytest.mark.parametrize(
    ("branch", "paths", "want"),
    [
        ("op/b3-x", ["docs/b3/notes.md", "docs/plans/b3-plan.md"], cm.Mode("docs")),
        ("op/b3-x", [SCRIPT, TEST], cm.Mode("light", SCRIPT, TEST)),
        ("op/b3-x", [SCRIPT], cm.Mode("light", SCRIPT, TEST)),
        ("op/b3-x", [TEST, SCRIPT], cm.Mode("light", SCRIPT, TEST)),
        (
            "op/b3-x",
            ["scripts/b2/spec_docs.py", "tests/scripts/test_spec_docs.py"],
            cm.Mode(
                "light", "scripts/b2/spec_docs.py", "tests/scripts/test_spec_docs.py"
            ),
        ),
        (
            "op/b3-x",
            ["scripts/check_ruff_baseline.py"],
            cm.Mode(
                "light",
                "scripts/check_ruff_baseline.py",
                "tests/scripts/test_check_ruff_baseline.py",
            ),
        ),
        ("op/b3-x", [SCRIPT, "scripts/b2/launch.py"], cm.FULL),
        ("op/b3-x", [SCRIPT, TEST, "docs/b3/notes.md"], cm.FULL),
        ("op/b3-x", [SCRIPT, "tests/scripts/test_b2_launch.py"], cm.FULL),
        ("op/b3-x", [TEST], cm.FULL),
        ("op/b3-x", ["scripts/b2/launch.py"], cm.FULL),
        ("op/b3-x", ["scripts/b2/gone.py"], cm.FULL),
        ("op/b3-x", ["scripts/b2/codex-run.sh"], cm.FULL),
        ("op/b3-x", ["src/pharma_eval/cli.py"], cm.FULL),
        ("op/b3-x", [], cm.FULL),
        ("b3", ["docs/b3/notes.md"], cm.FULL),
        ("b3", [SCRIPT, TEST], cm.FULL),
    ],
)
def test_classify(branch: str, paths: list[str], want: object) -> None:
    assert cm.classify(branch, paths, ON_DISK.__contains__) == want


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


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


def test_b3_yml_runs_for_b3_and_picks_one_mode() -> None:
    workflow = yaml.safe_load(_WORKFLOW.read_text())
    # YAML reads the bare key `on` as True.
    assert workflow[True]["push"]["branches"] == ["b3", "op/b3-**"]
    assert "b2" not in str(workflow).replace("scripts/b2/", "")
    jobs = workflow["jobs"]
    mode = " ".join(str(s.get("run", "")) for s in jobs["mode"]["steps"])
    assert "origin/b3:scripts/b2/ci_mode.py" in mode
    assert "origin/b3 is missing" in mode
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
    light = " ".join(str(s.get("run", "")) for s in jobs["light"]["steps"])
    assert "mypy ${{ needs.mode.outputs.script }}" in light
    assert "pytest -q ${{ needs.mode.outputs.test }}" in light
    assert jobs["mypy"]["if"] == "github.ref == 'refs/heads/b3'"
    assert "docs/b3/stages" in str(jobs["mypy"]["steps"])
