"""Behavior of scripts/b2/launch.py, watcher.py and wait_b1.py."""

import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from types import ModuleType

import pytest
import yaml

_B2 = Path(__file__).resolve().parents[2] / "scripts" / "b2"
CONFIG = Path("eval") / "config" / "batches" / "b3.yaml"


def _load(name: str, folder: Path = _B2, prefix: str = "b2") -> ModuleType:
    path = folder / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"{prefix}_{name}", path)
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


batch_config = _load("batch_config")
launch = _load("launch")
watcher = _load("watcher")
wait_b1 = _load("wait_b1")
# Read before the autouse fixture swaps it for a tmp path.
_LIVE_ENV_FILE = launch.LIVE_ENV_FILE
PINNED = "CLAUDE.md"
# The ug path that used to start the lead and Codex.
UG = "/Users/ryanknight/.local/bin/ug"
# The launch's env prefix in a ps line.
_ENV = " ".join(launch.ENV_UNSET)


@pytest.fixture(autouse=True)
def _no_real_live_env_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No test sees the real live env file. Each one gets an absent tmp path."""
    monkeypatch.setattr(launch, "LIVE_ENV_FILE", tmp_path / "b3-live.env")


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)


@pytest.fixture
def tree(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A throwaway lead tree on b3 with one pinned file and an approved record."""
    root = tmp_path / "lead"
    (root / "docs" / "b3").mkdir(parents=True)
    _git(root, "init", "-q", "-b", "b3")
    _git(root, "-c", "user.name=t", "-c", "user.email=t@example.com",
         "commit", "-q", "--allow-empty", "--no-gpg-sign", "-m", "base")  # fmt: skip
    (root / PINNED).write_text("rules\n")
    digest = hashlib.sha256(b"rules\n").hexdigest()
    (root / "docs/b3/approval.md").write_text(
        "# Approval\n\n**Status:** APPROVED\n\n"
        f"## Pinned files\n\n```\n{digest}  {PINNED}\n```\n"
    )
    state = root / "runs-local" / "b3"
    for name, value in {
        # No live env file by default.
        "LIVE_ENV_FILE": tmp_path / "b3-live.env",
        "ROOT": root,
        "WP": tmp_path / "wp",
        "STATE": state,
        "SESSION_FILE": state / "lead-session-id",
        "STAGE_STOP": state / "stage-stop",
        "LAUNCH_LOG": state / "launch.log",
        "APPROVAL": root / "docs/b3/approval.md",
        "BOARD": root / "docs/b3/board.md",
        "AUDIT": root / "docs/b3/audit-log.md",
        "BLOCKED": root / "docs/b3/blocked.md",
    }.items():
        monkeypatch.setattr(launch, name, value)
    return root


