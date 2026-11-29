"""The B3 bootstrap: the hooks, settings and agent files point at b3.

At tag b2-start these files named the B2 tree, its folders, its state and the
b2 branch. A session in the b3 tree would then have written into B2's watcher
log and made worktrees in B2's folder. These tests pin the b3 values and the
push rule, which allows only `b3` and `op/b3-*`.
"""

import importlib.util
import io
import json
import sys
from pathlib import Path
from types import ModuleType

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_HOOKS = _ROOT / ".claude" / "hooks"
_BASE = Path.home() / "projects" / "neo4j-field"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _HOOKS / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = _load("guard_rules")
notify = _load("notify")
LEAD = str(rules.LEAD_TREE)
WPA = f"{rules.WP}/agent-a1"


def test_the_guard_names_the_b3_tree_folders_and_branch() -> None:
    assert rules.LEAD_TREE == _BASE / "semantic-pharma-b3"
    assert rules.WP == _BASE / "semantic-pharma-b3-wp"
    assert rules.SCRATCH == _BASE / "semantic-pharma-b3-scratch"
    assert rules.LEAD_BRANCH == "b3"
    assert rules.BUILDER_PREFIX == "op/b3-"
    # Kept on purpose: SEALED still names the B2 sealed folder.
    assert rules.SEALED == _BASE / "semantic-pharma-b2-sealed"


def _blocked(command: str, cwd: str, agent: str | None) -> bool:
    try:
        rules.check_bash(command, Path(cwd), agent)
    except SystemExit as stop:
        assert stop.code == 2
        return True
    return False


# (command, who pushes, current branch, blocked)
WHERE = {"lead": (LEAD, None), "builder": (WPA, "builder")}
PUSH_CASES = [
    ("git push origin b3", "lead", "b3", False),
    ("git push -u origin b3", "lead", "b3", False),
    ("git push origin b2", "lead", "b3", True),
    ("git push origin b2", "lead", "b2", True),
    ("git push origin b3", "lead", "b2", True),
    ("git push origin main", "lead", "b3", True),
    ("git push origin wp/x", "lead", "b3", True),
    ("git push origin op/b3-x", "lead", "b3", True),
    ("git push origin op/b3-x", "builder", "op/b3-x", False),
    ("git push -q origin op/b3-x", "builder", "op/b3-x", False),
    ("git push origin op/b3-y", "builder", "op/b3-x", True),
    ("git push origin wp/x", "builder", "wp/x", True),
    ("git push origin op/b2-x", "builder", "op/b2-x", True),
    ("git push origin b3", "builder", "op/b3-x", True),
    ("git push origin b3", "builder", "b3", True),
    ("git push origin b2", "builder", "b2", True),
    ("git push origin main", "builder", "main", True),
]


@pytest.mark.parametrize(("command", "who", "branch", "blocked"), PUSH_CASES)
def test_pushes_reach_only_b3_and_op_b3_branches(
    command: str, who: str, branch: str, blocked: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "current_branch", lambda _: branch)
    assert _blocked(command, *WHERE[who]) is blocked


def test_notify_writes_to_the_b3_watcher_log_with_a_b3_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert _BASE / "semantic-pharma-b3" / "runs-local" / "b3" / "watcher.log" == (
        notify.LOG
    )
    log = tmp_path / "runs-local" / "b3" / "watcher.log"
    calls: list[list[str]] = []
    monkeypatch.setattr(notify, "LOG", log)
    monkeypatch.setattr(notify.subprocess, "run", lambda cmd, **_: calls.append(cmd))
    event = {"notification_type": "permission_prompt", "session_id": "s1"}
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(event | {"message": "m"})))
    notify.main()
    assert log.read_text().endswith(" notification permission_prompt session s1: m\n")
    assert calls[0][-1].endswith('with title "B3 permission_prompt"')


def test_settings_name_no_b2_tree_folder_or_tag() -> None:
    text = (_ROOT / ".claude" / "settings.json").read_text()
    assert "semantic-pharma-b2" not in text
    assert "b2-start" not in text
    dirs = json.loads(text)["permissions"]["additionalDirectories"]
    assert all("semantic-pharma-b3-" in d for d in dirs)


@pytest.mark.parametrize(
    "rel",
    [
        "CLAUDE.md",
        ".claude/personas/lead.md",
        ".claude/agents/builder.md",
        ".claude/agents/reviewer.md",
        ".claude/agents/key-checker.md",
        ".claude/agents/question-author.md",
        ".claude/hooks/make_worktree.py",
        ".claude/hooks/notify.py",
    ],
)
def test_agent_files_name_no_b2_tree_or_state(rel: str) -> None:
    text = (_ROOT / rel).read_text()
    assert "semantic-pharma-b2" not in text
    assert "runs-local/b2" not in text
    assert "`b2`" not in text
    assert "origin/b2" not in text
