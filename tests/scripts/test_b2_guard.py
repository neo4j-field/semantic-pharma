"""Behavior of the B2 guard hook in .claude/hooks."""

import importlib.util
import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

_HOOKS = Path(__file__).resolve().parents[2] / ".claude" / "hooks"
_SYSTEM_PYTHON = Path("/usr/bin/python3")


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, _HOOKS / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


rules = _load("guard_rules")
LEAD = str(rules.LEAD_TREE)
MAIN = str(rules.MAIN_TREE)
SEALED = str(rules.SEALED)
VIEW = str(rules.AUTHOR_VIEW)
VENV_PY = f"{rules.WP}/author-venv/bin/python"
DUCK = (
    f"{VENV_PY} {VIEW}/scripts/b2/duck.py --log {SEALED}/question-author/duck-1.log "
    f"{SEALED}/question-author/q1.sql"
)

# (command, working folder, agent type, blocked)
BASH_CASES = [
    ("ug auth-token", LEAD, None, True),
    ("codex exec hi", LEAD, None, True),
    ("timeout 60 ug codex exec", LEAD, None, True),
    ("/opt/homebrew/bin/codex --version", LEAD, None, True),
    ("env A=1 codex exec hi", LEAD, None, True),
    ("sh -c 'codex exec hi'", LEAD, None, True),
    ("cd /tmp && ug codex exec", LEAD, None, True),
    (f"{LEAD}/scripts/b2/codex-run.sh key {SEALED}/briefs/k1.md", LEAD, None, False),
    ("git add .", LEAD, None, True),
    ("git add -A", LEAD, None, True),
    ("git add -u", LEAD, None, True),
    ("git add -Av", LEAD, None, True),
    ("git add :/", LEAD, None, True),
    ("git add '*'", LEAD, None, True),
    ("git add docs/b2/board.md", LEAD, None, False),
    ("git commit -a -m x", LEAD, None, True),
    ("git commit -m x scripts/b2/launch.py", LEAD, None, True),
    ("git commit -m x docs/b2/board.md", LEAD, None, False),
    ("git switch main", LEAD, None, True),
    ("git stash", LEAD, None, True),
    ("git reset --hard HEAD", LEAD, None, True),
    ("git push origin main", LEAD, None, True),
    ("git push -f origin b2", LEAD, None, True),
    ("git push --delete origin wp/x", LEAD, None, True),
    ("git remote add x y", LEAD, None, True),
    ("git status", MAIN, None, False),
    ("git worktree list", MAIN, None, False),
    ("git commit -m x docs/a.md", MAIN, None, True),
    (f"git -C {MAIN} checkout -b x", LEAD, None, True),
    ("uv sync", MAIN, None, True),
    ("cat ~/.databricks/token", LEAD, None, True),
    ("ls ~/.codex", LEAD, None, True),
    ("cat ~/.ucode/state.json", LEAD, None, True),
    (f"ls {MAIN}/runs-local/set-1", LEAD, None, True),
    ("cat .env", LEAD, None, True),
    ("cat ~/.databrickscfg", LEAD, None, True),
    ("echo 1ad956697a680c71", LEAD, None, True),
    ("az group delete -n x", LEAD, None, True),
    ("aura-cli instance pause x", LEAD, None, True),
    ("sed -i s/a/b/ CLAUDE.md", LEAD, None, True),
    ("echo x > .claude/settings.json", LEAD, None, True),
    ("echo x >> docs/b2/approval.md", LEAD, None, True),
    ("tee scripts/b2/launch.py < /dev/null", LEAD, None, True),
    ("sort -o scripts/live/guard.py a", LEAD, None, True),
    ("cat CLAUDE.md", LEAD, None, False),
    ("echo x > docs/b2/board.md", LEAD, None, False),
    ("python -c 'print(1)'", LEAD, None, True),
    ("python -m pytest", LEAD, None, True),
    ("python /tmp/x.py", LEAD, None, True),
    ("python3 src/pharma_eval/cli.py", LEAD, None, True),
    ("uv run python scripts/b2/fast_checks.py < /dev/null", LEAD, None, False),
    ("uv run python scripts/b2/fast_checks.py", MAIN, None, True),
    ("uv run python scripts/live/deploy_layers.py", LEAD, None, True),
    ("ls -la", LEAD, None, False),
    ("timeout 60 git status", LEAD, None, False),
    (f"ls {SEALED}/question-author", LEAD, None, False),
    (f"ls {SEALED}/question-author", LEAD, "builder", True),
    (DUCK, VIEW, "question-author", False),
    (DUCK.replace("question-author", "key-checker"), VIEW, "question-author", True),
    (f"{VENV_PY} {VIEW}/scripts/b2/check_questions.py", VIEW, "key-checker", False),
    ("git status", VIEW, "question-author", True),
    (f"cat {LEAD}/src/pharma_eval/holdout_key.py", VIEW, "key-checker", True),
    (f"cat {MAIN}/eval/questions/golden.yaml", VIEW, "question-author", True),
    # Authors: every path word must sit under the view, their sealed folder or
    # the venv. A subagent's working folder is the lead tree.
    (f"cat {LEAD}/docs/pharma-schema.md", LEAD, "question-author", True),
    ("cat docs/pharma-schema.md", LEAD, "question-author", True),
    ("ls eval", LEAD, "question-author", True),
    ("ls", LEAD, "question-author", True),
    (f"grep -r rate {rules.BASE}", LEAD, "question-author", True),
    ("grep -rn rate", LEAD, "question-author", True),
    (f"cat {MAIN}/docs/runs/run-log.md", LEAD, "key-checker", True),
    ("sh -c 'cat docs/x.md'", LEAD, "question-author", True),
    (f"cd {VIEW} && cat ../../semantic-pharma-b2/CLAUDE.md", LEAD, "key-checker", True),
    (f"find {VIEW} {LEAD} -name '*.md'", LEAD, "question-author", True),
    (f"grep -f {LEAD}/p.txt {VIEW}/x.md", LEAD, "question-author", True),
    (f"cat {VIEW}/x.md > {LEAD}/out.md", LEAD, "question-author", True),
    ("cat 'unclosed", LEAD, "question-author", True),
    (DUCK, LEAD, "question-author", False),
    (f"{DUCK} < /dev/null 2>&1", LEAD, "question-author", False),
    (f"grep -n '.*[a-z]' {VIEW}/docs/b2/business-spec.md", LEAD, "key-checker", False),
    (f"cd {VIEW} && cat docs/b2/business-spec.md", LEAD, "key-checker", False),
    ("grep -rn rate", VIEW, "question-author", False),
    (f"find {VIEW} -name '*.md'", LEAD, "question-author", False),
    (
        f"cat > {SEALED}/key-checker/k.md <<'EOF'\nx /etc\nEOF",
        LEAD,
        "key-checker",
        False,
    ),
    # Everyone: cd is tracked and relative paths resolve, so runs-local and
    # .env* files stay out of reach.
    (f"cd {MAIN} && cat runs-local/aura1-db-id.txt", LEAD, None, True),
    (f"cd {MAIN}/runs-local && ls", LEAD, None, True),
    (f"cd {MAIN}; cd runs-local; cat x.txt", LEAD, None, True),
    (f"grep -r token {MAIN}", LEAD, None, True),
    (f"cd {MAIN} && cat docs/runs/runbook.md", LEAD, None, False),
    (f"cd {MAIN} && git status", LEAD, None, False),
    ("cat .env_old", LEAD, None, True),
    ("cat .en*", LEAD, None, True),
    ("cat x 2>&1 > out.txt", LEAD, None, False),
]

