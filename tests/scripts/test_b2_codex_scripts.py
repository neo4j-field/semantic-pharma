"""Behavior of scripts/b2/codex-run.sh refusals and scripts/b2/codex-readcheck.sh.

Each test copies the script into a throwaway tree, because both find their
folders from the script's own path. No test reaches the real Codex. The run
tests point the copy at a fake Codex.
"""

import contextlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest

_B2 = Path(__file__).resolve().parents[2] / "scripts" / "b2"
_LEAD = "semantic-pharma-b2"


def _copy(base: Path, name: str) -> Path:
    target = base / _LEAD / "scripts" / "b2" / name
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(_B2 / name, target)
    return target


def _run(
    script: Path,
    *args: str,
    home: Path | None = None,
    extra: dict[str, str] | None = None,
) -> tuple[int, str]:
    env = {**os.environ, **({"HOME": str(home)} if home else {}), **(extra or {})}
    done = subprocess.run(
        ["/bin/bash", str(script), *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
        stdin=subprocess.DEVNULL,
        env=env,
    )
    return done.returncode, done.stdout + done.stderr


@pytest.fixture
def base(tmp_path: Path) -> Path:
    root = tmp_path.resolve()
    sealed = root / f"{_LEAD}-sealed"
    for folder in ("briefs", "codex", "key-checker"):
        (sealed / folder).mkdir(parents=True)
    (sealed / "briefs" / "k1.md").write_text("toy brief\n")
    (sealed / "briefs" / "k2.md").write_text("toy brief\n")
    (root / "stray.md").write_text("toy brief\n")
    venv = root / f"{_LEAD}-wp" / "author-venv" / "bin" / "python"
    venv.parent.mkdir(parents=True)
    venv.write_text("#!/bin/sh\nexit 0\n")
    venv.chmod(0o755)
    check = root / f"{_LEAD}-wp" / "author-view" / "scripts" / "b2"
    check.mkdir(parents=True)
    (check / "check_questions.py").write_text("print('ok')\n")
    return root


def _brief(base: Path, name: str = "k1.md") -> str:
    return str(base / f"{_LEAD}-sealed" / "briefs" / name)


# (arguments built from the base folder, what the refusal says)
INPUT_REFUSALS: list[tuple[Callable[[Path], list[str]], str]] = [
    (lambda b: ["review", _brief(b)], "task must be"),
    (lambda b: ["key", str(b / "missing.md")], "brief file is missing"),
    (lambda b: ["key", str(b / "stray.md")], "the brief must be in"),
    (lambda b: ["key", _brief(b), str(b)], "the folder must be under"),
]


@pytest.mark.parametrize(("args", "reason"), INPUT_REFUSALS)
def test_codex_run_refuses_bad_input(
    base: Path, args: Callable[[Path], list[str]], reason: str
) -> None:
    code, out = _run(_copy(base, "codex-run.sh"), *args(base))
    assert code == 2
    assert reason in out


def _rows(base: Path, *rows: tuple[str, int, str]) -> None:
    lines = [f"s\t{task}\t{rc}\t{_brief(base, b)}\tlog\n" for task, rc, b in rows]
    (base / f"{_LEAD}-sealed" / "codex-budget.tsv").write_text("".join(lines))


# (budget rows, task, brief, what the refusal says)
BUDGET_REFUSALS = [
    ([("key", 0, "k1.md")], "key", "k1.md", "already succeeded"),
    ([("key", 1, "k1.md"), ("key", 124, "k1.md")], "key", "k1.md", "2 attempts"),
    ([("author", 1, "k1.md")], "author", "k2.md", "author budget of 1 runs"),
    ([("key", 0, "k1.md"), ("key", 6, "k2.md")], "key", "k3.md", "key budget of 2"),
]


@pytest.mark.parametrize(("rows", "task", "brief", "reason"), BUDGET_REFUSALS)
def test_codex_run_budget(
    base: Path, rows: list[tuple[str, int, str]], task: str, brief: str, reason: str
) -> None:
    _rows(base, *rows)
    (base / f"{_LEAD}-sealed" / "briefs" / "k3.md").write_text("toy brief\n")
    code, out = _run(_fake_run_script(base, 1, 0), task, _brief(base, brief))
    assert code == 3
    assert reason in out


# The login status text the fake Codex prints. The script must never show it.
_STATUS = "Logged in using ChatGPT as status-secret"

# The codex calls of a run that passes, in order.
_CALLS = ("--version", "login", "exec")
# A fake Codex. Each call adds its first argument and the three key and
# endpoint variables it sees to calls. It prints the pinned version. Each
# `login status` call with CODEX_HOME set to the sealed codex-home adds a line
# to auth-calls and passes while there are at most AUTH_OK lines; any other
# login call fails. `exec` records its CODEX_HOME and arguments, starts a
# background sleep in its -C folder, the way a Codex shell call can, writes the
# final message and exits CODEX_RC.
_FAKE_CODEX = """#!/bin/bash
state={state}
o=${{OPENAI_BASE_URL-unset}} k=${{OPENAI_API_KEY-unset}} c=${{CODEX_API_KEY-unset}}
echo "$1 $o $k $c" >> "$state/calls"
case $1 in
  --version) echo 'codex-cli 0.172.0' ;;
  login)
    [[ $2 == status && $CODEX_HOME == {home} ]] || exit 9
    echo '{status}'
    echo x >> "$state/auth-calls"
    (( $(wc -l < "$state/auth-calls") <= {auth_ok} )) ;;
  exec)
    echo "$CODEX_HOME" > "$state/exec-home"
    printf '%s\\n' "$@" > "$state/exec-args"
    while (( $# > 0 )); do
      case $1 in -C) dir=$2 ;; -o) final=$2 ;; esac
      shift
    done
    cd "$dir"
    sleep 300 > /dev/null 2>&1 < /dev/null &
    echo $! > "$state/child"
    echo done > "$final"
    exit {codex_rc} ;;
esac
"""


# A fake timeout that reports 124 for a 120 s call naming HANG, and runs the
# real timeout for everything else.
_FAKE_TIMEOUT = """#!/bin/bash
if [[ $1 == 120 && " $* " == *" {hang} "* ]]; then exit 124; fi
exec {real} "$@"
"""


def _fake_run_script(
    base: Path, auth_ok: int, codex_rc: int, hang: str = "no-such-word"
) -> Path:
    state = base / "fake"
    state.mkdir()
    codex, wrap = state / "codex", state / "timeout"
    home = base / f"{_LEAD}-sealed" / "codex-home"
    codex.write_text(
        _FAKE_CODEX.format(
            state=state, home=home, status=_STATUS, auth_ok=auth_ok, codex_rc=codex_rc
        )
    )
    real = shutil.which("timeout") or "/opt/homebrew/bin/timeout"
    wrap.write_text(_FAKE_TIMEOUT.format(hang=hang, real=real))
    for tool in (codex, wrap):
        tool.chmod(0o755)
    script = _copy(base, "codex-run.sh")
    text = script.read_text()
    names = (("CODEX", codex), ("MANAGED", state / "none"))
    for name, value in (*names, ("TIMEOUT", wrap)):
        start = text.index(f"\n{name}=") + 1
        text = text[:start] + f"{name}={value}" + text[text.index("\n", start) :]
    script.write_text(text)
    return script


def _alive(pid: int) -> bool:
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        time.sleep(0.1)
    return True


# (login status calls that pass, Codex exit, script exit, budget rows, log text)
RUN_CASES = [
    (1, 0, 0, 1, None),
    (0, 0, 5, 0, "failed before the run"),
    (1, 1, 5, 0, "failed after a run that exited 1"),
    (2, 1, 1, 1, None),
    (1, 124, 124, 1, None),
]


@pytest.mark.skipif(shutil.which("lsof") is None, reason="no lsof")
@pytest.mark.parametrize(("auth_ok", "codex_rc", "code", "rows", "text"), RUN_CASES)
def test_codex_run_rechecks_auth_and_kills_leftovers(
    base: Path, auth_ok: int, codex_rc: int, code: int, rows: int, text: str | None
) -> None:
    script = _fake_run_script(base, auth_ok, codex_rc)
    child = base / "fake" / "child"
    try:
        got, out = _run(script, "key", _brief(base))
        assert got == code, out
        budget = base / f"{_LEAD}-sealed" / "codex-budget.tsv"
        assert len(budget.read_text().splitlines()) == rows
        watch = (base / _LEAD / "runs-local" / "b2" / "watcher.log").read_text()
        assert not (base / _LEAD / "docs" / "b2" / "blocked.md").exists()
        assert _STATUS not in out + watch
        if text is not None:
            assert f"codex login status {text}" in watch
            # The line names the exact login command the operator runs.
            fix = "-sealed/codex-home codex login, then the lead runs it again.\n"
            assert "The operator runs CODEX_HOME=/" in watch and watch.endswith(fix)
        if child.exists():
            pid = int(child.read_text())
            assert not _alive(pid)
            codex = base / f"{_LEAD}-sealed" / "codex"
            killed = f"killed leftover processes with a working folder under {codex}"
            assert f"{killed}: {pid}\n" in watch
    finally:
        if child.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(child.read_text()), 9)


