"""Start and look after the B2 lead. Adapted from the kit's .claude/team.py.

    uv run python scripts/b2/launch.py setup    check the worktree, make the folders
    uv run python scripts/b2/launch.py start    start the watcher, then the lead
    uv run python scripts/b2/launch.py status   lead, watcher, blocks and board
    uv run python scripts/b2/launch.py attach   open the lead's tmux session here
    uv run python scripts/b2/launch.py resume   resume the lead with the nudge
    uv run python scripts/b2/launch.py next     start the next stage
    uv run python scripts/b2/launch.py stop     stop the lead and the watcher

It never prompts, and every command is safe to repeat. setup and start check
that the worktree is on b2, has no .env, and matches every pinned hash in the
approval record, and that the record is approved. The lead starts through
`ug claude`, which passes the flag settings file to claude and mirrors it into
the OS-managed settings file. So setup, start and every lead resume check that
ug is the pinned version and that both files hold only the key paths the
record lists, and no allow rule, hook, defaultMode or additionalDirectories.
The lead and the watcher run in detached tmux sessions. The lead runs in the
dontAsk mode with only the project and local settings, a fixed session id and
the launch git env, so no git command can prompt. resume and next refuse while
a lead process holds that session id, so two leads never share one
conversation. next needs the stage stop marker the lead writes at the end of a
stage, which holds a stage name such as O2 or L5. Exit 0 is done, 1 is a
refusal, 2 is a bad command.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WP = ROOT.parent / f"{ROOT.name}-wp"
STATE = ROOT / "runs-local" / "b2"
SESSION_FILE = STATE / "lead-session-id"
STAGE_STOP = STATE / "stage-stop"
PERSONA = ROOT / ".claude" / "personas" / "lead.md"
APPROVAL = ROOT / "docs" / "b2" / "approval.md"
BOARD = ROOT / "docs" / "b2" / "board.md"
AUDIT = ROOT / "docs" / "b2" / "audit-log.md"
BLOCKED = ROOT / "docs" / "b2" / "blocked.md"
WATCHER = ROOT / "scripts" / "b2" / "watcher.py"
TRANSCRIPTS = Path.home() / ".claude" / "projects"
# The same ug and pinned version as codex-run.sh; a test keeps them equal.
UG = "/Users/ryanknight/.local/bin/ug"
UG_VERSION = "0.1.0+161.gf26daf3"
# ug passes the flag settings file to claude as --settings, and on a terminal
# launch it mirrors the file into the OS-managed file, which every session loads.
UCODE_SETTINGS = str(Path.home() / ".claude" / "ucode-settings.json")
MANAGED_SETTINGS = "/Library/Application Support/ClaudeCode/managed-settings.json"
TMUX = "/opt/homebrew/bin/tmux"
STAGE_NAME = re.compile(r"[OL][1-9][0-9]?")
LEAD_TMUX = "b2-lead"
WATCHER_TMUX = "b2-watcher"
BRANCH = "b2"
APPROVED = "**Status:** APPROVED"
HASH_LINE = re.compile(r"^([0-9a-f]{64})  (\S+)$", re.MULTILINE)
# The approval record's list of the key paths of both settings files.
FLAG_HEAD = "## Flag settings file"
FLAG_KEY = re.compile(r"^- `([^`]+)`$")
# Key paths neither settings file may hold, or anything under them.
FLAG_FORBIDDEN = (
    "hooks",
    "permissions.allow",
    "permissions.defaultMode",
    "permissions.additionalDirectories",
)
# Files that must each have a pin line, so a new guard or kit test is pinned too.
MUST_PIN = ("tests/scripts/test_b2_*.py",)
GIT_ENV = {
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_SSH_COMMAND": "ssh -o BatchMode=yes",
    "GIT_EDITOR": "true",
    "PAGER": "cat",
    "GIT_CONFIG_COUNT": "3",
    "GIT_CONFIG_KEY_0": "commit.gpgsign",
    "GIT_CONFIG_VALUE_0": "false",
    "GIT_CONFIG_KEY_1": "tag.gpgsign",
    "GIT_CONFIG_VALUE_1": "false",
    # The worktrees share the main checkout's .git, where B1 runs, so no git
    # call may start a background gc there.
    "GIT_CONFIG_KEY_2": "gc.auto",
    "GIT_CONFIG_VALUE_2": "0",
}
KICKOFF = (
    "You are the B2 lead. Read CLAUDE.md and docs/plans/fix-benchmarking-plan.md, "
    "then start Phase 2."
)
NEXT_KICKOFF = (
    "Stage {stage} is done and the operator started the next stage. Read "
    "docs/b2/board.md, docs/b2/audit-log.md, docs/b2/blocked.md and "
    "docs/b2/stages/stage-{stage}.md first, then go on with the plan."
)
# The same text as watcher.py's NUDGE; a test keeps the two equal.
NUDGE = (
    "Watcher nudge: you look idle. Read docs/b2/board.md, docs/b2/audit-log.md "
    "and docs/b2/blocked.md, then go on with the plan."
)
BOARD_HEAD = (
    "# B2 board\n\n"
    "| Branch | Track | Brief | Owned paths | State | Tip | Round |\n"
    "|---|---|---|---|---|---|---|\n"
)
AUDIT_HEAD = "# B2 audit log\n\n"


class RefusedError(Exception):
    """A check failed. The message says which."""


def run(*args: str, check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=check,
    )


def stamp() -> str:
    return dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def hash_failures() -> list[str]:
    text = APPROVAL.read_text(encoding="utf-8")
    pins = HASH_LINE.findall(text)
    if not pins:
        return ["the approval record lists no hashes"]
    failures = [
        f"{path} does not match its pinned hash"
        for digest, path in pins
        if not (ROOT / path).is_file()
        or hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest
    ]
    pinned = {path for _, path in pins}
    found = sorted(
        p.relative_to(ROOT).as_posix()
        for pattern in MUST_PIN
        for p in ROOT.glob(pattern)
    )
    return failures + [f"{path} is not pinned" for path in found if path not in pinned]


def key_paths(value: object, prefix: str = "") -> list[str]:
    """Dotted paths of every object key. A list is a leaf, so a new deny rule
    changes no path."""
    if not isinstance(value, dict):
        return []
    paths: list[str] = []
    for key, child in value.items():
        path = f"{prefix}{key}"
        paths += [path, *key_paths(child, f"{path}.")]
    return paths


def approved_flag_keys(text: str) -> list[str]:
    lines = text.splitlines()
    if FLAG_HEAD not in lines:
        raise RefusedError(f"the approval record has no {FLAG_HEAD} section")
    keys: list[str] = []
    for line in lines[lines.index(FLAG_HEAD) + 1 :]:
        if line.startswith("## "):
            break
        if found := FLAG_KEY.match(line):
            keys.append(found.group(1))
    if not keys:
        raise RefusedError(f"the approval record's {FLAG_HEAD} section lists no keys")
    return sorted(keys)


def file_key_failures(label: str, path: str, approved: list[str]) -> list[str]:
    """Compare one settings file's key paths, never its values, with the list."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise RefusedError(f"cannot read {label}: {type(err).__name__}") from err
    found = sorted(key_paths(data))
    failures = [
        f"{label} holds {key}"
        for key in found
        if any(key == bad or key.startswith(f"{bad}.") for bad in FLAG_FORBIDDEN)
    ]
    failures += [
        f"{label} has key {key}, not listed in the approval record"
        for key in found
        if key not in approved
    ]
    failures += [
        f"{label} lacks key {key}, which the approval record lists"
        for key in approved
        if key not in found
    ]
    return failures


