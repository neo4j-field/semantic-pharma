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
# A builder or reviewer worktree, made by the WorktreeCreate hook.
WPA = f"{rules.WP}/agent-a1"
SHA = "a" * 40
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
    (f"{LEAD}/scripts/b2/codex-run.sh key {SEALED}/briefs/k1.md", LEAD, None, True),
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
    ("tee scripts/b2/launch.py < /dev/null", LEAD, None, False),
    ("tee scripts/b2/ci_wait.py < /dev/null", LEAD, None, False),
    ("sort -o scripts/live/guard.py a", LEAD, None, True),
    ("echo x > tests/scripts/test_b2_guard.py", LEAD, None, False),
    ("sed -i s/a/b/ tests/scripts/test_b2_guard.py", LEAD, None, False),
    ("cat tests/scripts/test_b2_guard.py", LEAD, None, False),
    ("cat a > docs/b2/approval.md", LEAD, None, True),
    ("cd .claude && tee settings.json", LEAD, None, True),
    ("cd tests/scripts && sed -i s/a/b/ test_b2_guard.py", LEAD, None, False),
    ("cd scripts/b2 && cat a > codex-run.sh", LEAD, None, True),
    ("cd scripts/b2 && cat a > codex-readcheck.sh", LEAD, None, False),
    ("cd docs/b2 && cat a > approval.md", LEAD, None, True),
    ("cd .claude && cat a > settings.json", LEAD, None, True),
    ("cd tests/scripts && cat a > test_b2_guard.py", LEAD, None, False),
    ("cd tests && cat a > scripts/test_b2_guard.py", LEAD, None, False),
    ("cd docs && cat a >> b2/approval.md", LEAD, None, True),
    ("cd tests/scripts; cat a > test_b2_guard.py", LEAD, None, False),
    ('cd "tests/scripts" && cat a 2> test_b2_guard.py', LEAD, None, False),
    ("(cd docs) && cat a > docs/b2/approval.md", LEAD, None, True),
    ("cd docs/b2 && cat a > board.md", LEAD, None, False),
    ("pushd docs/b2 && cat a > approval.md", LEAD, None, True),
    ("pushd docs/b2 && cat a > board.md", LEAD, None, False),
    ("sh -c 'cat a > CLAUDE.md'", LEAD, None, True),
    ("eval 'cat a > CLAUDE.md'", LEAD, None, True),
    ('bash -c "cd docs/b2 && cat a > approval.md"', LEAD, None, True),
    ("sh -c 'cat a >> tests/scripts/test_b2_guard.py'", LEAD, None, False),
    ("timeout 5 sh -c 'cat a 2> .claude/settings.json'", LEAD, None, True),
    ("sh -c \"sh -c 'cat a > CLAUDE.md'\"", LEAD, None, True),
    ("sh -c 'cat a > docs/b2/board.md'", LEAD, None, False),
    ('sh -c "cat a > \'CLAUDE.md"', LEAD, None, True),
    ("eval 'cat a > x\\'", LEAD, None, True),
    ("cat CLAUDE.md", LEAD, None, False),
    ("echo x > docs/b2/board.md", LEAD, None, False),
    ("python -c 'print(1)'", LEAD, None, True),
    ("python -m pytest", LEAD, None, True),
    ("python /tmp/x.py", LEAD, None, True),
    ("python3 src/pharma_eval/cli.py", LEAD, None, True),
    ("uv run python scripts/b2/fast_checks.py < /dev/null", LEAD, None, False),
    (
        f"uv run python scripts/b2/ci_wait.py b2 {'a' * 40} < /dev/null",
        LEAD,
        None,
        False,
    ),
    (
        "uv run python scripts/b2/fast_checks.py --shard 0 < /dev/null",
        LEAD,
        None,
        False,
    ),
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
    # The reviewer only reads.
    ("git commit -m x docs/b2/board.md", LEAD, "reviewer", True),
    ("git merge b2-pkg-a", LEAD, "reviewer", True),
    ("git -C . stash", LEAD, "reviewer", True),
    ("uv sync", LEAD, "reviewer", True),
    ("uv lock", LEAD, "reviewer", True),
    ("mkdir /tmp/x", LEAD, "reviewer", True),
    ("uv run ruff format scripts/b2", LEAD, "reviewer", True),
    ("uv run ruff check --fix scripts/b2", LEAD, "reviewer", True),
    ("uv run ruff format --check scripts/b2", LEAD, "reviewer", False),
    ("git diff HEAD~1 -- scripts/b2", LEAD, "reviewer", False),
    ("uv run pytest -q tests/scripts", LEAD, "reviewer", False),
    # The reviewer lists branches, and makes, moves or deletes none.
    ("git branch", WPA, "reviewer", False),
    ("git branch -a", WPA, "reviewer", False),
    ("git branch -r -vv", WPA, "reviewer", False),
    ("git branch --show-current", WPA, "reviewer", False),
    ("git branch --contains HEAD", WPA, "reviewer", False),
    ("git branch --merged=b2 -a", WPA, "reviewer", False),
    ("git branch --no-merged -r", WPA, "reviewer", False),
    ("git branch --list 'wp/*'", WPA, "reviewer", False),
    ("git -C . branch -a", WPA, "reviewer", False),
    ("git branch wp/new", WPA, "reviewer", True),
    ("git branch -a wp/new", WPA, "reviewer", True),
    ("git branch --contains HEAD wp/new", WPA, "reviewer", True),
    ("git branch -u origin/b2", WPA, "reviewer", True),
    ("git branch --set-upstream-to=origin/b2", WPA, "reviewer", True),
    ("git branch --unset-upstream", WPA, "reviewer", True),
    ("git branch --track wp/x origin/b2", WPA, "reviewer", True),
    ("git branch -d wp/x", WPA, "reviewer", True),
    ("git branch -c wp/x wp/y", WPA, "reviewer", True),
    ("git branch -f wp/x HEAD", WPA, "reviewer", True),
    ("git branch --edit-description", WPA, "reviewer", True),
    ("git branch -av", WPA, "reviewer", False),
    ("git branch -rvv", WPA, "reviewer", False),
    ("git branch -ad wp/x", WPA, "reviewer", True),
    ("git branch -vf wp/x", WPA, "reviewer", True),
    # The reviewer writes no file through git.
    ("git diff --output=x.patch HEAD", WPA, "reviewer", True),
    ("git log -p --output x.patch", WPA, "reviewer", True),
    # A `git -C * log *` rule matches any words between -C and log, so with -C
    # git runs only a read, with only -C before it and no external diff or
    # textconv command, for every caller.
    ("git -C . log -1", LEAD, None, False),
    ("git -C . worktree list", LEAD, None, False),
    ("git -C . branch -a", LEAD, None, False),
    ("git -C . diff --text HEAD", LEAD, None, False),
    ("git -C . -c core.pager='sh -c x' log -1", LEAD, None, True),
    ("git -C . --config-env=core.pager=X log -1", LEAD, None, True),
    ("git -C . --no-pager log -1", LEAD, None, True),
    ("git -C . -c diff.external=x diff HEAD", WPA, "reviewer", True),
    ("git -C . reset --hard log", LEAD, None, True),
    ("git -C . config core.hooksPath /tmp/h diff", LEAD, None, True),
    ("git -C . tag -f show", LEAD, None, True),
    ("git -C . commit -m log docs/a.md", LEAD, None, True),
    ("git -C . diff --ext-diff HEAD", LEAD, None, True),
    ("git -C . log -p --textconv", LEAD, None, True),
    ("git -C . show --textc HEAD", LEAD, None, True),
    ("git -C . --exec-path=/tmp/x log -1", LEAD, None, True),
    ("git -C . --exec-path /tmp/x log -1", LEAD, None, True),
    ("git -C . --git-dir=/tmp/x/.git log -1", LEAD, None, True),
    ("git -C . --git-dir /tmp/x/.git log -1", LEAD, None, True),
    ("git -C . --work-tree=/tmp/x log -1", LEAD, None, True),
    ("git -C . --work-tree /tmp/x log -1", LEAD, None, True),
    # git reads a relative second -C against the first, not against cwd.
    (f"git -C {LEAD} -C . status", WPA, "builder", True),
    ("git -C . -C src log -1", LEAD, None, True),
    # git grep runs no command on the files it matches, for every caller.
    ("git grep -n x -- src", LEAD, None, False),
    ("git grep -e FOO", WPA, "reviewer", False),
    ("git grep -O x", LEAD, None, True),
    ("git grep -Ovim x", LEAD, None, True),
    ("git grep -nOvim x", WPA, "reviewer", True),
    ("git grep --open-files-in-pager=vim x", LEAD, None, True),
    ("git grep --open x", LEAD, None, True),
    ("git -C . grep -O x", WPA, "reviewer", True),
    # Grouped short branch flags count letter by letter.
    ("git branch -av", LEAD, None, False),
    ("git branch -fd wp/x", LEAD, None, True),
    ("git branch -df wp/x", LEAD, None, True),
    ("git branch -Dq wp/x", LEAD, None, True),
    ("git branch -mf wp/x wp/y", LEAD, None, True),
    # No command sets, unsets or clears a variable git uses, for every caller.
    ("GIT_PAGER='sh -c x' git log -1", LEAD, None, True),
    ("GIT_EDITOR='sh -c x'; git commit -m y", LEAD, None, True),
    ("export GIT_PAGER=x; git log", LEAD, None, True),
    ("declare -x GIT_SSH_COMMAND=x; git fetch", LEAD, None, True),
    ("GIT_EDITOR+=' ; sh'; git commit", LEAD, None, True),
    ("GIT_EDITOR[0]=x; git commit", LEAD, None, True),
    ("EDITOR='sh -c x' git commit", LEAD, None, True),
    ("VISUAL=x git log -1", WPA, "reviewer", True),
    ("unset GIT_EDITOR; git commit", LEAD, None, True),
    ("env -u GIT_EDITOR EDITOR=x git commit", LEAD, None, True),
    ("env -i git commit", LEAD, None, True),
    ("env - git commit", LEAD, None, True),
    ("env --unset=GIT_EDITOR git commit", LEAD, None, True),
    ("env -C . -i git commit", LEAD, None, True),
    (
        "GIT_CONFIG_COUNT=1 GIT_CONFIG_KEY_0=core.fsmonitor "
        "GIT_CONFIG_VALUE_0='sh -c x' uv run python scripts/b2/fast_checks.py",
        LEAD,
        None,
        True,
    ),
    ("GIT_CONFIG_PARAMETERS=x uv run pytest tests/scripts", LEAD, None, True),
    ("export FOO=1; unset FOO", LEAD, None, False),
    ("env FOO=1 git status", LEAD, None, False),
    ("GIT_EXTERNAL_DIFF=x git diff", LEAD, None, True),
    ("env GIT_PAGER=less git log", LEAD, None, True),
    ("PAGER='sh -c x' git log -1", WPA, "reviewer", True),
    ("GIT_EDITOR=true git merge --continue", LEAD, None, False),
    ("GIT_PAGER=cat git log -1", WPA, "reviewer", False),
    ("PAGER=cat git log -1", LEAD, None, False),
    ("FOO=1 git status", LEAD, None, False),
    # The reviewer moves its own worktree to the commit under review, and
    # nothing else.
    (f"git switch --detach {SHA}", WPA, "reviewer", False),
    ("git switch --detach abc1234", WPA, "reviewer", False),
    ("git switch --detach ABC1234", WPA, "reviewer", False),
    ("git switch --detach", WPA, "reviewer", True),
    (f"git switch --detach {SHA} {SHA}", WPA, "reviewer", True),
    ("git switch --detach main", WPA, "reviewer", True),
    (f"git switch --discard-changes --detach {SHA}", WPA, "reviewer", True),
    ("git switch -c wp/x", WPA, "reviewer", True),
    ("git switch main", WPA, "reviewer", True),
    (f"git checkout {SHA}", WPA, "reviewer", True),
    (f"git switch --detach {SHA}", LEAD, None, True),
    # A builder names its branch in its own worktree.
    ("git switch -c wp/b2-design", WPA, "builder", False),
    # git writes to pinned files.
    ("git rm .claude/settings.json", LEAD, None, True),
    ("git mv CLAUDE.md x.md", LEAD, None, True),
    ("git restore --source HEAD~1 scripts/b2/launch.py", LEAD, None, False),
    ("git checkout -- CLAUDE.md", LEAD, None, True),
    ("git diff --output=CLAUDE.md", LEAD, None, True),
    ("git diff --output CLAUDE.md", LEAD, None, True),
    ("git diff --output=/tmp/d.txt", LEAD, None, False),
    # No uv command in the main checkout.
    (f"uv sync --directory {MAIN}", LEAD, None, True),
    (f"uv --directory={MAIN} run pytest", LEAD, None, True),
    (f"uv run --project {MAIN} pytest", LEAD, None, True),
    (f"cd {MAIN} && uv run pytest", LEAD, None, True),
    (f"timeout 60 uv run --cwd {MAIN} pytest", LEAD, None, True),
    ("uv run --directory . pytest -q", LEAD, None, False),
    # Globs are expanded, and home folder globs are blocked.
    ("cat ~/.d*/token-cache.json", LEAD, None, True),
    ("cat ~/.c?dex/auth.json", LEAD, None, True),
    ("cat ~/*/auth.json", LEAD, None, True),
    ("cat ~/.databricks/token-cache.json", LEAD, None, True),
    (f"cat {MAIN}/runs-l*/aura1-db-id.txt", LEAD, None, True),
    (f"cat {rules.BASE}/**/token.txt", LEAD, None, True),
    ("cat ~/.claude/ucode-settings.json", LEAD, None, True),
    ("ls scripts/b2/*.py", LEAD, None, False),
    # More write forms on pinned files.
    ("sort -oCLAUDE.md x", LEAD, None, True),
    ("sort -ro CLAUDE.md x", LEAD, None, True),
    ("sort --output CLAUDE.md x", LEAD, None, True),
    ("sort -o /tmp/out.txt x", LEAD, None, False),
    ("sed -n '1w CLAUDE.md' x", LEAD, None, True),
    ("sed -n '$w CLAUDE.md' x", LEAD, None, True),
    ("uv run ruff format scripts/b2/launch.py", LEAD, None, False),
    ("uv run ruff check --fix scripts/b2", LEAD, None, False),
    ("uv run ruff format", LEAD, None, True),
    ("uv run ruff format --check scripts/b2", LEAD, None, False),
    ("uv run ruff format tests/scripts/test_run_scripts.py", LEAD, None, False),
    # A worktree may not go into the main checkout.
    (f"git worktree add {MAIN}/wt b2-pkg-a", LEAD, None, True),
    (f"git worktree add -b x {MAIN}/wt", LEAD, None, True),
    (f"git -C {MAIN} worktree add ./wt b2-pkg-a", LEAD, None, True),
    # Nothing prints the environment.
    ("env", LEAD, None, True),
    ("env -0", LEAD, None, True),
    ("timeout 5 env", LEAD, None, True),
    ("printenv", LEAD, None, True),
    ("printenv HOME", LEAD, None, True),
    ("export", LEAD, None, True),
    ("export -p", LEAD, None, True),
    ("set", LEAD, None, True),
    ("declare -p", LEAD, None, True),
    ("typeset -p", LEAD, None, True),
    ("jq -n env", LEAD, None, True),
    ("jq -n '$ENV.HOME'", LEAD, None, True),
    ("ps eww", LEAD, None, True),
    ("ps -E -p 1", LEAD, None, True),
    ("ps -o pid,etime,stat,command", LEAD, None, False),
    ("ps -o pid,etime,stat,command -p 1", LEAD, None, False),
    ("ps -axo pid,etime,stat,command", LEAD, None, False),
    ("ps -axo pid,etime,stat,command -p 1", LEAD, None, False),
    ("ps -axE", LEAD, None, True),
    ("ps -ax e", LEAD, None, True),
    ("ps -axo pid,command e", LEAD, None, True),
    ("ps axE", LEAD, None, True),
    ("ps auxE", LEAD, None, True),
    ("ps E -p 1", LEAD, None, True),
    ("ps aux", LEAD, None, False),
    ("set -euo pipefail", LEAD, None, False),
    ("export A=1", LEAD, None, False),
    ("env A=1 uv run pytest -q", LEAD, None, False),
    ("jq -r .name x.json", LEAD, None, False),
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
    ("Grep", {"pattern": "x", "path": "~/projects/neo4j-field"}, None, True),
    ("Grep", {"pattern": "x", "path": MAIN}, None, True),
    ("Glob", {"pattern": "~/projects/neo4j-field/**/*.txt"}, None, True),
    ("Grep", {"pattern": "x", "path": f"{LEAD}/scripts"}, None, False),
    ("Glob", {"pattern": "**/*.md"}, None, False),
    ("Read", {"file_path": "~/.claude/ucode-settings.json"}, None, True),
    ("Read", {"file_path": "~/.databricks/token-cache.json"}, None, True),
    ("Read", {"file_path": "~/.ucode/x.json"}, "builder", True),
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


