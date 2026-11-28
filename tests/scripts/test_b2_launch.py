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
# The ug path that used to start the lead and Codex.
UG = "/Users/ryanknight/.local/bin/ug"
# The launch's env prefix in a ps line.
_ENV = " ".join(launch.ENV_UNSET)
# The old kit's env prefix, as 7491cd3 started the lead, and such a lead's ps line.
_OLD_ENV = "/usr/bin/env -u VIRTUAL_ENV"
_OLD_LEAD = f"{_OLD_ENV} {launch.CLAUDE} --session-id sid --model opus"


@pytest.fixture(autouse=True)
def _no_real_live_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No test sees the real live env file. Each one gets an absent tmp path."""
    monkeypatch.setattr(launch, "LIVE_ENV_FILE", tmp_path / "b2-live.env")


# A clean managed settings file: no hooks, allow rules, defaultMode or
# additionalDirectories. Its values never reach the output.
MANAGED = {
    "companyAnnouncements": [HIDDEN],
    "env": {"BASE_URL": HIDDEN},
    "permissions": {"deny": ["Read(x)"]},
}


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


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
    (root / "docs/b2/approval.md").write_text(
        "# Approval\n\n**Status:** APPROVED\n\n"
        f"## Pinned files\n\n```\n{digest}  {PINNED}\n```\n"
    )
    state = root / "runs-local" / "b2"
    # No managed settings file by default, the same as a direct login.
    for name, value in {
        "MANAGED_SETTINGS": str(tmp_path / "managed.json"),
        # No live env file by default.
        "LIVE_ENV_FILE": tmp_path / "b2-live.env",
        "ROOT": root,
        "WP": tmp_path / "wp",
        "STATE": state,
        "SESSION_FILE": state / "lead-session-id",
        "STAGE_STOP": state / "stage-stop",
        "LAUNCH_LOG": state / "launch.log",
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


def _managed(root: Path, **extra: object) -> None:
    (root.parent / "managed.json").write_text(json.dumps({**MANAGED, **extra}))


REFUSALS: list[tuple[Callable[[Path], object], str]] = [
    (
        lambda root: (root.parent / "managed.json").write_text("[]"),
        "the managed settings file is not a JSON object",
    ),
    (
        lambda root: (root.parent / "managed.json").symlink_to(root.parent / "gone"),
        "the managed settings file is a link to nothing",
    ),
    (lambda root: _managed(root, hooks={}), "the managed settings file holds hooks"),
    (
        lambda root: _managed(root, permissions={"deny": [], "allow": ["Bash(x)"]}),
        "the managed settings file holds permissions.allow",
    ),
    (
        lambda root: _managed(root, permissions={"defaultMode": "auto"}),
        "holds permissions.defaultMode",
    ),
    (
        lambda root: _managed(root, permissions={"additionalDirectories": ["/"]}),
        "holds permissions.additionalDirectories",
    ),
    (lambda root: _managed(root, disableAllHooks=True), "holds disableAllHooks"),
    (lambda root: _managed(root, apiKeyHelper="x"), "holds apiKeyHelper"),
    (
        lambda root: _managed(root, env={"ANTHROPIC_BASE_URL": "x"}),
        "holds env.ANTHROPIC_BASE_URL",
    ),
    (
        lambda root: _managed(root, env={"CLAUDE_CODE_USE_GATEWAY": "1"}),
        "holds env.CLAUDE_CODE_USE_GATEWAY",
    ),
    (
        lambda root: (root.parent / "managed.json").write_text("{"),
        "cannot read the managed settings file: JSONDecodeError",
    ),
    (
        lambda root: (root.parent / "managed.json").mkdir(),
        "cannot read the managed settings file: IsADirectoryError",
    ),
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


@pytest.mark.parametrize(
    "extra",
    [{}, {"model": "x", "permissions": {"deny": ["a", "b"]}}],
)
def test_setup_allows_a_clean_managed_settings_file(
    tree: Path, extra: dict[str, object]
) -> None:
    _managed(tree, **extra)
    assert launch.main(["setup"]) == 0


def test_setup_refusal_never_prints_a_managed_value(
    tree: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _managed(tree, hooks={"PreToolUse": HIDDEN}, permissions={"allow": [HIDDEN]})
    assert launch.main(["setup"]) == 1
    err = capsys.readouterr().err
    assert "holds hooks" in err
    assert "holds permissions.allow" in err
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
    """Record launch.run calls; a lead start sees whether the session file exists."""
    calls: list[tuple[str, ...]] = []

    def fake(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
        calls.append((*args, f"session-file={launch.SESSION_FILE.exists()}"))
        if fail_lead and launch.CLAUDE in args:
            raise subprocess.CalledProcessError(1, args)
        out = "ok\n" if args[-1] == "--version" else ""
        return subprocess.CompletedProcess(args, 0, out, "")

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
    (lead_call,) = [c for c in calls if launch.TMUX in c and launch.CLAUDE in c]
    assert lead_call[-1] == "session-file=False"
    sid = lead_call[lead_call.index("--session-id") + 1]
    assert launch.SESSION_FILE.read_text() == sid + "\n"
    assert (launch.CLAUDE, "--version", "session-file=True") in calls
    assert launch.LAUNCH_LOG.read_text().endswith(" start: claude --version ok\n")


def test_bad_command_exits_2() -> None:
    assert launch.main(["launch-everything"]) == 2
    assert launch.main([]) == 2


def test_the_lead_runs_in_dont_ask_with_project_settings_only() -> None:
    cmd = launch.lead_command("--session-id", "abc", "go", live=False)
    start = cmd.index(launch.CLAUDE)
    head, claude = cmd[:start], cmd[start + 1 :]
    # claude starts directly, with VIRTUAL_ENV unset so no subagent's uv run
    # sees the lead's .venv, and with no ug in front of it.
    assert head[-5:] == ["/usr/bin/env", "-u", "VIRTUAL_ENV", "-u", "PHARMA_ENV_FILE"]
    assert Path(launch.CLAUDE).name == "claude"
    assert not [word for word in cmd if Path(word).name == "ug"]
    assert not [word for word in head if word.startswith("--")]
    assert "--settings" not in cmd
    assert claude[claude.index("--permission-mode") + 1] == "dontAsk"
    assert claude[claude.index("--setting-sources") + 1] == "project,local"
    assert claude[claude.index("--model") + 1] == launch.persona_value("model")
    assert claude[claude.index("--effort") + 1] == launch.persona_value("effort")
    assert claude[claude.index("--add-dir") + 1] == str(launch.WP)
    assert "-eGIT_TERMINAL_PROMPT=0" in head
    assert cmd[-3:] == ["--session-id", "abc", "go"]


def test_resume_starts_claude_with_the_nudge(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    launch.STATE.mkdir(parents=True)
    launch.SESSION_FILE.write_text("sid-1\n")
    monkeypatch.setattr(launch, "lead_alive", lambda sid: False)
    calls = _record_runs(monkeypatch)
    assert launch.main(["resume"]) == 0
    (lead_call,) = [c for c in calls if launch.TMUX in c and launch.CLAUDE in c]
    assert lead_call[-4:-1] == ("--resume", "sid-1", launch.NUDGE)
    assert launch.LAUNCH_LOG.read_text().endswith(" resume: claude --version ok\n")


def _launch_lead(command: str, monkeypatch: pytest.MonkeyPatch) -> tuple[str, ...]:
    """Run start or resume with tmux faked, and return the lead's tmux call."""
    launch.STATE.mkdir(parents=True)
    if command == "start":
        monkeypatch.setattr(launch, "check_tree", lambda: 1)
        monkeypatch.setattr(launch, "start_watcher", lambda: None)
    else:
        launch.SESSION_FILE.write_text("sid-1\n")
        monkeypatch.setattr(launch, "lead_alive", lambda sid: False)
    calls = _record_runs(monkeypatch)
    assert launch.main([command]) == 0
    (lead_call,) = [c for c in calls if launch.TMUX in c and launch.CLAUDE in c]
    return lead_call