@pytest.mark.skipif(shutil.which("lsof") is None, reason="no lsof")
def test_codex_run_execs_codex_directly_on_the_pinned_model(base: Path) -> None:
    script = _fake_run_script(base, 1, 0)
    state = base / "fake"
    sealed = base / f"{_LEAD}-sealed"
    # The caller's OpenAI endpoint and keys never reach Codex.
    extra = {
        "OPENAI_BASE_URL": "https://gateway.example",
        "OPENAI_API_KEY": "k",
        "CODEX_API_KEY": "k",
    }
    try:
        code, out = _run(script, "key", _brief(base), extra=extra)
        assert code == 0, out
        calls = (state / "calls").read_text().splitlines()
        assert calls == [f"{call} unset unset unset" for call in _CALLS]
        args = (state / "exec-args").read_text().splitlines()
        assert args[0] == "exec"
        assert args[args.index('model_provider="openai"') - 1] == "-c"
        assert args[args.index('forced_login_method="chatgpt"') - 1] == "-c"
        assert args[args.index("-m") + 1] == "gpt-6-sol"
        assert 'model_reasoning_effort="high"' in args
        # No codex-home config.toml exists, and an absent file passes.
        assert not (sealed / "codex-home" / "config.toml").exists()
        assert (state / "exec-home").read_text().strip() == str(sealed / "codex-home")
        (log,) = (sealed / "codex-logs").glob("key-*.jsonl")
        first = log.read_text().splitlines()[0]
        assert first == "# codex-cli 0.172.0, task key, model gpt-6-sol, effort high"
    finally:
        child = state / "child"
        if child.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(child.read_text()), 9)


