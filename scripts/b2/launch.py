"""Start and look after the B3 lead. Adapted from the kit's .claude/team.py.

    uv run python scripts/b2/launch.py setup    check the worktree, make the folders
    uv run python scripts/b2/launch.py start    start the watcher, then the lead
    uv run python scripts/b2/launch.py status   lead, watcher, blocks and board
    uv run python scripts/b2/launch.py attach   open the lead's tmux session here
    uv run python scripts/b2/launch.py resume   resume the lead with the nudge
    uv run python scripts/b2/launch.py next     start the next stage
    uv run python scripts/b2/launch.py stop     stop the lead and the watcher

The tmux names, the worktrees and state folders and the board, audit log and
blocked files come from eval/config/batches/b3.yaml in this tree. The branch,
the persona and the approval record are constants here, so a config edit cannot
move the pin check. A bad config, or one that names any of those three,
refuses every command with one line that names the field.
It never prompts, and every command is safe to repeat. setup and start check
that the worktree is on BRANCH, has no .env, and matches every
pinned hash in the approval record, and that the record is approved. The lead
starts as `claude` directly, with VIRTUAL_ENV and PHARMA_ENV_FILE unset, so no
subagent's `uv run` sees the lead's .venv. PHARMA_ENV_FILE is then set again
from the live env file when it exists.
The lead and the watcher run in detached tmux sessions. The lead runs in the
dontAsk mode with only the project and local settings, a fixed session id and
the launch git env, so no git command can prompt. When the live env file
exists, the lead also gets PHARMA_ENV_FILE naming it. When it is absent,
launch.log says so and the lead starts without it. resume and next refuse while
a lead process holds that session id, so two leads never share one
conversation. next needs the stage stop marker the lead writes at the end of a
stage, which holds a stage name such as O2 or L5. It deletes the marker only
once a lead process holds the session id after the kickoff, and it looks for
that process for up to LEAD_WAIT_S seconds. Exit 0 is done, 1 is a refusal, 2
is a bad command.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import os
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from scripts.b2 import batch_config
else:
    # Run as a script, Python puts this folder on sys.path. A test loads this
    # file by its path, so the folder goes on sys.path here as well.
    sys.path.append(str(Path(__file__).resolve().parent))
    import batch_config

ROOT = Path(__file__).resolve().parents[2]
try:
    CONFIG = batch_config.load(ROOT / "eval" / "config" / "batches" / "b3.yaml")
except batch_config.BatchConfigError as err:
    sys.exit(f"launch refused: {err}")
WP = CONFIG.worktrees
STATE = ROOT / CONFIG.state
SESSION_FILE = STATE / "lead-session-id"
STAGE_STOP = STATE / "stage-stop"
# Not watcher.log: the lead copies each new watcher.log line into blocked.md.
LAUNCH_LOG = STATE / "launch.log"
PERSONA = ROOT / ".claude" / "personas" / "lead.md"
APPROVAL = ROOT / "docs" / "b3" / "approval.md"
BOARD = ROOT / CONFIG.records / "board.md"
AUDIT = ROOT / CONFIG.records / "audit-log.md"
BLOCKED = ROOT / CONFIG.records / "blocked.md"
WATCHER = ROOT / "scripts" / "b2" / "watcher.py"
TRANSCRIPTS = Path.home() / ".claude" / "projects"
CLAUDE = "/Users/ryanknight/.local/bin/claude"
# tmux -e cannot unset a variable, so the launch runs claude through env. It
# also drops any PHARMA_ENV_FILE the tmux server inherited.
ENV_UNSET = ("/usr/bin/env", "-u", "VIRTUAL_ENV", "-u", "PHARMA_ENV_FILE")
TMUX = "/opt/homebrew/bin/tmux"
# tmux new-session -d returns before its child runs env and claude, so next
# looks for the lead once a second for up to this many seconds.
LEAD_WAIT_S = 5
# The user writes this file outside git, and live checks read the two benchmark
# IDs from it. The launch only checks that it exists and never reads it.
LIVE_ENV_FILE = Path(
    "/Users/ryanknight/projects/neo4j-field/semantic-pharma-b3-scratch/b3-live.env"
)
STAGE_NAME = re.compile(r"[OL][1-9][0-9]?")
LEAD_TMUX = CONFIG.lead_tmux
WATCHER_TMUX = CONFIG.watcher_tmux
BRANCH = "b3"
APPROVED = "**Status:** APPROVED"
HASH_LINE = re.compile(r"^([0-9a-f]{64})  (\S+)$", re.MULTILINE)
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
    "You are the B3 lead. Read CLAUDE.md and docs/plans/b3-plan.md, then start Phase 2."
)
NEXT_KICKOFF = (
    "Stage {stage} is done and the operator started the next stage. Read "
    "docs/b3/board.md, docs/b3/audit-log.md, docs/b3/blocked.md and "
    "docs/b3/stages/stage-{stage}.md first, then go on with the plan."
)
# The same text as watcher.py's NUDGE; a test keeps the two equal.
NUDGE = (
    "Watcher nudge: you look idle. Read docs/b3/board.md, docs/b3/audit-log.md "
    "and docs/b3/blocked.md, then go on with the plan."
)
BOARD_HEAD = (
    "# B3 board\n\n"
    "| Branch | Track | Brief | Owned paths | State | Tip | Round |\n"
    "|---|---|---|---|---|---|---|\n"
)
AUDIT_HEAD = "# B3 audit log\n\n"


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
    return [
        f"{path} does not match its pinned hash"
        for digest, path in pins
        if not (ROOT / path).is_file()
        or hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != digest
    ]


def check_tree() -> int:
    """Raise RefusedError unless the worktree may start the lead. Return the pins."""
    branch = run("git", "rev-parse", "--abbrev-ref", "HEAD", check=True).stdout.strip()
    if branch != BRANCH:
        raise RefusedError(f"the worktree is on {branch}, not {BRANCH}")
    if (ROOT / ".env").exists():
        raise RefusedError("the worktree has a .env")
    if APPROVED not in APPROVAL.read_text(encoding="utf-8").splitlines():
        raise RefusedError(f"the approval record does not say {APPROVED}")
    failures = hash_failures()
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


def live_env(live: bool) -> list[str]:
    """The env assignment that names the live env file, or none when it is absent."""
    return [f"PHARMA_ENV_FILE={LIVE_ENV_FILE}"] if live else []


def log_live_env(event: str, live: bool) -> None:
    """An absent live env file gets one launch.log line. Only the path is logged."""
    if not live:
        with LAUNCH_LOG.open("a", encoding="utf-8") as log:
            log.write(f"{stamp()} {event}: live env file absent: {LIVE_ENV_FILE}\n")


def lead_command(*tail: str, live: bool) -> list[str]:
    """tmux starts claude through env, which unsets VIRTUAL_ENV and
    PHARMA_ENV_FILE, sets PHARMA_ENV_FILE again when LIVE is true, and execs it.
    """
    env = [f"-e{key}={value}" for key, value in GIT_ENV.items()]
    return [
        TMUX, "new-session", "-d", "-s", LEAD_TMUX, "-c", str(ROOT), *env,
        *ENV_UNSET, *live_env(live), CLAUDE,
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


def log_version(event: str) -> None:
    """Nothing pins the claude version, so each launch logs the one it ran."""
    done = run(CLAUDE, "--version")
    version = done.stdout.strip() or f"unknown, exit {done.returncode}"
    with LAUNCH_LOG.open("a", encoding="utf-8") as log:
        log.write(f"{stamp()} {event}: claude --version {version}\n")


def is_lead(words: list[str], sid: str) -> bool:
    """A claude process whose args hold the session id. The launch's own env
    prefix counts too, with or without the PHARMA_ENV_FILE assignment, for the
    moment before env runs claude.
    """
    for prefix in ([*ENV_UNSET, CLAUDE], [*ENV_UNSET, *live_env(True), CLAUDE]):
        if words[: len(prefix)] == prefix:
            words = words[len(prefix) - 1 :]
            break
    return bool(words) and sid in words and Path(words[0]).name == "claude"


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
    live = LIVE_ENV_FILE.exists()
    run(*lead_command("--session-id", sid, KICKOFF, live=live), check=True)
    # Only a lead that tmux started gets a session file, so a failed start
    # can run again.
    SESSION_FILE.write_text(sid + "\n", encoding="utf-8")
    log_live_env("start", live)
    log_version("start")
    print(f"lead: started in tmux session {LEAD_TMUX}, session id {sid}")


def resume_with(text: str) -> None:
    sid = session_id()
    if lead_alive(sid):
        raise RefusedError("a lead process already holds the session id")
    if has_session(LEAD_TMUX):
        run(TMUX, "kill-session", "-t", LEAD_TMUX, check=True)
    live = LIVE_ENV_FILE.exists()
    run(*lead_command("--resume", sid, text, live=live), check=True)
    log_live_env("resume", live)
    log_version("resume")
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
    try:
        if lead_alive(sid):
            run(TMUX, "send-keys", "-t", LEAD_TMUX, "-l", text, check=True)
            run(TMUX, "send-keys", "-t", LEAD_TMUX, "Enter", check=True)
            print(f"lead: sent the kickoff after stage {stage}")
        else:
            resume_with(text)
    except subprocess.CalledProcessError as err:
        raise RefusedError(f"the kickoff failed with exit {err.returncode}") from err
    for waited in range(LEAD_WAIT_S + 1):
        if waited:
            time.sleep(1)
        if lead_alive(sid):
            # Only once the lead runs: while the marker exists the watcher
            # resumes no lead, so a failed send or resume can run next again.
            STAGE_STOP.unlink()
            return
    raise RefusedError(
        f"no lead process holds the session id {LEAD_WAIT_S}s after the kickoff; "
        "if the lead is up, delete the marker and do not rerun next"
    )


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
        # A table's header row is the line just above its |---| rule.
        heads = {i - 1 for i, ln in enumerate(lines) if ln.startswith("|---")}
        rows = [
            ln
            for i, ln in enumerate(lines)
            if ln.startswith(("- ", "| ")) and "---" not in ln and i not in heads
        ]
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
