"""Behavior of scripts/b2/launch.py, watcher.py and wait_b1.py."""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest

_B2 = Path(__file__).resolve().parents[2] / "scripts" / "b2"


def _load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(f"b2_{name}", _B2 / f"{name}.py")
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


launch = _load("launch")
watcher = _load("watcher")
wait_b1 = _load("wait_b1")
PINNED = "CLAUDE.md"
HIDDEN = "hidden-header-value"
FLAG_SETTINGS = {
    "apiKeyHelper": "/bin/helper",
    "env": {"BASE_URL": HIDDEN},
    "permissions": {"deny": ["Read(x)"]},
}
FLAG_KEYS = ["apiKeyHelper", "env", "env.BASE_URL", "permissions", "permissions.deny"]


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


def _ug(root: Path, body: str) -> None:
    """A fake ug next to the tree, so --version runs no real ug."""
    ug = root.parent / "ug"
    ug.write_text(f"#!/bin/sh\n{body}\n")
    ug.chmod(0o755)


@pytest.fixture
def tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway lead tree on b2 with one pinned file and an approved record."""
    root = tmp_path / "lead"
    (root / "docs" / "b2").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "b2")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-q", "--allow-empty", "--no-gpg-sign", "-m", "base")  # fmt: skip
    (root / PINNED).write_text("rules\n")
    digest = hashlib.sha256(b"rules\n").hexdigest()
    keys = "".join(f"- `{key}`\n" for key in FLAG_KEYS)
    (root / "docs/b2/approval.md").write_text(
        f"# Approval\n\n**Status:** APPROVED\n\n{launch.FLAG_HEAD}\n\n{keys}\n"
        f"## Pinned files\n\n```\n{digest}  {PINNED}\n```\n"
    )
    flag = tmp_path / "flag.json"
    flag.write_text(json.dumps(FLAG_SETTINGS))
    managed = tmp_path / "managed.json"
    managed.write_text(json.dumps(FLAG_SETTINGS))
    _ug(root, f"echo {launch.UG_VERSION}")
    state = root / "runs-local" / "b2"
    for name, value in {
        "UG": str(tmp_path / "ug"),
        "UCODE_SETTINGS": str(flag),
        "MANAGED_SETTINGS": str(managed),
        "ROOT": root,
        "WP": tmp_path / "wp",
        "STATE": state,
        "SESSION_FILE": state / "lead-session-id",
        "STAGE_STOP": state / "stage-stop",
        "APPROVAL": root / "docs/b2/approval.md",
        "BOARD": root / "docs/b2/board.md",
        "AUDIT": root / "docs/b2/audit-log.md",
        "BLOCKED": root / "docs/b2/blocked.md",
    }.items():
        monkeypatch.setattr(launch, name, value)
    return root


def test_setup_makes_the_folders_and_logs(
    tree: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert launch.main(["setup"]) == 0
    assert (
        capsys.readouterr().out == "setup ok: on b2, no .env, 1 pinned hashes match\n"
    )
    assert launch.WP.is_dir()
    assert launch.BOARD.read_text() == launch.BOARD_HEAD
    assert "1 pinned hashes match" in launch.AUDIT.read_text()


def _not_approved(root: Path) -> None:
    path = root / "docs/b2/approval.md"
    path.write_text(path.read_text().replace("APPROVED", "NOT APPROVED"))


def _unpinned_test(root: Path) -> None:
    (root / "tests" / "scripts").mkdir(parents=True)
    (root / "tests" / "scripts" / "test_b2_new.py").write_text("x = 1\n")


def _flag(root: Path, **extra: object) -> None:
    (root.parent / "flag.json").write_text(json.dumps({**FLAG_SETTINGS, **extra}))


def _managed(root: Path, **extra: object) -> None:
    (root.parent / "managed.json").write_text(json.dumps({**FLAG_SETTINGS, **extra}))


def _drop_flag_section(root: Path) -> None:
    path = root / "docs/b2/approval.md"
    path.write_text(path.read_text().replace(launch.FLAG_HEAD, "## Other"))


REFUSALS: list[tuple[Callable[[Path], object], str]] = [
    (lambda root: _flag(root, hooks={}), "the flag settings file holds hooks"),
    (
        lambda root: _flag(root, permissions={"deny": [], "allow": ["Bash(x)"]}),
        "holds permissions.allow",
    ),
    (
        lambda root: _flag(root, permissions={"deny": [], "defaultMode": "auto"}),
        "holds permissions.defaultMode",
    ),
    (
        lambda root: _flag(
            root, permissions={"deny": [], "additionalDirectories": ["/"]}
        ),
        "holds permissions.additionalDirectories",
    ),
    (lambda root: _flag(root, model="x"), "has key model, not listed"),
    (lambda root: _flag(root, env={}), "lacks key env.BASE_URL"),
    (lambda root: (root.parent / "flag.json").unlink(), "FileNotFoundError"),
    (lambda root: (root.parent / "flag.json").write_text("{"), "JSONDecodeError"),
    (lambda root: _managed(root, hooks={}), "the managed settings file holds hooks"),
    (lambda root: _managed(root, model="x"), "managed settings file has key model"),
    (
        lambda root: (root.parent / "managed.json").unlink(),
        "cannot read the managed settings file: FileNotFoundError",
    ),
    (
        lambda root: _flag(root, env={"BASE_URL": "rotated"}),
        "the flag settings file and the managed settings file differ, so ug would",
    ),
    (
        lambda root: (root.parent / "managed.json").write_text(
            json.dumps(FLAG_SETTINGS, indent=2)
        ),
        "run ug claude once in your own terminal",
    ),
    (lambda root: _ug(root, "echo 0.2.0"), "ug is '0.2.0', not 0.1.0+161.gf26daf3"),
    (lambda root: _ug(root, "exit 3"), "ug --version exited 3"),
    (
        lambda root: (root.parent / "ug").unlink(),
        "cannot run ug --version: FileNotFoundError",
    ),
    (_drop_flag_section, "has no ## Flag settings file section"),
    (_not_approved, "does not say **Status:** APPROVED"),
    (lambda root: (root / PINNED).write_text("changed\n"), "CLAUDE.md does not match"),
    (lambda root: (root / PINNED).unlink(), "CLAUDE.md does not match"),
    (lambda root: (root / ".env").write_text("A=1\n"), "the worktree has a .env"),
    (lambda root: _git(root, "switch", "-q", "-c", "main"), "is on main, not b2"),
    (_unpinned_test, "tests/scripts/test_b2_new.py is not pinned"),
]


@pytest.mark.parametrize(("change", "reason"), REFUSALS)
def test_setup_refuses(
    tree: Path,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Path], object],
    reason: str,
) -> None:
    change(tree)
    assert launch.main(["setup"]) == 1
    err = capsys.readouterr().err
    assert reason in err
    assert HIDDEN not in err
    assert not launch.WP.exists()


def test_setup_allows_a_new_deny_rule_and_a_changed_value(tree: Path) -> None:
    # ug mirrors the flag settings file into the managed file, so both change.
    changed = {"env": {"BASE_URL": "rotated"}, "permissions": {"deny": ["a", "b"]}}
    _flag(tree, **changed)
    _managed(tree, **changed)
    assert launch.main(["setup"]) == 0


def test_setup_refusal_never_prints_a_flag_value(
    tree: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _flag(tree, hooks={"PreToolUse": HIDDEN}, extra=HIDDEN)
    assert launch.main(["setup"]) == 1
    err = capsys.readouterr().err
    assert "holds hooks" in err
    assert "has key extra" in err
    assert HIDDEN not in err


def test_next_needs_the_stage_marker(
    tree: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert launch.main(["next"]) == 1
    assert "no stage stop marker" in capsys.readouterr().err


@pytest.mark.parametrize("marker", ["", "2", "O", "X2", "o2", "O2 L3", "O123"])
def test_next_refuses_a_bad_stage_marker(
    tree: Path, capsys: pytest.CaptureFixture[str], marker: str
) -> None:
    launch.STATE.mkdir(parents=True)
    launch.STAGE_STOP.write_text(marker + "\n")
    assert launch.main(["next"]) == 1
    assert "not a stage name such as O2" in capsys.readouterr().err
    assert launch.STAGE_STOP.exists()


def _record_runs(
    monkeypatch: pytest.MonkeyPatch, fail_lead: bool = False
) -> list[tuple[str, ...]]:
    """Record launch.run calls; a lead start sees whether the session file exists.
    ug --version still runs the fake ug and is not recorded."""
    calls: list[tuple[str, ...]] = []
    real: Callable[..., subprocess.CompletedProcess[str]] = launch.run

    def fake(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
        if args == (launch.UG, "--version"):
            return real(*args, check=check)
        calls.append((*args, f"session-file={launch.SESSION_FILE.exists()}"))
        if fail_lead and launch.UG in args:
            raise subprocess.CalledProcessError(1, args)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(launch, "run", fake)
    return calls


def test_next_sends_the_kickoff_with_the_stage_name(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launch.STATE.mkdir(parents=True)
    launch.STAGE_STOP.write_text("O2\n")
    launch.SESSION_FILE.write_text("sid-1\n")
    monkeypatch.setattr(launch, "lead_alive", lambda sid: sid == "sid-1")
    calls = _record_runs(monkeypatch)
    assert launch.main(["next"]) == 0
    sent = calls[0][calls[0].index("-l") + 1]
    assert sent == launch.NEXT_KICKOFF.format(stage="O2")
    assert "docs/b2/stages/stage-O2.md" in sent
    assert not launch.STAGE_STOP.exists()


@pytest.mark.parametrize("fail_lead", [True, False])
def test_start_writes_the_session_file_after_tmux(
    tree: Path, monkeypatch: pytest.MonkeyPatch, fail_lead: bool
) -> None:
    monkeypatch.setattr(launch, "check_tree", lambda: 1)
    monkeypatch.setattr(launch, "start_watcher", lambda: None)
    calls = _record_runs(monkeypatch, fail_lead)
    if fail_lead:
        with pytest.raises(subprocess.CalledProcessError):
            launch.start()
        assert not launch.SESSION_FILE.exists()
        return
    launch.start()
    (lead_call,) = [c for c in calls if launch.UG in c]
    assert lead_call[-1] == "session-file=False"
    sid = lead_call[lead_call.index("--session-id") + 1]
    assert launch.SESSION_FILE.read_text() == sid + "\n"


def test_bad_command_exits_2() -> None:
    assert launch.main(["launch-everything"]) == 2
    assert launch.main([]) == 2


def test_the_lead_runs_in_dont_ask_with_project_settings_only() -> None:
    cmd = launch.lead_command("--session-id", "abc", "go")
    start = cmd.index(launch.UG)
    head, claude = cmd[:start], cmd[start + 3 :]
    # ug parses its own options anywhere before --, so every claude flag is after.
    assert cmd[start : start + 3] == [launch.UG, "claude", "--"]
    assert not [word for word in head if word.startswith("--")]
    # ug passes the flag settings file; a second --settings would go inline.
    assert "--settings" not in cmd
    assert claude[claude.index("--permission-mode") + 1] == "dontAsk"
    assert claude[claude.index("--setting-sources") + 1] == "project,local"
    assert claude[claude.index("--model") + 1] == launch.persona_value("model")
    assert claude[claude.index("--effort") + 1] == launch.persona_value("effort")
    assert claude[claude.index("--add-dir") + 1] == str(launch.WP)
    assert "-eGIT_TERMINAL_PROMPT=0" in head
    assert cmd[-3:] == ["--session-id", "abc", "go"]


def test_resume_starts_the_lead_through_ug_with_the_nudge(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launch.STATE.mkdir(parents=True)
    launch.SESSION_FILE.write_text("sid-1\n")
    monkeypatch.setattr(launch, "lead_alive", lambda sid: False)
    calls = _record_runs(monkeypatch)
    assert launch.main(["resume"]) == 0
    (lead_call,) = [c for c in calls if launch.UG in c]
    assert lead_call[-4:-1] == ("--resume", "sid-1", launch.NUDGE)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (lambda root: _flag(root, hooks={}), "the flag settings file holds hooks"),
        (
            lambda root: _managed(root, permissions={"deny": [], "allow": ["x"]}),
            "the managed settings file holds permissions.allow",
        ),
        (lambda root: _ug(root, "echo 0.2.0"), "ug is '0.2.0'"),
        (lambda root: _managed(root, env={"BASE_URL": "old"}), "settings file differ"),
    ],
)
def test_resume_checks_ug_and_both_settings_files(
    tree: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    change: Callable[[Path], object],
    reason: str,
) -> None:
    launch.STATE.mkdir(parents=True)
    launch.SESSION_FILE.write_text("sid-1\n")
    monkeypatch.setattr(launch, "lead_alive", lambda sid: False)
    calls = _record_runs(monkeypatch)
    change(tree)
    assert launch.main(["resume"]) == 1
    assert reason in capsys.readouterr().err
    assert calls == []


@pytest.mark.parametrize(
    ("line", "alive"),
    [
        ("/Users/x/.local/bin/claude --settings /f --resume sid", True),
        ("claude --session-id sid -p go", True),
        (f"/usr/bin/python3 {launch.UG} claude -- --resume sid", True),
        (f"{launch.UG} claude -- --session-id sid", True),
        ("claude --resume other", False),
        (f"/usr/bin/python3 {launch.UG} claude -- --resume other", False),
        ("vim sid", False),
        ("/usr/bin/python3 /x/ug claude -- --resume sid", False),
    ],
)
def test_lead_alive_counts_claude_and_ug_before_its_exec(
    monkeypatch: pytest.MonkeyPatch, line: str, alive: bool
) -> None:
    def fake(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, f"/sbin/launchd\n{line}\n", "")

    monkeypatch.setattr(launch, "run", fake)
    assert launch.lead_alive("sid") is alive


def test_launch_watcher_codex_run_and_record_pin_one_ug() -> None:
    script = (_B2 / "codex-run.sh").read_text().splitlines()
    assert f"UG={launch.UG}" in script
    assert f"UG_VERSION={launch.UG_VERSION}" in script
    assert watcher.UG == launch.UG
    record = (_B2.parents[1] / "docs" / "b2" / "approval.md").read_text()
    assert f"| ug version | `{launch.UG_VERSION}` |" in record.splitlines()


def test_launch_and_watcher_share_the_nudge() -> None:
    assert launch.NUDGE == watcher.NUDGE
    assert launch.LEAD_TMUX == watcher.LEAD_TMUX


@pytest.fixture
def watched(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """Point the watcher at tmp files and record its notices and resumes."""
    calls: list[str] = []
    for name in ("LOG", "SESSION_FILE", "STAGE_STOP", "B1_DONE", "B1_CONSOLE"):
        monkeypatch.setattr(watcher, name, tmp_path / name.lower())
    monkeypatch.setattr(watcher, "SCRATCH", tmp_path / "scratch")
    monkeypatch.setattr(watcher, "CODEX_LOGS", tmp_path / "codex-logs")
    monkeypatch.setattr(watcher, "notice", lambda text: calls.append(f"notice {text}"))
    monkeypatch.setattr(watcher, "nudge", lambda: calls.append("nudge"))
    return calls


def test_stage_marker_logs_once_and_holds_the_lead(
    watched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    watcher.STAGE_STOP.write_text("2\n")
    watcher.SESSION_FILE.write_text("sid\n")
    monkeypatch.setattr(watcher, "processes", list)
    state = watcher.State()
    watcher.check_lead(state, 0.0)
    watcher.check_lead(state, 0.0)
    assert watched == ["notice stage 2 done"]
    assert state.resumes == []


# (lead process args, child process name, idle seconds, expected action)
LEAD_CASES = [
    (("node",), "zsh", 0.0, "resume"),
    (("claude", "--resume", "sid"), "caffeinate", 3600.0, "nudge"),
    (("claude", "--resume", "sid"), "zsh", 3600.0, None),
    (("claude", "--resume", "sid"), "caffeinate", 60.0, None),
    (("/x/claude", "--session-id", "other"), "caffeinate", 0.0, "resume"),
    (("python3", watcher.UG, "claude", "--", "--resume", "sid"), "zsh", 0.0, None),
    (("python3", watcher.UG, "claude", "--", "--resume", "sid2"), "zsh", 0.0, "resume"),
]


@pytest.mark.parametrize(("lead", "child", "idle", "action"), LEAD_CASES)
def test_lead_check(
    watched: list[str],
    monkeypatch: pytest.MonkeyPatch,
    lead: tuple[str, ...],
    child: str,
    idle: float,
    action: str | None,
) -> None:
    watcher.SESSION_FILE.write_text("sid\n")
    procs = [watcher.Proc(10, 1, lead), watcher.Proc(11, 10, (child,))]
    monkeypatch.setattr(watcher, "processes", lambda: procs)
    monkeypatch.setattr(watcher, "idle_for", lambda sid, now: idle)
    monkeypatch.setattr(watcher, "resume", lambda state, now: watched.append("resume"))
    watcher.check_lead(watcher.State(), 0.0)
    assert watched == ([action] if action else [])


def test_a_lead_stuck_in_ug_gets_one_stop_notice_and_no_resume(
    watched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    watcher.SESSION_FILE.write_text("sid\n")
    procs = [watcher.Proc(10, 1, ("python3", watcher.UG, "claude", "--", "sid"))]
    monkeypatch.setattr(watcher, "processes", lambda: procs)
    monkeypatch.setattr(watcher, "resume", lambda state, now: watched.append("resume"))
    state = watcher.State()
    watcher.check_lead(state, 0.0)
    assert watched == []
    assert "the lead is starting under ug, pid 10" in watcher.LOG.read_text()
    watcher.check_lead(state, 300.0)
    watcher.check_lead(state, 600.0)
    assert watched == ["notice stop: the lead's ug process 10 has not started claude"]


def test_resume_stops_for_good_after_three_an_hour(
    watched: list[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    runs: list[list[str]] = []

    def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        runs.append(cmd)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(watcher.subprocess, "run", fake_run)
    state = watcher.State()
    for minute in range(5):
        watcher.resume(state, minute * 60.0)
    assert len(runs) == 3
    assert runs[0][-1] == "resume"
    assert watched == [
        "notice stop: the lead died 3 times in an hour, so no more resumes"
    ]
    watcher.resume(state, 3700.0)
    watcher.resume(state, 90000.0)
    assert len(runs) == 3
    assert state.stopped


@pytest.mark.parametrize(
    ("end", "check_out", "done", "notices"),
    [
        ("exit 1", "", False, ["notice B1 stop: the console ends in 'exit 1'"]),
        ("exit 0", "ALL PASS\n", True, ["notice B1 done: phase check ALL PASS, "
                                        "wrote the B1 done marker"]),
        ("exit 0", "FAIL\n", False, ["notice B1 console ends in exit 0 but phase "
                                     "check exit 0"]),
        ("block 2 of 3", "", False, []),
    ],
)  # fmt: skip
def test_b1_check(
    watched: list[str],
    monkeypatch: pytest.MonkeyPatch,
    end: str,
    check_out: str,
    done: bool,
    notices: list[str],
) -> None:
    def fake_run(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 0, stdout=check_out)

    monkeypatch.setattr(watcher.subprocess, "run", fake_run)
    watcher.B1_CONSOLE.write_text(f"audited 60 runs\n{end}\n")
    state = watcher.State()
    watcher.check_b1(state)
    watcher.check_b1(state)
    assert watcher.B1_DONE.exists() is done
    assert watched == notices


@pytest.mark.skipif(shutil.which("lsof") is None, reason="no lsof")
def test_stall_only_for_an_old_log_a_process_holds_open(watched: list[str]) -> None:
    folder = watcher.SCRATCH / "runs"
    folder.mkdir(parents=True)
    held, closed, fresh = (folder / f"{n}.log" for n in ("held", "closed", "fresh"))
    for path in (held, closed, fresh):
        path.write_text("line\n")
    old = time.time() - 1200
    for path in (held, closed):
        os.utime(path, (old, old))
    state = watcher.State()
    with held.open(), fresh.open():
        watcher.check_stalls(state, time.time())
        watcher.check_stalls(state, time.time())
    assert watched == [f"notice stall: {held} has no new line for 20 minutes"]


@pytest.mark.parametrize(
    ("done", "console", "expected"),
    [
        (True, "exit 1\n", 0),
        (False, "audited\nexit 1\n", 1),
        (False, "audited\nexit 124\n", 1),
        (False, "audited\nexit 0\n", None),
        (False, "audited\nexit 10 runs left\n", None),
        (False, "block 1 running\n", None),
        (False, None, None),
    ],
)
def test_wait_b1_state(
    tmp_path: Path, done: bool, console: str | None, expected: int | None
) -> None:
    marker, log = tmp_path / "b1-done", tmp_path / "B1.console"
    if done:
        marker.write_text("x\n")
    if console is not None:
        log.write_text(console)
    assert wait_b1.b1_state(marker, log, None) == expected


def test_wait_b1_ignores_a_stop_it_saw_at_start(tmp_path: Path) -> None:
    marker, log = tmp_path / "b1-done", tmp_path / "B1.console"
    log.write_text("audited\nexit 1\n")
    start = wait_b1.console_end(log)
    assert wait_b1.b1_state(marker, log, start) is None
    log.write_text("audited\nexit 1\nresumed\n")
    assert wait_b1.b1_state(marker, log, start) is None
    log.write_text("audited\nexit 1\nresumed\nexit 3\n")
    assert wait_b1.b1_state(marker, log, start) == 1


def test_wait_b1_sees_the_same_stop_line_written_again(tmp_path: Path) -> None:
    marker, log = tmp_path / "b1-done", tmp_path / "B1.console"
    log.write_text("exit 1\n")
    os.utime(log, (1000.0, 1000.0))
    start = wait_b1.console_end(log)
    log.write_text("resumed\nexit 1\n")
    assert wait_b1.b1_state(marker, log, start) == 1


def test_git_env_turns_off_background_gc(tmp_path: Path) -> None:
    env = {**os.environ, **launch.GIT_ENV}
    _git(tmp_path, "init", "-q")
    done = subprocess.run(
        ["git", "config", "gc.auto"],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert done.stdout.strip() == "0"