def flag_failures(approval_text: str) -> list[str]:
    """Check the flag settings file ug passes and the managed file it mirrors."""
    approved = approved_flag_keys(approval_text)
    files = {
        "the flag settings file": UCODE_SETTINGS,
        "the managed settings file": MANAGED_SETTINGS,
    }
    return [
        failure
        for label, path in files.items()
        for failure in file_key_failures(label, path, approved)
    ]


def ug_failures() -> list[str]:
    """The lead starts through ug, so ug must be the version the record pins."""
    try:
        done = run(UG, "--version")
    except (OSError, subprocess.TimeoutExpired) as err:
        raise RefusedError(f"cannot run ug --version: {type(err).__name__}") from err
    version = done.stdout.strip()
    if done.returncode != 0:
        return [f"ug --version exited {done.returncode}"]
    if version != UG_VERSION:
        return [f"ug is {version[:40]!r}, not {UG_VERSION}"]
    return []


def sync_failures() -> list[str]:
    """ug asks for a sudo password in the lead's pane when the managed file's
    text differs from the flag settings file, so the lead would stall there."""
    try:
        same = Path(UCODE_SETTINGS).read_bytes() == Path(MANAGED_SETTINGS).read_bytes()
    except OSError as err:
        reason = type(err).__name__
        raise RefusedError(f"cannot compare the settings files: {reason}") from err
    if same:
        return []
    return [
        "the flag settings file and the managed settings file differ, so ug would "
        "ask for sudo in the lead's pane; run ug claude once in your own terminal "
        "to sync them, then exit it"
    ]