def test_setup_makes_the_folders_and_logs(
    tree: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert launch.main(["setup"]) == 0
    assert (
        capsys.readouterr().out == "setup ok: on b3, no .env, 1 pinned hashes match\n"
    )
    assert launch.WP.is_dir()
    assert launch.BOARD.read_text() == launch.BOARD_HEAD
    assert "1 pinned hashes match" in launch.AUDIT.read_text()


def _not_approved(root: Path) -> None:
    path = root / "docs/b3/approval.md"
    path.write_text(path.read_text().replace("APPROVED", "NOT APPROVED"))


REFUSALS: list[tuple[Callable[[Path], object], str]] = [
    (_not_approved, "does not say **Status:** APPROVED"),
    (lambda root: (root / PINNED).write_text("changed\n"), "CLAUDE.md does not match"),
    (lambda root: (root / PINNED).unlink(), "CLAUDE.md does not match"),
    (lambda root: (root / ".env").write_text("A=1\n"), "the worktree has a .env"),
    (lambda root: _git(root, "switch", "-q", "-c", "main"), "is on main, not b3"),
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
    assert not launch.WP.exists()


def test_setup_allows_an_unpinned_test_file(tree: Path) -> None:
    # Only the kit and guard files are pinned, so a new test file needs no line.
    (tree / "tests" / "scripts").mkdir(parents=True)
    (tree / "tests" / "scripts" / "test_b2_new.py").write_text("x = 1\n")
    assert launch.main(["setup"]) == 0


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
    assert "docs/b3/stages/stage-O2.md" in sent
    assert not launch.STAGE_STOP.exists()


@pytest.mark.parametrize(
    ("fail_lead", "found_on", "code"),
    [
        pytest.param(True, 1, 1, id="tmux fails"),
        pytest.param(False, None, 1, id="no lead process"),
        pytest.param(False, 1, 0, id="lead process found"),
        pytest.param(False, 3, 0, id="lead process found on a later check"),
    ],
)
def test_next_keeps_the_marker_until_the_resume_succeeds(
    tree: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fail_lead: bool,
    found_on: int | None,
    code: int,
) -> None:
    # The watcher resumes no lead while the marker exists, so a kept marker
    # lets the operator run next again with the same stage kickoff.
    launch.STATE.mkdir(parents=True)
    launch.STAGE_STOP.write_text("O2\n")
    launch.SESSION_FILE.write_text("sid-1\n")
    calls = _record_runs(monkeypatch, fail_lead=fail_lead)
    checks: list[str] = []
    sleeps: list[float] = []
    monkeypatch.setattr(launch.time, "sleep", sleeps.append)

    def alive(sid: str) -> bool:
        # No lead process until tmux was asked to start claude. After that it
        # shows up on check number found_on, as when env and claude start late.
        if not any(launch.TMUX in c and launch.CLAUDE in c for c in calls):
            return False
        checks.append(sid)
        return found_on is not None and len(checks) >= found_on

    monkeypatch.setattr(launch, "lead_alive", alive)
    assert launch.main(["next"]) == code
    err = capsys.readouterr().err
    if code:
        assert err.startswith("next refused: "), err
        assert launch.STAGE_STOP.read_text() == "O2\n"
    else:
        assert not launch.STAGE_STOP.exists()
        # It stops checking as soon as it finds the lead.
        assert found_on is not None
        assert (len(checks), len(sleeps)) == (found_on, found_on - 1)
    if found_on is None:
        assert err == (
            f"next refused: no lead process holds the session id "
            f"{launch.LEAD_WAIT_S}s after the kickoff; if the lead is up, "
            "delete the marker and do not rerun next\n"
        )
        assert (len(checks), len(sleeps)) == (
            launch.LEAD_WAIT_S + 1,
            launch.LEAD_WAIT_S,
        )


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
    ("line", "alive"),
    [
        ("/Users/x/.local/bin/claude --settings /f --resume sid", True),
        ("claude --session-id sid -p go", True),
        ("claude --resume other", False),
        ("vim sid", False),
        # The moment before env runs claude counts, but only for the launch's
        # own env prefix, with or without the live env file assignment.
        (f"{_ENV} {launch.CLAUDE} --session-id sid", True),
        (f"{_ENV} PHARMA_ENV_FILE={{live}} {launch.CLAUDE} --resume sid", True),
        (f"{_ENV} PHARMA_ENV_FILE={{live}} vim sid", False),
        (f"{_ENV} PHARMA_ENV_FILE=/other.env {launch.CLAUDE} --resume sid", False),
        (f"{_ENV} vim sid", False),
        (f"/usr/bin/env -u VIRTUAL_ENV {launch.CLAUDE} --session-id sid", False),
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


def test_the_record_pins_no_codex_or_ug_version() -> None:
    record = (_B2.parents[1] / "docs" / "b2" / "approval.md").read_text()
    rows = ("| Codex version |", "| ug version |")
    assert not [ln for ln in record.splitlines() if ln.startswith(rows)]
    assert "CODEX_VERSION=" not in (_B2 / "codex-run.sh").read_text()


def test_launch_and_watcher_share_the_nudge() -> None:
    assert launch.NUDGE == watcher.NUDGE
    assert launch.LEAD_TMUX == watcher.LEAD_TMUX


def test_status_counts_board_rows_without_the_table_header(
    tree: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(launch, "has_session", lambda _: False)
    launch.BOARD.write_text(launch.BOARD_HEAD)
    launch.BLOCKED.write_text("# B3 blocked\n\n## Open\n\n- one block\n")
    launch.status()
    out = capsys.readouterr().out
    assert "board: 0 entries\n" in out
    assert "blocked: 1 entries\n  - one block\n" in out
    row = "| op/b3-x | t | b | p | open | abc | 1 |"
    launch.BOARD.write_text(f"{launch.BOARD_HEAD}{row}\n")
    launch.status()
    assert out.replace("board: 0 entries\n", f"board: 1 entries\n  {row}\n") == (
        capsys.readouterr().out
    )


def test_the_watcher_notice_has_a_b3_title(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(watcher.subprocess, "run", lambda cmd, **_: calls.append(cmd))
    watcher.notice("lead stopped")
    assert calls == [
        ["osascript", "-e", 'display notification "lead stopped" with title "B3"']
    ]


def test_launch_watcher_and_wait_b1_point_at_b3() -> None:
    scratch = Path.home() / "projects" / "neo4j-field" / "semantic-pharma-b3-scratch"
    assert (launch.BRANCH, launch.LEAD_TMUX, launch.WATCHER_TMUX) == (
        "b3",
        "b3-lead",
        "b3-watcher",
    )
    assert launch.STATE == launch.ROOT / "runs-local" / "b3"
    assert watcher.STATE == watcher.ROOT / "runs-local" / "b3"
    assert watcher.LEAD_TMUX == "b3-lead"
    for path in (launch.APPROVAL, launch.BOARD, launch.AUDIT, launch.BLOCKED):
        assert path.parent == launch.ROOT / "docs" / "b3"
    # B3 has no live env, and the launch never names B2's file.
    # launch.py pins the operator laptop's absolute path, and a CI home differs.
    tail = ("projects", "neo4j-field", "semantic-pharma-b3-scratch", "b3-live.env")
    assert _LIVE_ENV_FILE.is_absolute()
    assert _LIVE_ENV_FILE.parts[-4:] == tail
    assert scratch / "b1-done" == wait_b1.B1_DONE
    assert scratch / "wait_b1.log" == wait_b1.LOG
    assert launch.KICKOFF.startswith("You are the B3 lead.")
    heads = [launch.NEXT_KICKOFF, launch.NUDGE, launch.BOARD_HEAD, launch.AUDIT_HEAD]
    for text in [*heads, launch.__doc__ or "", watcher.__doc__ or ""]:
        assert "b2" not in text.lower().replace("scripts/b2/", ""), text


def _batch(tmp_path: Path, **changes: str) -> Path:
    """A tmp tree with copies of the scripts and a b9 config at their fixed path.
    It also holds another persona and approval file for a config to point at.
    """
    root = tmp_path / "tree"
    for rel in ("lead.md", "docs/approval.md", "docs/plan.md"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text("x\n")
    (root / "scripts" / "b2").mkdir(parents=True)
    for name in ("launch.py", "watcher.py", "batch_config.py"):
        shutil.copy(_B2 / name, root / "scripts" / "b2" / name)
    data = {
        "name": "b9",
        "tree": str(root),
        "worktrees": str(tmp_path / "b9-wp"),
        "scratch": str(tmp_path / "b9-scratch"),
        "sealed": str(tmp_path / "b9-sealed"),
        "lead_tmux": "b9-lead",
        "watcher_tmux": "b9-watcher",
        "state": "runs-local/b9",
        "records": "docs/b9",
        "plan": "docs/plan.md",
        "modules": ["pharma_eval.bench"],
    } | changes
    (root / CONFIG).parent.mkdir(parents=True)
    (root / CONFIG).write_text(yaml.safe_dump(data))
    return root


def _load_copy(name: str, root: Path, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """The copied script in root, loaded like the real one."""
    monkeypatch.setattr(sys, "path", [*sys.path])
    return _load(name, root / "scripts" / "b2", "b9")


def test_the_launcher_takes_its_values_from_the_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _batch(tmp_path)
    copy = _load_copy("launch", root, monkeypatch)
    cfg = batch_config.load(root / CONFIG)
    records = copy.ROOT / cfg.records
    got = (
        copy.LEAD_TMUX,
        copy.WATCHER_TMUX,
        copy.WP,
        copy.STATE,
        copy.BOARD,
        copy.AUDIT,
        copy.BLOCKED,
    )
    assert got == (
        cfg.lead_tmux, cfg.watcher_tmux, cfg.worktrees, copy.ROOT / cfg.state,
        records / "board.md", records / "audit-log.md", records / "blocked.md",
    )  # fmt: skip
    # The pin check's inputs are constants, whatever the config holds.
    assert (copy.BRANCH, copy.PERSONA, copy.APPROVAL) == (
        "b3",
        copy.ROOT / ".claude" / "personas" / "lead.md",
        copy.ROOT / "docs" / "b3" / "approval.md",
    )


def test_the_watcher_takes_its_values_from_the_config(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = _batch(tmp_path)
    copy = _load_copy("watcher", root, monkeypatch)
    cfg = batch_config.load(root / CONFIG)
    got = (copy.SCRATCH, copy.CODEX_LOGS, copy.STATE, copy.LEAD_TMUX)
    assert got == (
        cfg.scratch,
        cfg.sealed / "codex-logs",
        copy.ROOT / cfg.state,
        cfg.lead_tmux,
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("watcher_tmux", "b9-lead"),
        # A config may not move the pin check to another record, branch or
        # persona; each is a constant, so naming it refuses.
        ("approval", "docs/approval.md"),
        ("branch", "b9"),
        ("persona", "lead.md"),
    ],
)
@pytest.mark.parametrize(
    "command",
    [("launch.py", "setup"), ("launch.py", "start"), ("watcher.py",)],
    ids=["launch setup", "launch start", "watcher start"],
)
def test_a_bad_config_refuses_to_start(
    tmp_path: Path, command: tuple[str, ...], field: str, value: str
) -> None:
    root = _batch(tmp_path, **{field: value})
    script, *args = command
    done = subprocess.run(
        [sys.executable, str(root / "scripts" / "b2" / script), *args],
        cwd=root,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode != 0
    assert len(done.stderr.splitlines()) == 1, done.stderr
    assert f"{field}: " in done.stderr, done.stderr
    # Nothing ran: no watcher or lead start line, and no state folder.
    assert done.stdout == ""
    assert not (root / "runs-local").exists()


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
