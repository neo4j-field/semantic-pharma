"""Behavior of the B2 WorktreeCreate hook, .claude/hooks/make_worktree.py.

Claude Code runs the hook when the lead starts a builder or a reviewer. The
hook makes the subagent's worktree at WP/agent-<id>, detached at the b2 tip,
and prints only its path. Any refusal exits 1, so the subagent never starts.
"""

import importlib.util
import io
import json
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_HOOKS = _ROOT / ".claude" / "hooks"
_SYSTEM_PYTHON = Path("/usr/bin/python3")
_COMMAND = '/usr/bin/python3 "$CLAUDE_PROJECT_DIR/.claude/hooks/make_worktree.py"'


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _HOOKS / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = _load("guard_rules")
hook = _load("make_worktree")


def _git(repo: Path, *args: str) -> str:
    run = subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True
    )
    return run.stdout.strip()


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repo whose b2 tip differs from main, with the hook pointed at it."""
    root = tmp_path / "lead"
    _git(tmp_path, "init", "-q", "-b", "main", str(root))
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@example.invalid")
    (root / "a.txt").write_text("main\n")
    _git(root, "add", "a.txt")
    _git(root, "commit", "-q", "-m", "main")
    _git(root, "switch", "-q", "-c", "b2")
    (root / "a.txt").write_text("b2\n")
    _git(root, "commit", "-q", "-am", "b2")
    _git(root, "switch", "-q", "main")
    (root / "data").mkdir()
    (root / "data" / "manifest.json").write_text('{"tables": []}\n')
    monkeypatch.setattr(hook, "LEAD_TREE", root)
    monkeypatch.setattr(hook, "WP", tmp_path / "wp")
    return root


def _run(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text: str
) -> tuple[int, str, str]:
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    code = hook.main()
    out = capsys.readouterr()
    return code, out.out, out.err


def _event(name: object) -> str:
    return json.dumps({"hook_event_name": "WorktreeCreate", "name": name, "cwd": "x"})


def test_the_worktree_is_detached_at_the_b2_tip(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, _ = _run(monkeypatch, capsys, _event("agent-a128ec7dcf97c4ea1"))
    path = hook.WP / "agent-a128ec7dcf97c4ea1"
    assert code == 0
    assert out == f"{path}\n"
    assert _git(path, "rev-parse", "HEAD") == _git(repo, "rev-parse", "b2")
    assert _git(path, "branch", "--show-current") == ""
    assert (path / "a.txt").read_text() == "b2\n"
    assert _git(repo, "branch", "--list", "wp/*") == ""


def test_the_worktree_links_the_lead_manifest(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, _, _ = _run(monkeypatch, capsys, _event("agent-m1"))
    link = hook.WP / "agent-m1" / "data" / "manifest.json"
    assert code == 0
    assert link.is_symlink()
    assert link.resolve() == (repo / "data" / "manifest.json").resolve()
    assert link.read_text() == '{"tables": []}\n'


def test_a_lead_tree_with_no_manifest_is_refused_and_nothing_is_made(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (repo / "data" / "manifest.json").unlink()
    code, out, err = _run(monkeypatch, capsys, _event("agent-m2"))
    assert (code, out) == (1, "")
    assert "has no data/manifest.json" in err
    assert "scripts/live/regenerate_data.py" in err
    assert not hook.WP.exists()
    assert _git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1


def test_a_failed_link_removes_the_half_made_worktree(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def refuse(self: Path, target: Path) -> None:
        raise PermissionError(13, "denied", str(self))

    monkeypatch.setattr(Path, "symlink_to", refuse)
    code, out, err = _run(monkeypatch, capsys, _event("agent-m3"))
    assert (code, out) == (1, "")
    assert "cannot link data/manifest.json" in err
    assert not (hook.WP / "agent-m3").exists()
    assert _git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1


@pytest.mark.parametrize(
    ("result", "reason"),
    [
        (subprocess.CompletedProcess([], 128, b"", b""), "exited 128"),
        (subprocess.TimeoutExpired("git", 30), "timed out"),
    ],
)
def test_a_failed_cleanup_names_the_half_made_worktree(
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    result: object,
    reason: str,
) -> None:
    def refuse(self: Path, target: Path) -> None:
        raise PermissionError(13, "denied", str(self))

    real = subprocess.run

    def run(cmd: list[str], **kwargs: object) -> object:
        if cmd[1:3] != ["worktree", "remove"]:
            return real(cmd, **kwargs)  # type: ignore[call-overload]
        if isinstance(result, subprocess.TimeoutExpired):
            raise result
        return result

    monkeypatch.setattr(Path, "symlink_to", refuse)
    monkeypatch.setattr(hook.subprocess, "run", run)
    code, out, err = _run(monkeypatch, capsys, _event("agent-m4"))
    assert (code, out) == (1, "")
    assert "cannot link data/manifest.json" in err
    assert f"git worktree remove {reason}" in err
    assert str(hook.WP / "agent-m4") in err


def test_git_output_goes_to_stderr_so_the_path_is_the_last_line(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out, err = _run(monkeypatch, capsys, _event("agent-b1"))
    assert code == 0
    assert out.splitlines() == [str(hook.WP / "agent-b1")]
    assert re.search(r"HEAD is now at|Preparing worktree", err)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "agent-",
        "author-view",
        "author-venv",
        "b2-design",
        "agent-a1/../x",
        "../agent-a1",
        "agent-a1\n",
        "agent-a.1",
        "agent-" + "a" * 65,
        3,
        None,
    ],
)
def test_a_bad_name_is_refused_and_nothing_is_made(
    name: object,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, err = _run(monkeypatch, capsys, _event(name))
    assert (code, out) == (1, "")
    assert "refused" in err
    assert not hook.WP.exists()
    assert _git(repo, "worktree", "list", "--porcelain").count("worktree ") == 1


def test_an_existing_folder_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (hook.WP / "agent-a1").mkdir(parents=True)
    (hook.WP / "agent-a1" / "keep.txt").write_text("x\n")
    code, out, err = _run(monkeypatch, capsys, _event("agent-a1"))
    assert (code, out) == (1, "")
    assert "already exists" in err
    assert (hook.WP / "agent-a1" / "keep.txt").read_text() == "x\n"


def test_a_git_failure_is_refused(
    repo: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _git(repo, "branch", "-q", "-D", "b2")
    code, out, err = _run(monkeypatch, capsys, _event("agent-a1"))
    assert (code, out) == (1, "")
    assert "git worktree add exited" in err


@pytest.mark.parametrize("text", ["", "not json", "[]", '"agent-a1"'])
def test_bad_hook_input_is_refused(
    text: str,
    repo: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    code, out, _ = _run(monkeypatch, capsys, text)
    assert (code, out) == (1, "")
    assert not hook.WP.exists()


def test_the_hook_uses_the_guard_paths() -> None:
    fresh = _load("make_worktree")
    assert (fresh.LEAD_TREE, fresh.WP) == (rules.LEAD_TREE, rules.WP)
    assert fresh.LEAD_BRANCH == "b2"


@pytest.mark.skipif(not _SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3")
def test_the_entry_refuses_under_system_python() -> None:
    run = subprocess.run(
        [str(_SYSTEM_PYTHON), str(_HOOKS / "make_worktree.py")],
        input=_event("../x"),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert (run.returncode, run.stdout) == (1, "")
    assert "refused" in run.stderr


def test_settings_run_the_hook_for_every_worktree() -> None:
    settings = json.loads((_HOOKS.parent / "settings.json").read_text())
    entries = settings["hooks"]["WorktreeCreate"]
    hooks = [h for e in entries for h in e["hooks"]]
    assert [h["command"] for h in hooks] == [_COMMAND]
    assert all(h["type"] == "command" and h["timeout"] >= 30 for h in hooks)
    assert "Bash(git switch --detach *)" in settings["permissions"]["allow"]


@pytest.mark.parametrize("agent", ["builder", "reviewer"])
def test_builders_and_reviewers_start_in_their_own_worktree(agent: str) -> None:
    text = (_HOOKS.parent / "agents" / f"{agent}.md").read_text()
    front = text.split("---")[1]
    assert re.search(r"^isolation: worktree$", front, re.MULTILINE)
