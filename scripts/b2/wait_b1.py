"""Wait for B1 to end. The lead runs it in the background.

    uv run python scripts/b2/wait_b1.py < /dev/null

It checks once a minute and writes one line per check to wait_b1.log in
scratch. At start it records the last line and time of B1's console. It exits
0 when the watcher's B1 done marker exists, 1 when the console ends in a stop
line that is new since the start, and 124 after 8 hours, like `timeout`. A stop
line is any `exit <rc>` line other than `exit 0`. After 1 or 124 the lead
starts it again, so a stop it already reported does not end the next wait.
"""

from __future__ import annotations

import datetime as dt
import re
import sys
import time
from dataclasses import dataclass
from pathlib import Path

BASE = Path.home() / "projects" / "neo4j-field"
B1_DONE = BASE / "semantic-pharma-b2-scratch" / "b1-done"
B1_CONSOLE = BASE / "semantic-pharma" / "runs-local" / "set-1" / "B1.console"
LOG = BASE / "semantic-pharma-b2-scratch" / "wait_b1.log"
DEADLINE_S = 28800
POLL_S = 60
TIMED_OUT = 124
STOP_LINE = re.compile(r"exit (\S+)")


@dataclass(frozen=True)
class ConsoleEnd:
    """The console's last line and modification time."""

    line: str
    mtime: float


def console_end(console: Path) -> ConsoleEnd | None:
    if not console.is_file():
        return None
    mtime = console.stat().st_mtime
    lines = console.read_text(encoding="utf-8").splitlines()
    return ConsoleEnd(lines[-1] if lines else "", mtime)


def is_stop(line: str) -> bool:
    match = STOP_LINE.fullmatch(line)
    return match is not None and match.group(1) != "0"


def b1_state(done: Path, console: Path, start: ConsoleEnd | None) -> int | None:
    """0 for done, 1 for a B1 stop that is new since start, None while B1 runs."""
    if done.exists():
        return 0
    end = console_end(console)
    if end is not None and end != start and is_stop(end.line):
        return 1
    return None


def log(text: str) -> None:
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as out:
        out.write(f"{stamp} {text}\n")


def main() -> int:
    end = time.monotonic() + DEADLINE_S
    start = console_end(B1_CONSOLE)
    log(f"wait started, console ends in {start.line if start else 'no file'!r}")
    while True:
        state = b1_state(B1_DONE, B1_CONSOLE, start)
        if state is not None:
            log(f"B1 {'done' if state == 0 else 'stopped'}, exit {state}")
            return state
        if time.monotonic() >= end:
            log("no B1 end after 8 hours, exit 124")
            return TIMED_OUT
        log("B1 still running")
        time.sleep(POLL_S)


if __name__ == "__main__":
    sys.exit(main())