def _config(base: Path, target: str) -> tuple[str, Path]:
    """The label and path of the managed or the codex-home Codex config."""
    if target == "managed":
        # _fake_run_script points MANAGED at this path.
        return "managed Codex config", base / "fake" / "none"
    path = base / f"{_LEAD}-sealed" / "codex-home" / "config.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    return "codex-home config", path


# (config text, the refused keys the refusal names); no value may show.
CONFIG_REFUSALS = [
    ('model_provider = "gw-secret"\n', "model_provider"),
    ('[model_providers.gw]\nname = "gw-secret"\n', "model_providers"),
    ('[ "model_providers" . gw ]\nname = "gw-secret"\n', "model_providers"),
    ('openai_base_url = "gw-secret"\n', "openai_base_url"),
    ('  base_url = "gw-secret"\n', "base_url"),
    ('notify = ["gw-secret"]\n', "notify"),
    ('chatgpt_base_url = "gw-secret"\n', "chatgpt_base_url"),
    ('profile = "gw-secret"\n', "profile"),
    ('[profiles.gw]\nname = "gw-secret"\n', "profiles"),
    ('[model_provider]\nname = "gw-secret"\n', "model_provider"),
    (
        'model_provider = "gw-secret"\nbase_url = "gw-secret"\n',
        "base_url, model_provider",
    ),
]


@pytest.mark.parametrize("target", ["managed", "home"])
@pytest.mark.parametrize(("text", "keys"), CONFIG_REFUSALS)
def test_codex_run_refuses_a_config_that_routes_codex(
    base: Path, target: str, text: str, keys: str
) -> None:
    script = _fake_run_script(base, 1, 0)
    label, path = _config(base, target)
    path.write_text(text)
    code, out = _run(script, "key", _brief(base))
    assert code == 2, out
    assert out == f"codex-run refused: the {label} {path} defines {keys}\n"
    # Only the version check ran; no login status or exec reached Codex.
    calls = (base / "fake" / "calls").read_text().splitlines()
    assert calls == ["--version unset unset unset"]
    budget = base / f"{_LEAD}-sealed" / "codex-budget.tsv"
    assert not budget.exists()