def launch_failures() -> list[str]:
    """The checks every lead launch runs: the ug version, both settings files'
    key paths, and that the two files match."""
    approval = APPROVAL.read_text(encoding="utf-8")
    return ug_failures() + flag_failures(approval) + sync_failures()


def check_tree() -> int:
    """Raise RefusedError unless the worktree may start the lead. Return the pins."""
    branch = run("git", "rev-parse", "--abbrev-ref", "HEAD", check=True).stdout.strip()
    if branch != BRANCH:
        raise RefusedError(f"the worktree is on {branch}, not {BRANCH}")
    if (ROOT / ".env").exists():
        raise RefusedError("the worktree has a .env")
    if APPROVED not in APPROVAL.read_text(encoding="utf-8").splitlines():
        raise RefusedError(f"the approval record does not say {APPROVED}")
    failures = hash_failures() + launch_failures()
    if failures:
        raise RefusedError("; ".join(failures))
    return len(HASH_LINE.findall(APPROVAL.read_text(encoding="utf-8")))


def setup() -> None:
    pins = check_tree()
    WP.mkdir(parents=True, exist_ok=True)
    STATE.mkdir(parents=True, exist_ok=True)
    if not BOARD.exists():
        BOARD.write_text(BOARD_HEAD, encoding="utf-8")
    if not AUDIT.exists():
        line = f"- {stamp()} setup: on {BRANCH}, no .env, {pins} pinned hashes match.\n"
        AUDIT.write_text(AUDIT_HEAD + line, encoding="utf-8")
    print(f"setup ok: on {BRANCH}, no .env, {pins} pinned hashes match")


def persona_value(key: str) -> str:
    found = re.search(rf"^{key}:\s*(\S+)", PERSONA.read_text(encoding="utf-8"), re.M)
    if not found:
        raise RefusedError(f"the lead persona has no {key}: line")
    return found.group(1)


def lead_command(*tail: str) -> list[str]:
    """ug checks auth, then execs claude with --settings for the flag settings
    file. Every claude flag goes after --, so ug parses none, such as --model."""
    env = [f"-e{key}={value}" for key, value in GIT_ENV.items()]
    return [
        TMUX, "new-session", "-d", "-s", LEAD_TMUX, "-c", str(ROOT), *env,
        UG, "claude", "--",
        "--setting-sources", "project,local",
        "--append-system-prompt-file", str(PERSONA),
        "--model", persona_value("model"),
        "--effort", persona_value("effort"),
        "--permission-mode", "dontAsk",
        "--add-dir", str(WP),
        *tail,
    ]  # fmt: skip


def session_id() -> str:
    if not SESSION_FILE.is_file():
        raise RefusedError("no lead session id yet; run start first")
    return SESSION_FILE.read_text(encoding="utf-8").strip()


def is_lead(words: list[str], sid: str) -> bool:
    """A claude process whose args hold the session id, or ug in the seconds
    before it execs claude in the same process."""
    return (
        bool(words)
        and sid in words
        and (Path(words[0]).name == "claude" or UG in words[:2])
    )


def lead_alive(sid: str) -> bool:
    out = run("ps", "-axo", "command=", check=True).stdout
    return any(is_lead(line.split(), sid) for line in out.splitlines())


def has_session(name: str) -> bool:
    return run(TMUX, "has-session", "-t", name).returncode == 0


def start_watcher() -> None:
    if has_session(WATCHER_TMUX):
        print("watcher: already running")
        return
    cmd = [TMUX, "new-session", "-d", "-s", WATCHER_TMUX, "-c", str(ROOT)]
    run(*cmd, sys.executable, str(WATCHER), check=True)
    print("watcher: started")


