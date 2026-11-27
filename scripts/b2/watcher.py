"""The B2 watcher: a plain loop with no model. launch.py starts it in tmux.

Every 5 minutes it:

- writes the B1 done marker when B1's console ends in `exit 0` and B1's phase
  check prints ALL PASS, or logs a B1 stop once when the console ends in
  another exit line. The check only reads files in the main checkout.
- logs "stage n done" once and sends a notice when the lead writes the stage
  stop marker. While the marker exists it never resumes or nudges the lead.
- resumes the lead through `launch.py resume` when no claude process holds the
  lead's session id, at most 3 times an hour. Past that it logs a stop and
  never resumes again until the watcher itself is restarted. A ug process that
  holds the id is a lead still starting, because ug execs claude in the same
  process after its auth check. The watcher then logs it and does not resume.
  On the next tick a ug process that is still there gets a stop notice.
- nudges the lead in its tmux session with the fixed nudge when the lead is
  idle: its transcript and subagent files are unchanged for 30 minutes and it
  runs no shell child. Claude Code keeps helper children such as MCP servers
  and caffeinate, so only a shell child, which is a Bash tool call or a
  background wait, counts.
- logs a stall once and sends a notice for a run log that a process still
  holds open but that is unchanged for 10 minutes. It covers the run and probe
  logs in scratch and the sealed Codex event logs. It reads only their size and
  time, because the Codex logs carry question text. `lsof -t` names the
  processes that hold a log open.

Every entry goes to runs-local/b2/watcher.log in the lead's worktree, and the
lead copies each one into docs/b2/blocked.md.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT.parent
MAIN = BASE / "semantic-pharma"
SCRATCH = BASE / f"{ROOT.name}-scratch"
CODEX_LOGS = BASE / f"{ROOT.name}-sealed" / "codex-logs"
B1_DONE = SCRATCH / "b1-done"
B1_CONSOLE = MAIN / "runs-local" / "set-1" / "B1.console"
PHASE_CHECK = ["scripts/runs/phase-check.sh"]
PHASE_ENV = {"PHASE": "B1", "SCRATCH": "runs-local/set-1"}
STATE = ROOT / "runs-local" / "b2"
LOG = STATE / "watcher.log"
SESSION_FILE = STATE / "lead-session-id"
STAGE_STOP = STATE / "stage-stop"
TRANSCRIPTS = Path.home() / ".claude" / "projects"
LAUNCH = Path(__file__).resolve().parent / "launch.py"
TMUX = "/opt/homebrew/bin/tmux"
# The same ug as launch.py's UG; a test keeps the two equal.
UG = "/Users/ryanknight/.local/bin/ug"
LEAD_TMUX = "b2-lead"
# The same text as launch.py's NUDGE; a test keeps the two equal.
NUDGE = (
    "Watcher nudge: you look idle. Read docs/b2/board.md, docs/b2/audit-log.md "
    "and docs/b2/blocked.md, then go on with the plan."
)
TICK_S = 300
IDLE_S = 1800
STALL_S = 600
LOG_AGE_S = 86400
RESUMES_PER_HOUR = 3
SHELLS = {"zsh", "bash", "sh"}


@dataclass
class State:
    """What the watcher already logged, so each event is logged once."""

    seen: set[tuple[str, ...]] = field(default_factory=set)
    resumes: list[float] = field(default_factory=list)
    # Set past the resume cap. Only a watcher restart, with a new State, clears it.
    stopped: bool = False

    def first(self, *key: str) -> bool:
        if key in self.seen:
            return False
        self.seen.add(key)
        return True


@dataclass(frozen=True)
class Proc:
    pid: int
    ppid: int
    words: tuple[str, ...]


def log(text: str) -> None:
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as out:
        out.write(f"{stamp} watcher: {text}\n")


def notice(text: str) -> None:
    script = f"display notification {json.dumps(text)} with title {json.dumps('B2')}"
    subprocess.run(["osascript", "-e", script], check=False, timeout=10)


def alert(text: str) -> None:
    log(text)
    notice(text)


def last_line(path: Path) -> str:
    lines = path.read_text(encoding="utf-8").splitlines()
    return lines[-1] if lines else ""


def check_b1(state: State) -> None:
    if B1_DONE.exists() or not B1_CONSOLE.is_file():
        return
    end = last_line(B1_CONSOLE)
    if end == "exit 0":
        check = subprocess.run(
            PHASE_CHECK,
            cwd=MAIN,
            env={**os.environ, **PHASE_ENV},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        if check.returncode == 0 and "ALL PASS" in check.stdout:
            B1_DONE.parent.mkdir(parents=True, exist_ok=True)
            B1_DONE.write_text(f"{dt.datetime.now(dt.UTC).isoformat()}\n")
            alert("B1 done: phase check ALL PASS, wrote the B1 done marker")
        elif state.first("b1-check", str(B1_CONSOLE.stat().st_mtime)):
            alert(f"B1 console ends in exit 0 but phase check exit {check.returncode}")
    elif end.startswith("exit ") and state.first(
        "b1-stop", str(B1_CONSOLE.stat().st_mtime)
    ):
        alert(f"B1 stop: the console ends in '{end}'")


def processes() -> list[Proc]:
    out = subprocess.run(
        ["ps", "-axo", "pid=,ppid=,command="],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    ).stdout
    rows = []
    for line in out.splitlines():
        pid, ppid, *words = line.split()
        rows.append(Proc(int(pid), int(ppid), tuple(words)))
    return rows


def lead_pids(sid: str, procs: list[Proc]) -> list[int]:
    """Claude processes whose arguments hold the lead's session id."""
    return [
        p.pid
        for p in procs
        if p.words and Path(p.words[0]).name == "claude" and sid in p.words
    ]