# (tool, input, agent type, blocked)
FILE_CASES = [
    ("Read", {"file_path": "~/.codex/auth.json"}, None, True),
    ("Grep", {"path": f"{MAIN}/runs-local"}, None, True),
    ("Read", {"file_path": f"{LEAD}/CLAUDE.md"}, "question-author", True),
    ("Read", {"file_path": f"{VIEW}/docs/b2/business-spec.md"}, "key-checker", False),
    ("Write", {"file_path": f"{SEALED}/key-checker/k1.yaml"}, "key-checker", False),
    ("Write", {"file_path": f"{SEALED}/question-author/q.md"}, "key-checker", True),
    ("Glob", {"pattern": "**/*", "path": f"{SEALED}/codex"}, "builder", True),
    ("Edit", {"file_path": f"{LEAD}/docs/b2/board.md"}, None, False),
    ("Read", {"file_path": f"{MAIN}/docs/runs/run-log.md"}, "key-checker", True),
    ("Grep", {"pattern": "rate"}, "question-author", True),
]


def _blocked(check: Callable[..., None], *args: object) -> bool:
    try:
        check(*args)
    except SystemExit as stop:
        assert stop.code == 2
        return True
    return False


@pytest.fixture(autouse=True)
def _no_b1_marker(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "B1_DONE", tmp_path / "b1-done")
    monkeypatch.setattr(rules, "B2A_STARTED", tmp_path / "b2a-started")