def _lead_env_value(lead_call: tuple[str, ...]) -> str | None:
    """Run the lead call's env part, with printenv in place of claude, under an
    inherited PHARMA_ENV_FILE, and return the value claude would see."""
    words = list(lead_call)
    start, end = words.index(launch.ENV_UNSET[0]), words.index(launch.CLAUDE)
    env = {**os.environ, "PHARMA_ENV_FILE": "/inherited/other.env"}
    done = subprocess.run(
        [*words[start:end], "/usr/bin/printenv", "PHARMA_ENV_FILE"],
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return done.stdout.strip() if done.returncode == 0 else None


@pytest.mark.parametrize("command", ["start", "resume"])
def test_the_lead_gets_the_live_env_file_when_it_exists(
    tree: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    launch.LIVE_ENV_FILE.write_text("")
    lead_call = _launch_lead(command, monkeypatch)
    # env sets it right after the -u flags, in place of a tmux -e flag.
    at = lead_call.index(launch.ENV_UNSET[0]) + len(launch.ENV_UNSET)
    assert lead_call[at : at + 2] == (
        f"PHARMA_ENV_FILE={launch.LIVE_ENV_FILE}",
        launch.CLAUDE,
    )
    assert not [word for word in lead_call if word.startswith("-ePHARMA_ENV_FILE")]
    assert _lead_env_value(lead_call) == str(launch.LIVE_ENV_FILE)
    assert "live env file" not in launch.LAUNCH_LOG.read_text()


@pytest.mark.parametrize("command", ["start", "resume"])
def test_the_lead_starts_without_an_absent_live_env_file(
    tree: Path, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    lead_call = _launch_lead(command, monkeypatch)
    assert not [word for word in lead_call if "PHARMA_ENV_FILE=" in word]
    # An inherited PHARMA_ENV_FILE never reaches the lead.
    assert _lead_env_value(lead_call) is None
    absent = f" {command}: live env file absent: {launch.LIVE_ENV_FILE}\n"
    assert absent in launch.LAUNCH_LOG.read_text()


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (
            lambda root: _managed(root, hooks={}),
            "the managed settings file holds hooks",
        ),
        (
            lambda root: _managed(root, permissions={"deny": [], "allow": ["x"]}),
            "the managed settings file holds permissions.allow",
        ),
    ],
)
def test_resume_checks_the_managed_settings_file(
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
        ("claude --resume other", False),
        ("vim sid", False),
        # The moment before env runs claude counts, but only for the launch's
        # own env prefix, with or without the live env file assignment, and
        # for the old kit's prefix.
        (f"{_ENV} {launch.CLAUDE} --session-id sid", True),
        (f"{_ENV} PHARMA_ENV_FILE={{live}} {launch.CLAUDE} --resume sid", True),
        (f"{_ENV} PHARMA_ENV_FILE={{live}} vim sid", False),
        (f"{_ENV} PHARMA_ENV_FILE=/other.env {launch.CLAUDE} --resume sid", False),
        (f"{_ENV} vim sid", False),
        (_OLD_LEAD, True),
        (f"{_OLD_ENV} {launch.CLAUDE} --resume other", False),
        (f"{_OLD_ENV} vim sid", False),
        (f"{_OLD_ENV} PHARMA_ENV_FILE={{live}} {launch.CLAUDE} --resume sid", False),
        (f"/usr/bin/env {launch.CLAUDE} --session-id sid", False),
        # ug no longer starts the lead, so a ug process is not a lead.
        (f"/usr/bin/python3 {UG} claude -- --resume sid", False),
        (f"{UG} claude -- --session-id sid", False),
    ],
)
def test_lead_alive_counts_only_claude(
    monkeypatch: pytest.MonkeyPatch, line: str, alive: bool
) -> None:
    ps_line = line.replace("{live}", str(launch.LIVE_ENV_FILE))

    def fake(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(args, 0, f"/sbin/launchd\n{ps_line}\n", "")

    monkeypatch.setattr(launch, "run", fake)
    assert launch.lead_alive("sid") is alive


def _old_lead_runs(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> list[tuple[str, ...]]:
    """Fake launch.run so ps shows an old-kit lead for session sid, and record
    every call. The session file names sid."""
    launch.STATE.mkdir(parents=True)
    launch.SESSION_FILE.write_text("sid\n")
    monkeypatch.setattr(launch, "TRANSCRIPTS", tree.parent / "transcripts")
    calls: list[tuple[str, ...]] = []

    def fake(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        out = f"/sbin/launchd\n{_OLD_LEAD}\n" if args[0] == "ps" else ""
        return subprocess.CompletedProcess(args, 0, out, "")

    monkeypatch.setattr(launch, "run", fake)
    return calls


def test_start_sees_an_old_kit_lead_and_launches_nothing(
    tree: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = _old_lead_runs(tree, monkeypatch)
    monkeypatch.setattr(launch, "check_tree", lambda: 1)
    monkeypatch.setattr(launch, "start_watcher", lambda: None)
    assert launch.main(["start"]) == 0
    out = capsys.readouterr().out
    assert out == "lead: started before and running; use resume or status\n"
    assert [call[0] for call in calls] == ["ps"]


def test_status_reports_an_old_kit_lead_alive(
    tree: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _old_lead_runs(tree, monkeypatch)
    assert launch.main(["status"]) == 0
    assert capsys.readouterr().out.startswith("lead: alive sid\n")


def test_resume_refuses_while_an_old_kit_lead_runs(
    tree: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    calls = _old_lead_runs(tree, monkeypatch)
    assert launch.main(["resume"]) == 1
    assert "a lead process already holds the session id" in capsys.readouterr().err
    assert [call[0] for call in calls] == ["ps"]


def test_next_sends_the_kickoff_to_an_old_kit_lead(
    tree: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = _old_lead_runs(tree, monkeypatch)
    launch.STAGE_STOP.write_text("O2\n")
    assert launch.main(["next"]) == 0
    assert [call[:2] for call in calls] == [
        ("ps", "-axo"),
        (launch.TMUX, "send-keys"),
        (launch.TMUX, "send-keys"),
    ]
    assert not [call for call in calls if launch.CLAUDE in call]


def test_codex_run_and_the_record_pin_one_codex_version() -> None:
    script = (_B2 / "codex-run.sh").read_text().splitlines()
    (version,) = [
        ln.split("=", 1)[1].strip('"')
        for ln in script
        if ln.startswith("CODEX_VERSION=")
    ]
    assert version == "codex-cli 0.172.0"
    record = (_B2.parents[1] / "docs" / "b2" / "approval.md").read_text()
    assert f"| Codex version | `{version}` |" in record.splitlines()
    assert not [ln for ln in record.splitlines() if ln.startswith("| ug version |")]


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
    # ug no longer starts the lead, so a ug process holding the id is no lead.
    (("python3", UG, "claude", "--", "sid"), "zsh", 0.0, "resume"),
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