def starting_pids(sid: str, procs: list[Proc]) -> list[int]:
    """ug processes whose arguments hold the lead's session id. ug runs as
    `python <ug> claude ...` until it execs claude."""
    return [p.pid for p in procs if UG in p.words[:2] and sid in p.words]


def has_shell_child(pids: list[int], procs: list[Proc]) -> bool:
    return any(
        p.ppid in pids and p.words and Path(p.words[0]).name in SHELLS for p in procs
    )


def transcript_files(sid: str) -> list[Path]:
    folder = TRANSCRIPTS / re.sub(r"[^A-Za-z0-9]", "-", str(ROOT))
    files = [folder / f"{sid}.jsonl"]
    files += [p for p in (folder / sid / "subagents").glob("*") if p.is_file()]
    return [p for p in files if p.exists()]


def idle_for(sid: str, now: float) -> float:
    times = [p.stat().st_mtime for p in transcript_files(sid)]
    return now - max(times) if times else 0.0


def resume(state: State, now: float) -> None:
    if state.stopped:
        return
    state.resumes = [t for t in state.resumes if now - t < 3600]
    if len(state.resumes) >= RESUMES_PER_HOUR:
        state.stopped = True
        alert("stop: the lead died 3 times in an hour, so no more resumes")
        return
    state.resumes.append(now)
    done = subprocess.run(
        [sys.executable, str(LAUNCH), "resume"],
        cwd=ROOT,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    log(f"no lead process, ran launch.py resume, exit {done.returncode}")


def nudge() -> None:
    subprocess.run(
        [TMUX, "send-keys", "-t", LEAD_TMUX, "-l", NUDGE],
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=True,
    )
    subprocess.run(
        [TMUX, "send-keys", "-t", LEAD_TMUX, "Enter"],
        stdin=subprocess.DEVNULL,
        timeout=30,
        check=True,
    )
    log("the lead was idle for 30 minutes with no shell child, sent the nudge")


def check_lead(state: State, now: float) -> None:
    if STAGE_STOP.exists():
        stage = STAGE_STOP.read_text(encoding="utf-8").strip()
        if state.first("stage", stage):
            alert(f"stage {stage} done")
        return
    if not SESSION_FILE.is_file():
        return
    sid = SESSION_FILE.read_text(encoding="utf-8").strip()
    procs = processes()
    pids = lead_pids(sid, procs)
    if not pids and (starting := starting_pids(sid, procs)):
        for pid in starting:
            if state.first("ug-start", str(pid)):
                log(f"the lead is starting under ug, pid {pid}, so no resume")
            elif state.first("ug-stuck", str(pid)):
                alert(f"stop: the lead's ug process {pid} has not started claude")
    elif not pids:
        resume(state, now)
    elif idle_for(sid, now) >= IDLE_S and not has_shell_child(pids, procs):
        nudge()


def held_open(path: Path) -> bool:
    found = subprocess.run(
        ["lsof", "-t", "--", str(path)],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    return bool(found.stdout.strip())


def check_stalls(state: State, now: float) -> None:
    logs = [*SCRATCH.rglob("*.log"), *CODEX_LOGS.glob("*.jsonl")]
    for path in sorted(logs):
        info = path.stat()
        age = now - info.st_mtime
        stale = STALL_S <= age <= LOG_AGE_S and held_open(path)
        if stale and state.first("stall", str(path), str(info.st_mtime)):
            alert(f"stall: {path} has no new line for {int(age // 60)} minutes")


def tick(state: State) -> None:
    now = time.time()
    checks: dict[str, Callable[[], None]] = {
        "B1 check": lambda: check_b1(state),
        "lead check": lambda: check_lead(state, now),
        "stall check": lambda: check_stalls(state, now),
    }
    for name, check in checks.items():
        try:
            check()
        except (OSError, ValueError, subprocess.SubprocessError) as err:
            log(f"{name} failed: {type(err).__name__}: {err}")


def main() -> None:
    state = State()
    log("started")
    while True:
        tick(state)
        time.sleep(TICK_S)


if __name__ == "__main__":
    main()
