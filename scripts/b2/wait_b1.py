"""Wait for B1 to end. The lead runs it in the background.

    uv run python scripts/b2/wait_b1.py < /dev/null

It checks once a minute and writes one line per check to wait_b1.log in
scratch. It exits 0 when the watcher's B1 done marker exists, 1 when B1's
console ends in a nonzero exit line, and 124 after 8 hours, like `timeout`.
After 124 the lead starts it again.
"""

from __future__ import annotations

import datetime as dt
import sys
import time
from pathlib import Path

BASE = Path.home() / "projects" / "neo4j-field"
B1_DONE = BASE / "semantic-pharma-b2-scratch" / "b1-done"
B1_CONSOLE = BASE / "semantic-pharma" / "runs-local" / "set-1" / "B1.console"
LOG = BASE / "semantic-pharma-b2-scratch" / "wait_b1.log"
DEADLINE_S = 28800
POLL_S = 60
TIMED_OUT = 124


def b1_state(done: Path, console: Path) -> int | None:
    """0 for done, 1 for a B1 stop, None while B1 runs."""
    if done.exists():
        return 0
    if console.is_file():
        lines = console.read_text(encoding="utf-8").splitlines()
        if lines and lines[-1].startswith("exit ") and lines[-1] != "exit 0":
            return 1
    return None


def log(text: str) -> None:
    stamp = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as out:
        out.write(f"{stamp} {text}\n")


def main() -> int:
    end = time.monotonic() + DEADLINE_S
    while True:
        state = b1_state(B1_DONE, B1_CONSOLE)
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