@pytest.mark.skipif(shutil.which("lsof") is None, reason="no lsof")
@pytest.mark.parametrize("target", ["managed", "home"])
def test_codex_run_allows_a_config_with_no_refused_key(base: Path, target: str) -> None:
    script = _fake_run_script(base, 1, 0)
    _, path = _config(base, target)
    # A comment and a key that only starts with a refused name both pass.
    path.write_text('model = "gpt-6-sol"\n# base_url = "x"\nprofile_note = 1\n')
    try:
        code, out = _run(script, "key", _brief(base))
        assert code == 0, out
        assert (base / "fake" / "exec-args").exists()
    finally:
        child = base / "fake" / "child"
        if child.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(child.read_text()), 9)


@pytest.mark.skipif(shutil.which("lsof") is None, reason="no lsof")
def test_codex_run_spares_a_parent_working_in_codex(base: Path) -> None:
    script = _fake_run_script(base, 1, 0)
    codex = base / f"{_LEAD}-sealed" / "codex"
    child = base / "fake" / "child"
    parent = base / "fake" / "parent"
    run = f"/bin/bash {script} key {_brief(base)}"
    shell = f"cd {codex}; echo $$ > {parent}; {run}; exit $?"
    try:
        done = subprocess.run(
            ["/bin/bash", "-c", shell],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
            stdin=subprocess.DEVNULL,
        )
        assert done.returncode == 0, done.stdout + done.stderr
        watch = (base / _LEAD / "runs-local" / "b2" / "watcher.log").read_text()
        killed = f"killed leftover processes with a working folder under {codex}"
        assert f"{killed}: {int(child.read_text())}\n" in watch
        assert parent.read_text().strip() not in watch.split(killed)[1]
    finally:
        if child.exists():
            with contextlib.suppress(ProcessLookupError):
                os.kill(int(child.read_text()), 9)


# (word the fake timeout hangs on, script exit, log text, refusal text)
HANG_CASES = [
    ("login", 5, "codex login status timed out before the run", None),
    ("--version", 2, None, "codex --version failed or timed out"),
]


@pytest.mark.parametrize(("hang", "code", "log", "refusal"), HANG_CASES)
def test_codex_run_times_out_its_checks(
    base: Path, hang: str, code: int, log: str | None, refusal: str | None
) -> None:
    script = _fake_run_script(base, 1, 0, hang)
    got, out = _run(script, "key", _brief(base))
    assert got == code, out
    budget = base / f"{_LEAD}-sealed" / "codex-budget.tsv"
    assert not budget.exists() or budget.read_text() == ""
    watch = base / _LEAD / "runs-local" / "b2" / "watcher.log"
    if log is not None:
        assert log in watch.read_text()
    if refusal is not None:
        assert refusal in out
        assert not watch.exists()


def _event(command: str) -> str:
    item = {"type": "command_execution", "command": command, "text": "QUESTION TEXT"}
    return json.dumps({"type": "item.completed", "item": item}) + "\n"


@pytest.mark.skipif(shutil.which("jq") is None, reason="no jq")
def test_readcheck(base: Path) -> None:
    script = _copy(base, "codex-readcheck.sh")
    sealed = base / f"{_LEAD}-sealed"
    view = base / f"{_LEAD}-wp" / "author-view"
    logs = sealed / "codex-logs"
    logs.mkdir()
    (logs / "author-1.jsonl").write_text(
        "# codex-cli 0.172.0, task author, model gpt-6-sol, effort high\n"
        + _event(f"cat {view}/docs/b2/business-spec.md")
    )
    assert _run(script, home=base) == (0, "CLEAN: 1 files checked\n")

    (logs / "author-2.jsonl").write_text(_event(f"cat {sealed}/question-author/q.md"))
    transcript = base / "checker.jsonl"
    use = {"type": "tool_use", "input": {"command": f"cat {sealed}/codex/q1.md"}}
    transcript.write_text(json.dumps({"message": {"content": [use]}}) + "\n")
    (sealed / "codex" / "run-1").mkdir()
    duck_log = sealed / "codex" / "run-1" / "duck-1.log"
    duck_log.write_text(f"{view}/q.sql\n{base}/other.sql\n")
    code, out = _run(script, str(transcript), home=base)
    assert code == 1
    assert f"{sealed}/question-author/q.md" in out
    assert "names question-author" in out
    assert f"{transcript}: {sealed}/codex/q1.md" in out
    assert f"duck-1.log: {base}/other.sql" in out
    assert f"{view}/q.sql" not in out
    assert "QUESTION TEXT" not in out
    assert out.endswith("FLAGGED: 4 reads in 4 files\n")