def start() -> None:
    check_tree()
    start_watcher()
    if SESSION_FILE.is_file():
        state = "running" if lead_alive(session_id()) else "not running"
        print(f"lead: started before and {state}; use resume or status")
        return
    sid = str(uuid.uuid4())
    STATE.mkdir(parents=True, exist_ok=True)
    run(*lead_command("--session-id", sid, KICKOFF), check=True)
    # Only a lead that tmux started gets a session file, so a failed start
    # can run again.
    SESSION_FILE.write_text(sid + "\n", encoding="utf-8")
    print(f"lead: started in tmux session {LEAD_TMUX}, session id {sid}")


def resume_with(text: str) -> None:
    sid = session_id()
    if lead_alive(sid):
        raise RefusedError("a lead process already holds the session id")
    # ug rewrites the flag settings file at every launch, so each resume checks it.
    if failures := launch_failures():
        raise RefusedError("; ".join(failures))
    if has_session(LEAD_TMUX):
        run(TMUX, "kill-session", "-t", LEAD_TMUX, check=True)
    run(*lead_command("--resume", sid, text), check=True)
    print(f"lead: resumed session {sid} in tmux session {LEAD_TMUX}")


def next_stage() -> None:
    if not STAGE_STOP.is_file():
        raise RefusedError("no stage stop marker; the lead has not ended a stage")
    stage = STAGE_STOP.read_text(encoding="utf-8").strip()
    if not STAGE_NAME.fullmatch(stage):
        raise RefusedError(
            f"the stage stop marker holds {stage[:20]!r}, not a stage name such as O2"
        )
    text = NEXT_KICKOFF.format(stage=stage)
    sid = session_id()
    STAGE_STOP.unlink()
    if lead_alive(sid):
        run(TMUX, "send-keys", "-t", LEAD_TMUX, "-l", text, check=True)
        run(TMUX, "send-keys", "-t", LEAD_TMUX, "Enter", check=True)
        print(f"lead: sent the kickoff after stage {stage}")
    else:
        resume_with(text)


def status() -> None:
    sid = (
        SESSION_FILE.read_text(encoding="utf-8").strip()
        if SESSION_FILE.is_file()
        else ""
    )
    print(f"lead: {'alive' if sid and lead_alive(sid) else 'not running'} {sid}")
    print(f"watcher: {'alive' if has_session(WATCHER_TMUX) else 'not running'}")
    folder = TRANSCRIPTS / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
    files = (
        [folder / f"{sid}.jsonl", *(folder / sid / "subagents").glob("*")]
        if sid
        else []
    )
    times = [p.stat().st_mtime for p in files if p.is_file()]
    last = (
        dt.datetime.fromtimestamp(max(times), dt.UTC).isoformat() if times else "none"
    )
    print(f"last activity: {last}")
    if STAGE_STOP.is_file():
        print(
            f"stage stop marker: stage {STAGE_STOP.read_text(encoding='utf-8').strip()}"
        )
    for path, label in ((BLOCKED, "blocked"), (BOARD, "board")):
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
        rows = [ln for ln in lines if ln.startswith(("- ", "| ")) and "---" not in ln]
        print(f"{label}: {len(rows)} entries")
        for row in rows:
            print(f"  {row}")


def stop() -> None:
    for name in (LEAD_TMUX, WATCHER_TMUX):
        if has_session(name):
            run(TMUX, "kill-session", "-t", name, check=True)
            print(f"{name}: stopped")
        else:
            print(f"{name}: not running")


def main(argv: list[str]) -> int:
    commands = {
        "setup": setup,
        "start": start,
        "status": status,
        "resume": lambda: resume_with(NUDGE),
        "next": next_stage,
        "stop": stop,
    }
    name = argv[0] if len(argv) == 1 else ""
    if name == "attach":
        os.execv(TMUX, [TMUX, "attach", "-t", LEAD_TMUX])  # noqa: S606
    if name not in commands:
        print((__doc__ or "").split("\n\n")[1], file=sys.stderr)
        return 2
    try:
        commands[name]()
    except RefusedError as err:
        print(f"{name} refused: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