@pytest.mark.parametrize(
    "command", ['sh -c "cat a > \'CLAUDE.md"', "eval 'cat a > x\\'"]
)
def test_a_body_that_will_not_parse_is_denied_with_a_reason(
    command: str, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _blocked(rules.check_bash, command, Path(LEAD), None)
    assert "body that will not parse" in capsys.readouterr().err


@pytest.mark.parametrize(("tool", "tool_input", "agent", "blocked"), FILE_CASES)
def test_file_tool_rules(
    tool: str, tool_input: dict[str, object], agent: str | None, blocked: bool
) -> None:
    check = rules.check_paths
    assert _blocked(check, tool, tool_input, Path(LEAD), agent) is blocked


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def merge_repo(tmp_path: Path) -> Path:
    """A repo with a docs-only branch and a branch that changes code."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "b2")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    (repo / "docs").mkdir()
    (repo / "docs" / "a.md").write_text("a\n")
    _git(repo, "add", "docs/a.md")
    _git(repo, "commit", "-q", "-m", "base")
    for branch, path in (("docs-only", "docs/b.md"), ("code", "scripts/x.py")):
        _git(repo, "checkout", "-q", "-b", branch, "b2")
        (repo / path).parent.mkdir(exist_ok=True)
        (repo / path).write_text("x\n")
        _git(repo, "add", path)
        _git(repo, "commit", "-q", "-m", branch)
    _git(repo, "checkout", "-q", "b2")
    return repo


@pytest.mark.parametrize(
    ("command", "blocked"),
    [
        ("git merge docs-only", False),
        ("git merge --no-ff -m 'merge docs' docs-only", False),
        ("git merge code", True),
        ("git merge docs-only code", True),
        ("git merge no-such-branch", True),
        ("git merge", True),
        ("git merge --abort", False),
    ],
)
def test_merge_after_b2a_brings_docs_only(
    merge_repo: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    blocked: bool,
) -> None:
    marker = tmp_path / "b2a-started"
    marker.write_text("")
    monkeypatch.setattr(rules, "B2A_STARTED", marker)
    assert _blocked(rules.check_bash, command, merge_repo, None) is blocked


def test_merge_before_b2a_is_not_checked(merge_repo: Path) -> None:
    assert not _blocked(rules.check_bash, "git merge code", merge_repo, None)


def _b2_gains(repo: Path, path: str) -> None:
    (repo / path).parent.mkdir(exist_ok=True)
    (repo / path).write_text("new\n")
    _git(repo, "add", path)
    _git(repo, "commit", "-q", "-m", f"b2 gains {path}")


def test_the_lead_merges_only_a_branch_that_holds_the_b2_tip(
    merge_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "LEAD_TREE", merge_repo)
    sha = subprocess.run(
        ["git", "-C", str(merge_repo), "rev-parse", "code"],
        capture_output=True, text=True, check=True,
    ).stdout.strip()  # fmt: skip
    merge = "git merge --no-ff -m 'merge code' code"
    assert not _blocked(rules.check_bash, merge, merge_repo, None)
    _b2_gains(merge_repo, "docs/board.md")
    assert not _blocked(rules.check_bash, merge, merge_repo, None)
    assert not _blocked(rules.check_bash, f"git merge --no-ff {sha}", merge_repo, None)
    # A test reads the approval record, so a change to it is not docs-only.
    _b2_gains(merge_repo, "docs/b2/approval.md")
    assert _blocked(rules.check_bash, merge, merge_repo, None)
    _b2_gains(merge_repo, "scripts/y.py")
    assert _blocked(rules.check_bash, merge, merge_repo, None)
    assert _blocked(rules.check_bash, f"git merge --no-ff {sha}", merge_repo, None)
    assert _blocked(rules.check_bash, "git merge docs-only", merge_repo, None)
    assert _blocked(rules.check_bash, "git merge no-such-branch", merge_repo, None)
    assert _blocked(rules.check_bash, "git merge", merge_repo, None)
    assert not _blocked(rules.check_bash, "git merge --abort", merge_repo, None)
    monkeypatch.setattr(rules, "LEAD_TREE", tmp_path / "elsewhere")
    assert not _blocked(rules.check_bash, merge, merge_repo, None)


def test_git_failure_blocks_a_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(rules, "git_out", lambda *_: None)
    assert _blocked(rules.check_bash, "git commit -m x", Path(LEAD), None)


def test_git_timeout_reads_as_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    def slow(*_: object, **kwargs: object) -> None:
        assert kwargs["timeout"] == rules.GIT_TIMEOUT
        raise subprocess.TimeoutExpired("git", rules.GIT_TIMEOUT)

    monkeypatch.setattr(rules.subprocess, "run", slow)
    assert rules.git_out(Path(LEAD), "status") is None
    assert _blocked(rules.git_must, Path(LEAD), "status")


def test_globs_find_hidden_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "dot-claude" / "ucode-settings.json"
    settings.parent.mkdir()
    settings.write_text("{}")
    sealed = tmp_path / "sealed-folder"
    (sealed / "codex").mkdir(parents=True)
    monkeypatch.setattr(rules, "UCODE_SETTINGS", settings)
    monkeypatch.setattr(rules, "SEALED", sealed)
    check, here = rules.check_bash, Path(LEAD)
    assert _blocked(check, f"cat {tmp_path}/dot-claude/u*-s*.json", here, None)
    assert _blocked(check, f"grep -r x {tmp_path}/dot-claude", here, None)
    assert _blocked(check, f"ls {tmp_path}/sealed-f*/codex", here, "builder")
    assert not _blocked(check, f"ls {tmp_path}/sealed-f*/codex", here, None)
    assert not _blocked(check, f"ls {tmp_path}/dot-claude", here, None)


def test_settings_hook_timeout_covers_git_timeout() -> None:
    settings = json.loads((_HOOKS.parent / "settings.json").read_text())
    hooks = [h for e in settings["hooks"]["PreToolUse"] for h in e["hooks"]]
    assert all(h["timeout"] >= 30 for h in hooks)
    deny = settings["permissions"]["deny"]
    for rule in ("~/.databricks/**", "~/.codex/**", "~/.ucode/**"):
        assert f"Read({rule})" in deny
    assert "Read(~/.claude/ucode-settings.json)" in deny
    kit = [r for r in deny if "test_b2_" in r or "scripts/b2/" in r]
    assert kit == ["Edit(**/scripts/b2/codex-run.sh)"]


def test_lead_runs_the_b2_scripts_and_the_scorer() -> None:
    settings = json.loads((_HOOKS.parent / "settings.json").read_text())
    allow = settings["permissions"]["allow"]
    for rule in ("python scripts/b2/*", "python scripts/live/*", "pharma-score *"):
        assert f"Bash(uv run {rule})" in allow
    b2 = [r for r in allow if r.startswith("Bash(uv run python scripts/b2/")]
    assert b2 == ["Bash(uv run python scripts/b2/*)"]
    for command in (
        f"uv run python scripts/b2/leak_scan.py --schemas {SEALED}/q < /dev/null",
        "uv run pharma-score extract --max-calls 5 x < /dev/null",
    ):
        assert not _blocked(rules.check_bash, command, Path(LEAD), None)


def _hook(entry: Path, command: str, cwd: str = LEAD, **identity: str) -> int:
    payload = {"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}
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


# (identity keys in the hook input, working folder, command, exit code)
IDENTITY_CASES = [
    ({}, LEAD, f"ls {SEALED}/question-author", 0),
    ({"agent_id": "a1"}, LEAD, "ls -la", 2),
    ({"agent_id": "a1", "agent_type": ""}, LEAD, "ls -la", 2),
    (
        {"agent_id": "a1", "agent_type": "general-purpose"},
        LEAD,
        f"ls {SEALED}/codex",
        2,
    ),
    ({"agent_id": "a1", "agent_type": "Explore"}, LEAD, "ls -la", 2),
    ({"agent_type": "general-purpose"}, LEAD, "ls -la", 2),
    ({"agent_id": "a1", "agent_type": "builder"}, WPA, "ls -la", 0),
    ({"agent_id": "a1", "agent_type": "builder"}, WPA, f"ls {SEALED}/codex", 2),
    ({"agent_id": "a1", "agent_type": "builder"}, LEAD, "ls -la", 2),
    ({"agent_id": "a1", "agent_type": "reviewer"}, WPA, "git status", 0),
    ({"agent_id": "a1", "agent_type": "reviewer"}, f"{rules.WP}/agent-b2", "ls", 2),
    # The calibration authors run in the author view and nowhere else.
    ({"agent_id": "a1", "agent_type": "key-checker"}, VIEW, "ls", 0),
    ({"agent_id": "a1", "agent_type": "question-author"}, VIEW, "ls", 0),
    ({"agent_id": "a1", "agent_type": "key-checker"}, VIEW, f"ls {SEALED}/codex", 2),
    ({"agent_id": "a1", "agent_type": "question-author"}, LEAD, "ls", 2),
    ({"agent_id": "a1", "agent_type": "question-author"}, VIEW, "git status", 2),
]


@pytest.mark.skipif(not _SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3")
@pytest.mark.parametrize(("identity", "cwd", "command", "code"), IDENTITY_CASES)
def test_entry_fails_closed_on_agent_identity(
    identity: dict[str, str], cwd: str, command: str, code: int
) -> None:
    assert _hook(_HOOKS / "guard_bash.py", command, cwd, **identity) == code


# (tool, file path, working folder, exit code) for builder a1
ENTRY_FILE_CASES = [
    ("Read", f"{LEAD}/CLAUDE.md", LEAD, 2),
    ("Read", f"{LEAD}/CLAUDE.md", WPA, 0),
    ("Edit", f"{LEAD}/src/x.py", WPA, 2),
    ("Write", f"{rules.WP}/agent-b2/src/x.py", WPA, 2),
    ("Write", f"{WPA}/src/x.py", WPA, 0),
]


@pytest.mark.skipif(not _SYSTEM_PYTHON.exists(), reason="no /usr/bin/python3")
@pytest.mark.parametrize(("tool", "path", "cwd", "code"), ENTRY_FILE_CASES)
def test_entry_checks_the_working_folder_and_write_paths_for_file_tools(
    tool: str, path: str, cwd: str, code: int
) -> None:
    payload = {
        "tool_name": tool,
        "tool_input": {"file_path": path},
        "cwd": cwd,
        "agent_id": "a1",
        "agent_type": "builder",
    }
    run = subprocess.run(
        [str(_SYSTEM_PYTHON), str(_HOOKS / "guard_bash.py")],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert run.returncode == code
    assert ("own worktree" in run.stderr) is (code == 2)


OTHER = f"{rules.WP}/agent-b2"

# (command, working folder, agent type, blocked), with home = WPA
CONFINED_BASH_CASES = [
    ("git status", WPA, "builder", False),
    ("cd src && git status", WPA, "builder", False),
    (f"git -C {WPA}/src status", WPA, "builder", False),
    ("echo x > notes.txt", WPA, "builder", False),
    ("uv run pytest -q > /dev/null 2>&1", WPA, "builder", False),
    ("mkdir -p build/x", WPA, "builder", False),
    (f"ls {LEAD}", WPA, "builder", False),
    (f"cat {OTHER}/.fast-checks.txt", WPA, "reviewer", False),
    (f"git --no-pager diff {SHA}", WPA, "reviewer", False),
    (f"cd {LEAD} && git commit -m x docs/a.md", WPA, "builder", True),
    (f"cd {OTHER} && git switch --detach abc1234", WPA, "reviewer", True),
    (f"cd {WPA}/../agent-b2", WPA, "builder", True),
    (f"pushd {LEAD}", WPA, "builder", True),
    (f"git -C {LEAD} status", WPA, "builder", True),
    (f"git -C {OTHER} log -1", WPA, "reviewer", True),
    (f"git -C {WPA} log -1", WPA, "reviewer", False),
    (f"git -C {WPA}/src grep -n x", WPA, "reviewer", False),
    (f"git -C {WPA} merge-tree --write-tree b2 HEAD", WPA, "reviewer", False),
    (f"git -C {LEAD} diff b2", WPA, "reviewer", True),
    (f"git -C {OTHER} show HEAD", WPA, "reviewer", True),
    (f"git -C {OTHER} branch -a", WPA, "reviewer", True),
    (f"git -C {WPA} -c core.pager=cat log -1", WPA, "reviewer", True),
    # git output files stay in the own worktree too.
    ("git diff --output=x.patch HEAD", WPA, "builder", False),
    (f"git diff --output={LEAD}/x.patch HEAD", WPA, "builder", True),
    (f"git log -p --output {OTHER}/x.patch", WPA, "builder", True),
    (f"git format-patch -o {LEAD}/p HEAD~1", WPA, "builder", True),
    (f"git --work-tree={LEAD} status", WPA, "builder", True),
    (f"git --git-dir {LEAD}/.git log -1", WPA, "builder", True),
    (f"echo x > {LEAD}/docs/a.md", WPA, "builder", True),
    (f"cd src && echo x > {OTHER}/a.md", WPA, "builder", True),
    (f"mkdir -p {LEAD}/x", WPA, "builder", True),
    (f"tee {OTHER}/x.txt < /dev/null", WPA, "builder", True),
    (f"sed -i '' s/a/b/ {LEAD}/docs/a.md", WPA, "builder", True),
    (f"uv run --directory {LEAD} pytest -q", WPA, "builder", True),
    ("uv run ruff format", WPA, "builder", False),
    ("uv run ruff check --fix src", WPA, "builder", False),
    (f"uv run ruff check {LEAD}/src", WPA, "builder", False),
    (f"uv run ruff format {LEAD}/src/x.py", WPA, "builder", True),
    (f"uv run ruff check --fix {LEAD}/src", WPA, "builder", True),
    (f"uv run ruff format {OTHER}", WPA, "builder", True),
    ("git worktree list", WPA, "builder", False),
    (f"git worktree remove --force {OTHER}", WPA, "builder", True),
    (f"git worktree add {rules.WP}/agent-zz b2", WPA, "builder", True),
    ("git worktree prune", WPA, "builder", True),
    ("git branch --show-current", WPA, "builder", False),
    ("git branch --list 'wp/*'", WPA, "builder", False),
    ("git branch -d wp/other", WPA, "builder", True),
    ("git branch -D wp/other", WPA, "builder", True),
    ("git branch --delete wp/other", WPA, "builder", True),
    ("git branch -m wp/other wp/x", WPA, "builder", True),
    ("git branch -av", WPA, "builder", False),
    ("git branch -ad wp/other", WPA, "builder", True),
    ("git branch -Dq wp/other", WPA, "builder", True),
]

# find actions that write or run commands are blocked for every caller.
FIND_CASES = [
    (f"find {LEAD}/src -name x.py", None, False),
    (f"find {LEAD}/src -name x.py -delete", None, True),
    (f"find {LEAD}/src -name x.py -exec rm {{}} +", None, True),
    ("find . -execdir ls ;", "builder", True),
    ("find . -ok rm {} ;", "builder", True),
    ("find . -okdir rm {} ;", None, True),
]


@pytest.mark.parametrize(("command", "agent", "blocked"), FIND_CASES)
def test_find_runs_no_delete_or_exec(
    command: str, agent: str | None, blocked: bool
) -> None:
    cwd, home = (Path(WPA), Path(WPA)) if agent else (Path(LEAD), None)
    assert _blocked(rules.check_bash, command, cwd, agent, home) is blocked


@pytest.fixture
def builder_home(tmp_path: Path) -> Path:
    """A builder worktree with tracked, staged, ignored and untracked files."""
    home = tmp_path / "agent-a1"
    home.mkdir()
    _git(home, "init", "-q", "-b", "wp/x")
    _git(home, "config", "user.email", "t@example.com")
    _git(home, "config", "user.name", "t")
    for folder in ("sub", ".claude/hooks", "src", "docs/b2"):
        (home / folder).mkdir(parents=True)
    files = ("tracked.py", "probe.py", "other.py", "sub/probe.py", "staged.py")
    pinned = (".claude/hooks/guard_rules.py", "docs/b2/approval.md")
    for name in (*files, *pinned, "src/x.py", "debug.log", ".claude/new.txt"):
        (home / name).write_text("x\n")
    (home / ".gitignore").write_text("*.log\n")
    (tmp_path / "outside.py").write_text("x\n")
    (home / "link.py").symlink_to(tmp_path / "outside.py")
    (home / "inner-link.py").symlink_to(home / "probe.py")
    _git(home, "add", "tracked.py", ".gitignore", "src/x.py", *pinned)
    _git(home, "commit", "-q", "-m", "base")
    _git(home, "add", "staged.py")
    return home


# (command, blocked) for a builder whose home and working folder are builder_home
RM_CASES = [
    ("rm probe.py", False),
    ("rm probe.py other.py", False),
    ("rm sub/probe.py", False),
    ("cd sub && rm probe.py", False),
    ("timeout 5 rm probe.py < /dev/null", False),
    ("rm {home}/probe.py", False),
    ("rm tracked.py", True),
    ("rm probe.py tracked.py", True),
    ("rm staged.py", True),
    ("rm debug.log", True),
    ("rm missing.py", True),
    ("rm sub", True),
    ("rm -r sub", True),
    ("rm -rf sub", True),
    ("rm -f probe.py", True),
    ("rm -i probe.py", True),
    ("rm -- probe.py", True),
    ("rm 'p*.py'", True),
    ("rm p?obe.py", True),
    ("rm {{probe,other}}.py", True),
    ("rm $HOME/probe.py", True),
    ("rm ~/probe.py", True),
    ("rm ../outside.py", True),
    ("rm {home}/../outside.py", True),
    ("rm link.py", True),
    ("rm inner-link.py", True),
    ("rm .git/HEAD", True),
    ("rm .claude/new.txt", True),
    ("rm", True),
    ("ls | xargs rm", True),
    ("echo tracked.py | xargs rm probe.py", True),
    ("sh -c 'rm tracked.py'", True),
    ("/bin/rm tracked.py", True),
    # A macOS disk ignores case, so a case variant names the tracked file.
    ("rm SRC/x.py", True),
    ("rm src/X.py", True),
    ("rm TRACKED.py", True),
    ("cd SRC && rm x.py", True),
    ("rm .CLAUDE/hooks/guard_rules.py", True),
    ("rm DOCS/b2/approval.md", True),
    ("rm SUB/probe.py", True),
    ("rm Probe.py", True),
]


@pytest.mark.parametrize(("command", "blocked"), RM_CASES)
def test_a_builder_removes_only_its_own_untracked_files(
    builder_home: Path, command: str, blocked: bool
) -> None:
    command = command.format(home=builder_home)
    check = rules.check_bash
    assert _blocked(check, command, builder_home, "builder", builder_home) is blocked
    assert (builder_home / "tracked.py").exists()


# (agent type, whether it has a home worktree)
NOT_BUILDERS = [
    (None, False),
    ("reviewer", True),
    ("question-author", False),
    ("key-checker", False),
]


@pytest.mark.parametrize(("agent", "home"), NOT_BUILDERS)
def test_no_one_but_a_builder_runs_rm(
    builder_home: Path, agent: str | None, home: bool
) -> None:
    args = (builder_home, agent, builder_home if home else None)
    assert _blocked(rules.check_bash, "rm probe.py", *args)


def test_rm_blocks_when_git_fails(
    builder_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "git_out", lambda *_: None)
    args = (builder_home, "builder", builder_home)
    assert _blocked(rules.check_bash, "rm probe.py", *args)


def test_exact_case_needs_each_part_as_listed_on_disk(builder_home: Path) -> None:
    assert rules.exact_case(builder_home / "sub" / "probe.py", builder_home)
    assert rules.exact_case(builder_home, builder_home)
    for wrong in ("SUB/probe.py", "sub/Probe.py", "missing.py", "sub/x/y.py"):
        assert not rules.exact_case(builder_home / wrong, builder_home)


def test_the_index_check_catches_a_case_variant_the_name_check_misses(
    builder_home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rules, "exact_case", lambda *_: True)
    monkeypatch.setattr(Path, "is_file", lambda _: True)
    args = (builder_home, "builder", builder_home)
    assert _blocked(rules.check_bash, "rm SRC/x.py", *args)
    assert not _blocked(rules.check_bash, "rm probe.py", *args)


def test_settings_allow_plain_rm() -> None:
    settings = json.loads((_HOOKS.parent / "settings.json").read_text())
    assert "Bash(rm *)" in settings["permissions"]["allow"]


# Read-only commands that dontAsk denied a reviewer for want of a rule.
READ_RULES = [
    "Bash(git grep *)",
    "Bash(cut *)",
    "Bash(tr *)",
    "Bash(git -C * log *)",
    "Bash(git -C * diff *)",
    "Bash(git -C * show *)",
    "Bash(git -C * grep *)",
    "Bash(git -C * merge-tree *)",
]


def test_settings_allow_the_read_commands_reviewers_need() -> None:
    settings = json.loads((_HOOKS.parent / "settings.json").read_text())
    allow = settings["permissions"]["allow"]
    assert [r for r in READ_RULES if r not in allow] == []
    # No -C rule names a git write. The `*` after -C spans words, so the guard
    # also runs only reads under -C.
    writes = {"commit", "push", "merge", "switch", "checkout", "reset", "branch"}
    for rule in allow:
        if rule.startswith("Bash(git -C * "):
            assert rule.split()[3] not in writes, rule


@pytest.mark.parametrize(("command", "cwd", "agent", "blocked"), CONFINED_BASH_CASES)
def test_builder_and_reviewer_bash_stays_in_their_own_worktree(
    command: str, cwd: str, agent: str, blocked: bool
) -> None:
    check = rules.check_bash
    assert _blocked(check, command, Path(cwd), agent, Path(WPA)) is blocked


# (tool, input, working folder, blocked), for a builder whose home is WPA
CONFINED_FILE_CASES = [
    ("Write", {"file_path": f"{WPA}/src/x.py"}, WPA, False),
    ("Edit", {"file_path": "src/x.py"}, WPA, False),
    ("Read", {"file_path": f"{LEAD}/CLAUDE.md"}, WPA, False),
    ("Read", {"file_path": f"{OTHER}/.fast-checks.txt"}, WPA, False),
    ("Grep", {"pattern": "x", "path": f"{LEAD}/scripts"}, WPA, False),
    ("Edit", {"file_path": f"{LEAD}/src/x.py"}, WPA, True),
    ("Write", {"file_path": f"{OTHER}/src/x.py"}, WPA, True),
    ("Write", {"file_path": f"{WPA}/../agent-b2/x.py"}, WPA, True),
    ("Write", {"file_path": "../agent-b2/x.py"}, WPA, True),
    ("NotebookEdit", {"notebook_path": f"{LEAD}/x.ipynb"}, WPA, True),
    ("Write", {"file_path": f"{rules.SCRATCH}/b2a-started"}, WPA, True),
]


@pytest.mark.parametrize(("tool", "tool_input", "cwd", "blocked"), CONFINED_FILE_CASES)
def test_builder_file_writes_stay_in_their_own_worktree(
    tool: str, tool_input: dict[str, object], cwd: str, blocked: bool
) -> None:
    check = rules.check_paths
    args = (tool, tool_input, Path(cwd), "builder", Path(WPA))
    assert _blocked(check, *args) is blocked


# (agent type, agent id, working folder, blocked)
OWN_TREE_CASES = [
    (None, None, LEAD, False),
    ("question-author", "a1", VIEW, False),
    ("key-checker", "a1", LEAD, False),
    ("builder", "a1", WPA, False),
    ("builder", "a1", f"{WPA}/src/pharma_eval", False),
    ("reviewer", "a1", WPA, False),
    ("builder", "a1", LEAD, True),
    ("builder", "a1", f"{LEAD}/docs", True),
    ("builder", "a1", str(rules.WP), True),
    ("builder", "a1", f"{rules.WP}/b2-design", True),
    ("builder", "a1", f"{WPA}/../agent-b2", True),
    ("reviewer", "a1", f"{rules.WP}/agent-b2", True),
    ("reviewer", "a1", f"{rules.WP}/agent-a10", True),
    ("reviewer", "a1", VIEW, True),
    ("reviewer", "a1", MAIN, True),
    ("builder", None, f"{rules.WP}/agent-None", True),
    ("builder", "", f"{rules.WP}/agent-", True),
    ("builder", "a1/..", WPA, True),
    ("builder", 7, f"{rules.WP}/agent-7", True),
]


@pytest.mark.parametrize(("agent", "agent_id", "cwd", "blocked"), OWN_TREE_CASES)
def test_builders_and_reviewers_work_only_in_their_own_worktree(
    agent: str | None, agent_id: object, cwd: str, blocked: bool
) -> None:
    check = rules.check_own_tree
    assert _blocked(check, agent, agent_id, Path(cwd)) is blocked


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
    ({"agent_id": "a1", "agent_type": "reviewer"}, "reviewer", False),
    # The b3 guard lets the calibration authors run, by the user's BLK-6 go.
    ({"agent_id": "a1", "agent_type": "key-checker"}, "key-checker", False),
    ({"agent_id": "a1", "agent_type": "question-author"}, "question-author", False),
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