@pytest.mark.parametrize(("command", "cwd", "agent", "blocked"), BASH_CASES)
def test_bash_rules(command: str, cwd: str, agent: str | None, blocked: bool) -> None:
    assert _blocked(rules.check_bash, command, Path(cwd), agent) is blocked


@pytest.mark.parametrize(("tool", "tool_input", "agent", "blocked"), FILE_CASES)
def test_file_tool_rules(
    tool: str, tool_input: dict[str, object], agent: str | None, blocked: bool
) -> None:
    check = rules.check_paths
    assert _blocked(check, tool, tool_input, Path(LEAD), agent) is blocked


def _hook(entry: Path, command: str, **identity: str) -> int:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": LEAD}
    run = subprocess.run(
        [str(_SYSTEM_PYTHON), str(entry)],
        input=json.dumps({**payload, **identity}),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    return run.returncode


@pytest.mark.skipif(not _SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3")
def test_entry_blocks_and_allows_under_system_python() -> None:
    entry = _HOOKS / "guard_bash.py"
    assert _hook(entry, "timeout 60 ug codex exec") == 2
    assert _hook(entry, "git add .") == 2
    assert _hook(entry, "ls -la") == 0


# (identity keys in the hook input, command, exit code)
IDENTITY_CASES = [
    ({}, f"ls {SEALED}/question-author", 0),
    ({"agent_id": "a1"}, "ls -la", 2),
    ({"agent_id": "a1", "agent_type": ""}, "ls -la", 2),
    ({"agent_id": "a1", "agent_type": "general-purpose"}, f"ls {SEALED}/codex", 2),
    ({"agent_id": "a1", "agent_type": "Explore"}, "ls -la", 2),
    ({"agent_type": "general-purpose"}, "ls -la", 2),
    ({"agent_id": "a1", "agent_type": "builder"}, "ls -la", 0),
    ({"agent_id": "a1", "agent_type": "builder"}, f"ls {SEALED}/codex", 2),
]


@pytest.mark.skipif(not _SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3")
@pytest.mark.parametrize(("identity", "command", "code"), IDENTITY_CASES)
def test_entry_fails_closed_on_agent_identity(
    identity: dict[str, str], command: str, code: int
) -> None:
    assert _hook(_HOOKS / "guard_bash.py", command, **identity) == code


@pytest.mark.skipif(not _SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3")
@pytest.mark.parametrize(
    "broken", ["raise RuntimeError('boom')\n", "def main(:\n", "def main():\n    1/0\n"]
)
def test_entry_fails_closed(tmp_path: Path, broken: str) -> None:
    shutil.copy(_HOOKS / "guard_bash.py", tmp_path / "guard_bash.py")
    (tmp_path / "guard_rules.py").write_text(broken)
    assert _hook(tmp_path / "guard_bash.py", "ls -la") == 2


# (hook input identity keys, agent type returned, or None when blocked)
AGENT_OF_CASES = [
    ({}, None, False),
    ({"session_id": "s1"}, None, False),
    ({"agent_id": "a1", "agent_type": "builder"}, "builder", False),
    ({"agent_id": "a1", "agent_type": "key-checker"}, "key-checker", False),
    ({"agent_id": "a1"}, None, True),
    ({"agent_id": "a1", "agent_type": ""}, None, True),
    ({"agent_id": "a1", "agent_type": "Explore"}, None, True),
    ({"agent_id": "a1", "agent_type": 3}, None, True),
]


@pytest.mark.parametrize(("data", "agent", "blocked"), AGENT_OF_CASES)
def test_agent_of(data: dict[str, object], agent: str | None, blocked: bool) -> None:
    if blocked:
        assert _blocked(rules.agent_of, data)
    else:
        assert rules.agent_of(data) == agent
